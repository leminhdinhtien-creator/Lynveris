import asyncio
import hashlib
import logging
import secrets
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from . import __version__
from .combined_sources import CombinedSources
from .config import Settings
from .database import Base, cleanup, delete_events, engine_for, record_event
from .deep_api import create_router
from .domain_feeds import ARMY, CERT, DomainFeed
from .model import UrlModel
from .openphish import OpenPhishCommunity
from .phishtank import PhishTankSnapshot
from .redirects import RedirectTracer
from .schemas import CheckRequest, CheckResult, RedirectReport, RedirectRequest, ThreatResult
from .service import check_url
from .threats import GoogleSafeBrowsing
from .urls import UrlError, parse_url


class RequestGuard:
    """Bounded body, fixed-window per client, no raw IP or body logging."""

    def __init__(self, app, limit):
        self.app, self.limit = app, limit
        self.clients = OrderedDict()
        self.salt = secrets.token_bytes(32)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or (
            scope["method"] == "GET" and scope["path"] in {"/health", "/ready"}
        ):
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 16384:
                return await JSONResponse(
                    {"detail": "Dữ liệu gửi lên quá lớn."},
                    413,
                    headers={"Cache-Control": "no-store"},
                )(scope, receive, send)
            if not message.get("more_body", False):
                break
        if scope["method"] != "OPTIONS":
            client = str((scope.get("client") or ("unknown",))[0])
            key = hashlib.sha256(self.salt + client.encode()).hexdigest()
            t = time.monotonic()
            times = self.clients.setdefault(key, deque())
            while times and times[0] <= t - 60:
                times.popleft()
            if len(times) >= self.limit:
                return await JSONResponse(
                    {"detail": "Bạn đã kiểm tra nhiều lần. Vui lòng chờ một phút."},
                    429,
                    headers={"Retry-After": "60", "Cache-Control": "no-store"},
                )(scope, receive, send)
            times.append(t)
            self.clients.move_to_end(key)
            while len(self.clients) > 4096:
                self.clients.popitem(last=False)
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        async def no_store(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"cache-control", b"no-store"))
            await send(message)

        await self.app(scope, replay, no_store)


def create_app(settings: Settings | None = None):
    settings = settings or Settings()
    engine = engine_for(settings.database_url)
    google = GoogleSafeBrowsing(settings.google_api_key)
    openphish = OpenPhishCommunity(settings.openphish_academic_use)
    sources = {
        "google": [google],
        "openphish": [openphish],
        "combined": [google, openphish],
    }[settings.threat_provider]
    snapshot = None
    if settings.phishtank_snapshot_path:
        snapshot = PhishTankSnapshot(settings.phishtank_snapshot_path)
        sources.append(snapshot)
    domain_feeds = [DomainFeed(CERT), DomainFeed(ARMY)] if settings.domain_feeds_enabled else []
    sources.extend(domain_feeds)
    source = sources[0] if len(sources) == 1 else CombinedSources(*sources)
    feeds = [candidate for candidate in sources if candidate is not google]
    default_feeds = CombinedSources(*feeds) if settings.server_feeds_default and feeds else None
    model = UrlModel(settings.model_directory)
    tracer = RedirectTracer() if settings.redirect_trace_enabled else None
    is_release = settings.deployment_mode == "release"
    if is_release and model.pipeline is None:
        raise RuntimeError("Release model is missing or incompatible with this runtime.")

    @asynccontextmanager
    async def lifespan(app):
        if settings.database_url.startswith("sqlite") and settings.auto_create_dev_database:
            Base.metadata.create_all(engine)
        if settings.retention_cleanup_enabled:
            await run_in_threadpool(cleanup, engine)

        async def janitor():
            while True:
                await asyncio.sleep(3600)
                try:
                    await run_in_threadpool(cleanup, engine)
                except SQLAlchemyError:
                    pass

        async def refresh_feed():
            while True:
                try:
                    await run_in_threadpool(snapshot.refresh, settings.phishtank_snapshot_path)
                    delay = 12 * 3600
                except (ValueError, OSError, httpx.HTTPError, KeyError):
                    logging.getLogger(__name__).warning(
                        "PhishTank export unavailable; retaining previous expiry"
                    )
                    delay = 3600
                await asyncio.sleep(delay)

        tasks = [asyncio.create_task(feed.maintain()) for feed in domain_feeds]
        if settings.retention_cleanup_enabled:
            tasks.append(asyncio.create_task(janitor()))
        if snapshot is not None and settings.phishtank_auto_refresh:
            tasks.append(asyncio.create_task(refresh_feed()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        engine.dispose()

    app = FastAPI(
        title="Lynveris API",
        version=__version__,
        lifespan=lifespan,
        docs_url=None if is_release else "/docs",
        redoc_url=None if is_release else "/redoc",
        openapi_url=None if is_release else "/openapi.json",
        redirect_slashes=False,
    )
    if settings.deep_inspection_enabled:

        async def assess_destination(url):
            request = CheckRequest(url=url, use_threat_intelligence=default_feeds is not None)
            checked = await check_url(request, default_feeds or source, model)
            return {
                "hostname": checked.url.hostname,
                "verdict": checked.verdict,
                "summary": checked.summary,
                "model_status": checked.model.status,
                "signals": [s.title for s in checked.signals if s.severity == "strong"],
                "sources": [
                    {
                        "name": s.source,
                        "status": s.status,
                        "checked_at": s.checked_at,
                        "feed_received_at": s.feed_received_at,
                    }
                    for s in checked.threat.checks or [checked.threat]
                    if s.status != "skipped"
                ],
            }

        app.include_router(create_router(engine, settings.preview_browser, assess_destination))
    app.state.engine, app.state.source, app.state.model = engine, source, model
    app.add_middleware(RequestGuard, limit=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Deletion-Token"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Pydantic's default errors echo input; never expose complete pasted messages or secrets.
        return JSONResponse(
            {"detail": "Dữ liệu không hợp lệ. Chỉ gửi một URL, tối đa 4.096 ký tự."}, 422
        )

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "service": "lynveris",
            "version": __version__,
            "redirect_trace": tracer is not None,
        }

    @app.get("/ready")
    def ready():
        try:
            with engine.connect() as db:
                db.execute(text("select 1 from research_events limit 1"))
                if settings.deep_inspection_enabled:
                    db.execute(text("select 1 from link_reports limit 1"))
        except SQLAlchemyError:
            raise HTTPException(503, "Cơ sở dữ liệu chưa sẵn sàng.") from None
        return {
            "status": "ready",
            "model": "ready" if model.pipeline is not None else "unavailable",
            "threat": "configured" if settings.threat_configured else "not_configured",
            "threat_provider": settings.threat_provider,
            "redirects": "enabled" if tracer is not None else "disabled",
        }

    @app.post("/v1/check", response_model=CheckResult)
    async def check(request: CheckRequest):
        if request.research_consent and not request.deletion_token:
            raise HTTPException(422, "Cần mã xoá dữ liệu khi bật đóng góp thống kê.")
        try:
            if default_feeds is not None and not request.use_threat_intelligence:
                feed_request = request.model_copy(update={"use_threat_intelligence": True})
                result = await check_url(feed_request, default_feeds, model)
                if google in sources:
                    result.threat.checks.append(
                        ThreatResult(
                            source=google.SOURCE,
                            status="skipped" if settings.google_api_key else "not_configured",
                        )
                    )
            else:
                result = await check_url(request, source, model)
        except UrlError as exc:
            raise HTTPException(422, str(exc)) from None
        result.redirect_trace_available = tracer is not None or settings.deep_inspection_enabled
        result.deep_available = settings.deep_inspection_enabled
        if request.research_consent:
            try:
                await run_in_threadpool(
                    record_event,
                    engine,
                    result,
                    request.deletion_token,
                    settings.retention_cleanup_enabled,
                )
            except SQLAlchemyError:
                result.limitations.append(
                    "Không lưu được thống kê đã đồng ý; kết quả kiểm tra vẫn hiển thị."
                )
        return result

    @app.post("/v1/redirects", response_model=RedirectReport)
    async def redirects(request: RedirectRequest):
        if tracer is None:
            raise HTTPException(404, "Máy chủ này chưa bật kiểm tra chuyển hướng.")
        try:
            target = parse_url(request.url)
        except UrlError as exc:
            raise HTTPException(422, str(exc)) from None
        return await tracer.trace(target)

    @app.delete("/v1/research")
    def erase(x_deletion_token: str = Header(min_length=32, max_length=128)):
        deleted = delete_events(engine, x_deletion_token)
        return {"deleted": deleted}

    return app


app = create_app()
