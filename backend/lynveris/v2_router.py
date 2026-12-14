"""Lynveris 2.0 FastAPI router: Deep Sandbox URL Analysis, Multi-entity Lookup, VietQR/Screenshot AI & Admin."""

import asyncio
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
)
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import __version__
from .admin_ui import ADMIN_HTML
from .ai_analyzer import (
    analyze_screenshot_and_qr,
    prescreen_community_report,
    synthesize_deep_url_verdict,
)
from .community_db import (
    acknowledge_family_alert,
    confirm_report,
    create_scam_report,
    create_url_feedback,
    get_family_dashboard,
    get_report_detail,
    join_family_room,
    list_my_reports,
    list_reports,
    list_url_feedback,
    lookup_entity,
    moderate_report,
    moderate_url_feedback,
    record_and_fetch_domain_history,
    record_family_sos_alert,
)
from .features import features as extract_url_features
from .infra_inspector import SsrfBlockedError, inspect_domain_registration, inspect_tls_certificate
from .ip_intelligence import inspect_ip_deep, quick_ip_summary
from .live_rbi import handle_live_sandbox_websocket
from .local_setup import update_env_secret
from .message_analyzer import analyze_scam_message
from .multi_intel import run_multi_source_intel
from .qr_scanner import BANK_BINS, sanitize_and_compress_image
from .sandbox import get_sandbox_video_bytes, run_sandbox_inspection
from .schemas import ThreatResult, UrlInfo
from .scoring import HIGH_RISK_MIN, verdict_for_score
from .url_normalize import NotAWebLink, browser_view
from .urls import UrlError, inspect_url, parse_url
from .voice_tts import (
    build_natural_url_voice_warning,
    synthesize_vietnamese_mp3,
)
from .web_portal import WEB_PORTAL_HTML


class DeepAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=4096)
    enable_sandbox: bool = False
    use_threat_intelligence: bool = True
    family_code: str | None = Field(default=None, max_length=24)
    member_name: str | None = Field(default=None, max_length=80)
    intercepted_click: bool = False
    # Found by the phone itself in an incoming message notification, not checked by the user.
    auto_detected: bool = False
    message_context: str | None = Field(default=None, max_length=12000)


class EntityLookupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: Literal["url", "bank", "phone", "social"]
    query: str = Field(min_length=2, max_length=1024)
    bank_bin: str | None = Field(default=None, max_length=16)
    family_code: str | None = Field(default=None, max_length=24)
    member_name: str | None = Field(default=None, max_length=80)


class MessageAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=4, max_length=12000)
    family_code: str | None = Field(default=None, max_length=24)
    member_name: str | None = Field(default=None, max_length=80)


class FamilyJoinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    family_code: str = Field(min_length=4, max_length=24)
    member_name: str = Field(min_length=2, max_length=80)
    member_role: Literal["protected", "guardian"] = "protected"
    deletion_token: str = Field(default="", max_length=128)


class UrlFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=4, max_length=1024)
    user_label: Literal["safe", "scam"]
    shown_verdict: Literal["high", "caution", "no_signs", "insufficient"]
    shown_score: int = Field(ge=0, le=100)
    note: str | None = Field(default=None, max_length=300)


class ModerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approved", "rejected", "pending"]
    reviewer_note: str | None = Field(default=None, max_length=500)


class GeminiConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gemini_api_key: str = Field(min_length=20, max_length=220)


_TRAILING_PUNCT = ".,;:!?…\"'“”‘’»>"
_PAIRS = {")": "(", "]": "[", "}": "{"}
_DOMAIN_LIKE = re.compile(r"[\w-]\.[a-z]{2,}(?:[/:?#]|$)", re.IGNORECASE)


def clean_pasted_url(text: str) -> str:
    """Drop punctuation that came from the sentence a link was copied out of.

    "https://shopee.vn," and "(xem https://tiki.vn)." are common when people copy from chat.
    A closing bracket is kept when the address itself opened it (wiki links use them).
    """
    url = (text or "").strip().strip("<>\"'“”‘’«»").lstrip("([{")
    while url:
        last = url[-1]
        if last in _TRAILING_PUNCT:
            url = url[:-1]
        elif last in _PAIRS and url.count(_PAIRS[last]) < url.count(last):
            url = url[:-1]
        else:
            break
    return url


def _url_info_dict(parsed) -> dict:
    return UrlInfo(**{k: getattr(parsed, k) for k in UrlInfo.model_fields}).model_dump()


# Each sandbox run starts headless Chromium (two contexts, ~300-500 MB). Bound how many run at
# once so a burst of checks queues instead of exhausting RAM on a small server or laptop.
_SANDBOX_SLOTS = asyncio.Semaphore(2)


async def _bounded_sandbox(url: str, timeout_sec: float) -> dict:
    async with _SANDBOX_SLOTS:
        return await run_sandbox_inspection(url, enable_browser=True, timeout_sec=timeout_sec)


def _model_v2(request: Request):
    model = getattr(request.app.state, "model_v2", None)
    return model if (model is not None and model.ready) else None


def _predict_url(request: Request, url: str) -> dict:
    """v2 model when its artifact validated, otherwise the locked v1 model."""
    v2 = _model_v2(request)
    if v2 is not None:
        return v2.predict(url)
    return request.app.state.model.predict(url).model_dump()


def build_v2_router() -> APIRouter:
    router = APIRouter()

    def _require_admin(request: Request, passcode: str | None):
        expected = request.app.state.settings.admin_passcode
        if not expected:
            raise HTTPException(
                503, "Trang quản trị đang tắt: hãy đặt LYNVERIS_ADMIN_PASSCODE trong .env."
            )
        if not passcode or not secrets.compare_digest(
            passcode.strip().encode("utf-8"), expected.encode("utf-8")
        ):
            raise HTTPException(401, "Mã quản trị không chính xác.")

    @router.get("/", response_class=HTMLResponse)
    def serve_web_analyzer():
        return HTMLResponse(WEB_PORTAL_HTML)

    @router.get("/v2/ip-intel/{ip_address}")
    async def get_ip_intelligence(ip_address: str):
        try:
            return await inspect_ip_deep(ip_address)
        except (ValueError, SsrfBlockedError) as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/v2/capabilities")
    def capabilities(request: Request):
        settings = request.app.state.settings
        model = request.app.state.model
        stats = list_reports(request.app.state.community_engine, status="approved", limit=1)[
            "stats"
        ]
        return {
            "version": __version__,
            "sandbox_enabled": settings.sandbox_enabled,
            "ml_model": "ready" if model.pipeline is not None else "unavailable",
            "ml_model_v2": "ready" if _model_v2(request) is not None else "unavailable",
            "ml_model_v2_version": (
                _model_v2(request).manifest["version"] if _model_v2(request) else None
            ),
            "threat_configured": settings.threat_configured,
            "gemini_configured": bool(settings.gemini_api_key),
            "gemini_model": settings.gemini_model,
            "supported_banks": len(BANK_BINS),
            "community_stats": stats,
        }

    @router.get("/v2/banks")
    def list_banks():
        items = [{"bin": k, "name": v} for k, v in sorted(BANK_BINS.items(), key=lambda x: x[1])]
        return {"banks": items}

    @router.post("/v2/analyze-url")
    async def analyze_url_deep(payload: DeepAnalyzeRequest, request: Request):
        def read_link(text: str):
            # Read the text as the browser will open it ("\\" -> "/", hxxp[.] -> http.,
            # invisible characters dropped) and keep each trick as a reason.
            url, notes = browser_view(text)
            return parse_url(url), [n.as_dict() for n in notes]

        try:
            p_init, input_notes = read_link(payload.url)
        except NotAWebLink as exc:
            raise HTTPException(422, str(exc)) from None
        except UrlError as exc:
            # Only when the text cannot be read as an address, drop the punctuation of the
            # sentence it was copied from ("https://shopee.vn," / "(https://tiki.vn).").
            cleaned = clean_pasted_url(payload.url)
            # "xem https://tiki.vn nhé": a sentence holding exactly one address.
            links = [w for w in cleaned.split() if "://" in w or _DOMAIN_LIKE.search(w)]
            try:
                p_init, input_notes = read_link(
                    clean_pasted_url(links[0]) if len(links) == 1 else cleaned
                )
            except (UrlError, NotAWebLink):
                raise HTTPException(422, str(exc)) from None

        settings = request.app.state.settings
        source = request.app.state.source
        model = _model_v2(request) or request.app.state.model
        comm_eng = request.app.state.community_engine

        init_inspection = inspect_url(p_init)
        pred_init = _predict_url(request, p_init.original)

        use_sb = payload.enable_sandbox and settings.sandbox_enabled
        sandbox_task = (
            _bounded_sandbox(p_init.fetch_url, settings.sandbox_timeout_seconds)
            if use_sb
            else asyncio.sleep(
                0,
                result={
                    "status": "disabled",
                    "detail": "Chế độ mở trang Sandbox đang tắt theo tùy chọn của bạn.",
                    "initial_url": p_init.original,
                    "final_url": p_init.original,
                    "initial_domain": p_init.registered_domain or p_init.hostname,
                    "final_domain": p_init.registered_domain or p_init.hostname,
                    "domain_changed": False,
                    "redirect_count": 0,
                    "hops": [],
                    "screenshot_b64": None,
                    "dom": None,
                },
            )
        )
        threat_init_task = (
            source.check(p_init.fetch_url)
            if payload.use_threat_intelligence
            else asyncio.sleep(
                0,
                result=ThreatResult(status="skipped", source=getattr(source, "SOURCE", "Combined")),
            )
        )

        sandbox_res, threat_init_obj = await asyncio.gather(sandbox_task, threat_init_task)
        threat_init = threat_init_obj.model_dump(mode="json")

        final_url_str = sandbox_res.get("final_url") or p_init.original
        try:
            p_final = parse_url(final_url_str)
        except UrlError:
            p_final = p_init

        same_target = p_final.fetch_url == p_init.fetch_url
        final_inspection = init_inspection if same_target else inspect_url(p_final)
        pred_final = pred_init if same_target else _predict_url(request, p_final.original)

        # Run TLS, RDAP domain age, IP summary, Community DB, and Threat lookup on final unwrapped URL in parallel!
        tls_task = inspect_tls_certificate(p_final.hostname, p_final.scheme, p_final.port)
        rdap_task = inspect_domain_registration(p_final.registered_domain, p_final.suffix)
        ip_sum_task = (
            quick_ip_summary(p_final.hostname) if use_sb else asyncio.sleep(0, result={"ip": None})
        )
        threat_final_task = (
            source.check(p_final.fetch_url)
            if (payload.use_threat_intelligence and not same_target)
            else asyncio.sleep(0, result=None)
        )
        comm_init_task = run_in_threadpool(lookup_entity, comm_eng, "url", p_init.original)
        comm_final_task = (
            run_in_threadpool(lookup_entity, comm_eng, "url", p_final.original)
            if not same_target
            else asyncio.sleep(0, result=None)
        )

        tls_res, rdap_res, ip_sum, threat_final_obj, comm_init, comm_final = await asyncio.gather(
            tls_task, rdap_task, ip_sum_task, threat_final_task, comm_init_task, comm_final_task
        )
        threat_final = threat_final_obj.model_dump(mode="json") if threat_final_obj else None
        active_comm = (
            comm_final if (comm_final and comm_final["approved_reports_count"] > 0) else comm_init
        )
        active_threat = threat_final or threat_init

        multi_intel_res = await run_multi_source_intel(
            final_url=p_final.original,
            hostname=p_final.hostname,
            registered_domain=p_final.registered_domain,
            threat_result=active_threat,
            model_result=pred_final,
            community_result=active_comm,
            network_enabled=payload.use_threat_intelligence,
        )
        url_feat_dict = extract_url_features(p_final.original)

        combined_signals = [
            s.model_dump()
            for s in list(
                {
                    s.code + s.detail: s
                    for s in [*init_inspection.signals, *final_inspection.signals]
                }.values()
            )
        ]

        synthesis = await synthesize_deep_url_verdict(
            initial_url_info=_url_info_dict(p_init),
            final_url_info=_url_info_dict(p_final),
            url_signals=combined_signals,
            sandbox=sandbox_res,
            tls_info=tls_res,
            domain_info=rdap_res,
            threat_initial=threat_init,
            threat_final=threat_final,
            model_initial=pred_init,
            model_final=pred_final,
            community_initial=comm_init,
            community_final=comm_final,
            multi_intel=multi_intel_res,
            input_notes=input_notes,
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
        )

        if payload.message_context and len(payload.message_context.strip()) >= 12:
            try:
                msg_res = await run_in_threadpool(
                    analyze_scam_message, payload.message_context, comm_eng, model
                )
                msg_score = int(msg_res.get("risk_score") or 0)
                # A scam story around a genuine link is still a scam (e.g. "log in to the real
                # bank site and read me the OTP"), so the message can raise the score even for
                # an official domain; verdict and title are recomputed from the same thresholds.
                if msg_score > synthesis["risk_score"]:
                    synthesis["risk_score"] = msg_score
                    synthesis["risk_score_10"] = max(1, min(10, round(msg_score / 10)))
                    new_verdict, new_title = verdict_for_score(msg_score)
                    if new_verdict != synthesis["verdict"]:
                        synthesis["verdict"] = new_verdict
                        synthesis["verdict_title"] = (
                            msg_res.get("verdict_title") if new_verdict == "high" else new_title
                        ) or new_title
                        synthesis["ai_headline"] = msg_res.get("advice") or synthesis["ai_headline"]
                for tac in (msg_res.get("tactics") or [])[:3]:
                    t_title = tac.get("title") or "Dấu hiệu thao túng tâm lý trong tin nhắn"
                    evidence = tac.get("evidence") or ""
                    synthesis["reasons"].insert(
                        0,
                        {
                            "level": "danger" if msg_score >= 65 else "warning",
                            "title": f"Tin nhắn đi kèm: {t_title}",
                            "detail": (
                                f'Trích tin nhắn: "{evidence}". {tac.get("advice") or ""}'.strip()
                                if evidence
                                else tac.get("advice") or ""
                            ),
                            "layer": "sms_nlp",
                        },
                    )
                    if t_title not in synthesis["ai_tactics"]:
                        synthesis["ai_tactics"].append(t_title)
            except Exception:
                pass

        voice_warning = build_natural_url_voice_warning(
            verdict=synthesis["verdict"],
            risk_score=synthesis["risk_score"],
            sandbox=sandbox_res,
            community=active_comm,
            multi_intel=multi_intel_res,
            verified_brand=synthesis.get("verified_brand"),
            hosted_platform=synthesis.get("hosted_platform"),
        )

        domain_history = await run_in_threadpool(
            record_and_fetch_domain_history,
            comm_eng,
            domain_key=p_final.registered_domain or p_final.hostname,
            hostname=p_final.hostname,
            verdict=synthesis["verdict"],
            risk_score=synthesis["risk_score"],
            risk_score_10=synthesis["risk_score_10"],
            summary=(
                synthesis["ai_bullets"][0]
                if synthesis.get("ai_bullets")
                else synthesis["ai_headline"]
            ),
        )

        family_alert = None
        # A link the phone caught by itself rings the family only when it is clearly a scam:
        # nobody chose to check it, so "be careful" links stay on the device.
        family_min = HIGH_RISK_MIN if payload.auto_detected else 50
        if payload.auto_detected:
            alert_kind = "message_link"
        elif payload.intercepted_click:
            alert_kind = "link_intercept"
        else:
            alert_kind = "link_scan"
        if payload.family_code and synthesis["risk_score"] >= family_min:
            family_alert = await run_in_threadpool(
                record_family_sos_alert,
                comm_eng,
                family_code=payload.family_code,
                member_name=payload.member_name,
                alert_kind=alert_kind,
                verdict=synthesis["verdict"],
                risk_score=synthesis["risk_score"],
                target_display=p_final.hostname,
                title=synthesis["verdict_title"],
                detail=synthesis["ai_headline"] or synthesis["ai_explanation"][:220],
            )

        return {
            "id": str(uuid4()),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "verdict": synthesis["verdict"],
            "verdict_title": synthesis["verdict_title"],
            "risk_score": synthesis["risk_score"],
            "risk_score_10": synthesis["risk_score_10"],
            "voice_warning": voice_warning,
            "family_alert_sent": bool(family_alert),
            "ai_mode": synthesis["ai_mode"],
            "ai_headline": synthesis["ai_headline"],
            "ai_explanation": synthesis["ai_explanation"],
            "ai_bullets": synthesis["ai_bullets"],
            "ai_tactics": synthesis["ai_tactics"],
            "verified_brand": synthesis.get("verified_brand"),
            "hosted_platform": synthesis.get("hosted_platform"),
            "domain_history": domain_history,
            "reasons": synthesis["reasons"],
            "initial_url": _url_info_dict(p_init),
            "final_url": _url_info_dict(p_final),
            "sandbox": sandbox_res,
            "tls": tls_res,
            "domain_registration": rdap_res,
            "ip_summary": ip_sum,
            "multi_intel": multi_intel_res,
            "url_features": url_feat_dict,
            "signals": combined_signals,
            "model": pred_final,
            "threat": active_threat,
            "community": active_comm,
        }

    @router.websocket("/v2/ws/live-sandbox")
    async def websocket_live_sandbox(websocket: WebSocket):
        if not websocket.app.state.settings.sandbox_enabled:
            await websocket.close(code=1008)
            return
        await handle_live_sandbox_websocket(websocket)

    @router.get("/v2/sandbox-video/{video_id}")
    async def serve_sandbox_video(video_id: str):
        """Stream recorded Playwright WebM live browser inspection video."""
        webm = get_sandbox_video_bytes(video_id)
        if not webm:
            raise HTTPException(404, "Video phiên ghi hình đã hết hạn hoặc không tồn tại.")
        return Response(
            content=webm,
            media_type="video/webm",
            headers={"Cache-Control": "public, max-age=1800"},
        )

    @router.get("/v2/tts")
    async def tts_vietnamese_audio(text: str = Query(min_length=1, max_length=600)):
        """Return crystal-clear Google Vietnamese female neural MP3 audio for spoken warnings."""
        try:
            mp3_bytes = await run_in_threadpool(synthesize_vietnamese_mp3, text)
        except Exception as exc:
            raise HTTPException(
                502, f"Không tạo được âm thanh giọng đọc: {type(exc).__name__}"
            ) from None
        return Response(
            content=mp3_bytes,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @router.post("/v2/analyze-message")
    async def analyze_message_endpoint(payload: MessageAnalyzeRequest, request: Request):
        comm_eng = request.app.state.community_engine
        try:
            res = await run_in_threadpool(
                analyze_scam_message,
                payload.message,
                comm_eng,
                _model_v2(request) or request.app.state.model,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

        if payload.family_code and res["risk_score"] >= 60:
            top_tactic = (
                res["tactics"][0]["title"] if res["tactics"] else "Tin nhắn có dấu hiệu lừa đảo"
            )
            await run_in_threadpool(
                record_family_sos_alert,
                comm_eng,
                family_code=payload.family_code,
                member_name=payload.member_name,
                alert_kind="scam_message",
                verdict=res["verdict"],
                risk_score=res["risk_score"],
                target_display=top_tactic,
                title=res["verdict_title"],
                detail=res["advice"],
            )
            res["family_alert_sent"] = True
        else:
            res["family_alert_sent"] = False
        return res

    @router.post("/v2/family/join")
    def family_join_endpoint(payload: FamilyJoinRequest, request: Request):
        try:
            return join_family_room(
                request.app.state.community_engine,
                family_code=payload.family_code,
                member_name=payload.member_name,
                member_role=payload.member_role,
                deletion_token=payload.deletion_token,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/v2/family/{family_code}/dashboard")
    def family_dashboard_endpoint(family_code: str, request: Request):
        try:
            return get_family_dashboard(request.app.state.community_engine, family_code)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.post("/v2/family/{family_code}/ack/{alert_id}")
    def family_ack_endpoint(family_code: str, alert_id: str, request: Request):
        try:
            ok = acknowledge_family_alert(request.app.state.community_engine, family_code, alert_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        if not ok:
            raise HTTPException(404, "Không tìm thấy cảnh báo gia đình.")
        return {"status": "ok"}

    @router.post("/v2/lookup")
    def lookup_multi_entity(payload: EntityLookupRequest, request: Request):
        try:
            res = lookup_entity(
                request.app.state.community_engine,
                payload.target_type,
                payload.query,
                bank_bin=payload.bank_bin,
            )
            if payload.family_code and res["risk_score"] >= 60:
                record_family_sos_alert(
                    request.app.state.community_engine,
                    family_code=payload.family_code,
                    member_name=payload.member_name,
                    alert_kind="entity_lookup",
                    verdict="high" if res["risk_level"] == "high" else "caution",
                    risk_score=res["risk_score"],
                    target_display=f"{payload.target_type.upper()}: {payload.query[:60]}",
                    title="Tra cứu trúng đối tượng bị cảnh báo lừa đảo",
                    detail=res["summary"],
                )
            return res
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.post("/v2/analyze-image")
    async def analyze_image_endpoint(
        request: Request,
        file: UploadFile = File(...),
        note: str = Form(default=""),
        family_code: str = Form(default=""),
        member_name: str = Form(default=""),
    ):
        raw_bytes = await file.read()
        settings = request.app.state.settings
        comm_eng = request.app.state.community_engine
        try:
            res = await analyze_screenshot_and_qr(
                raw_bytes=raw_bytes,
                user_note=note[:1000],
                community_engine=comm_eng,
                url_model=_model_v2(request) or request.app.state.model,
                gemini_api_key=settings.gemini_api_key,
                gemini_model=settings.gemini_model,
            )
            if family_code.strip() and res["risk_score"] >= 60:
                await run_in_threadpool(
                    record_family_sos_alert,
                    comm_eng,
                    family_code=family_code.strip(),
                    member_name=member_name.strip(),
                    alert_kind="vietqr_scam",
                    verdict=res["verdict"],
                    risk_score=res["risk_score"],
                    target_display="Mã VietQR / Ảnh chụp đáng ngờ",
                    title=res["verdict_title"],
                    detail=res["ai_explanation"][:240],
                )
                res["family_alert_sent"] = True
            return res
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/v2/reports")
    def get_public_reports(
        request: Request,
        target_type: str = Query(default="all", max_length=20),
        search: str = Query(default="", max_length=120),
        limit: int = Query(default=25, ge=1, le=60),
    ):
        return list_reports(
            request.app.state.community_engine,
            status="approved",
            target_type=target_type,
            search=search,
            limit=limit,
            include_evidence=False,
        )

    @router.get("/v2/reports/mine")
    def get_my_submitted_reports(
        request: Request,
        x_deletion_token: str = Header(min_length=16, max_length=128),
    ):
        items = list_my_reports(request.app.state.community_engine, x_deletion_token)
        return {"items": items}

    @router.get("/v2/reports/{report_id}")
    def get_single_report(report_id: str, request: Request):
        detail = get_report_detail(request.app.state.community_engine, report_id)
        if not detail or detail["status"] != "approved":
            raise HTTPException(404, "Không tìm thấy hồ sơ cảnh báo.")
        return detail

    @router.post("/v2/reports")
    async def submit_scam_report(
        request: Request,
        target_type: Literal["url", "bank", "phone", "social"] = Form(...),
        target_value: str = Form(..., min_length=3, max_length=1024),
        scam_category: str = Form(..., min_length=3, max_length=120),
        title: str = Form(..., min_length=6, max_length=240),
        description: str = Form(..., min_length=15, max_length=4000),
        bank_name: str = Form(default=""),
        bank_bin: str = Form(default=""),
        account_holder: str = Form(default=""),
        loss_amount_vnd: int = Form(default=0, ge=0, le=100_000_000_000),
        reporter_alias: str = Form(default="Người dùng ẩn danh"),
        deletion_token: str = Form(default=""),
        evidence: UploadFile | None = File(default=None),
    ):
        evidence_b64: str | None = None
        if evidence is not None and evidence.filename:
            raw = await evidence.read()
            if raw:
                try:
                    evidence_b64, _ = sanitize_and_compress_image(raw, max_side=900, quality=68)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from None

        resolved_bank_name = bank_name.strip()
        if bank_bin.strip() and not resolved_bank_name:
            resolved_bank_name = BANK_BINS.get(bank_bin.strip(), "")

        ai_score, ai_note = prescreen_community_report(
            target_type=target_type,
            target_value=target_value,
            scam_category=scam_category,
            title=title,
            description=description,
            loss_amount_vnd=loss_amount_vnd,
            has_evidence_image=bool(evidence_b64),
        )

        try:
            created = await run_in_threadpool(
                create_scam_report,
                request.app.state.community_engine,
                target_type=target_type,
                target_value=target_value,
                scam_category=scam_category,
                title=title,
                description=description,
                bank_name=resolved_bank_name or None,
                bank_bin=bank_bin.strip() or None,
                account_holder=account_holder or None,
                loss_amount_vnd=loss_amount_vnd,
                evidence_image_b64=evidence_b64,
                reporter_alias=reporter_alias,
                deletion_token=deletion_token.strip() or None,
                ai_review_score=ai_score,
                ai_review_note=ai_note,
            )
            return {
                "message": "Đã gửi phản ánh thành công! Hệ thống AI đã sơ duyệt và chuyển tới Quản trị viên xác nhận.",
                "report": created,
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.post("/v2/reports/{report_id}/confirm")
    async def confirm_scam_report(report_id: str, request: Request):
        updated = await run_in_threadpool(
            confirm_report, request.app.state.community_engine, report_id
        )
        if not updated:
            raise HTTPException(404, "Không tìm thấy cảnh báo để xác nhận.")
        return updated

    # ---------------- ADMIN MODERATION & LIVE CONFIG ----------------
    @router.get("/admin", response_class=HTMLResponse)
    def serve_admin_portal():
        return HTMLResponse(ADMIN_HTML)

    @router.get("/admin/api/reports")
    def admin_list_reports(
        request: Request,
        status: str = Query(default="pending", max_length=20),
        target_type: str = Query(default="all", max_length=20),
        search: str = Query(default="", max_length=120),
        x_admin_passcode: str | None = Header(default=None),
    ):
        _require_admin(request, x_admin_passcode)
        return list_reports(
            request.app.state.community_engine,
            status=status,
            target_type=target_type,
            search=search,
            limit=80,
            include_evidence=True,
        )

    @router.post("/admin/api/reports/{report_id}/moderate")
    def admin_moderate_report(
        report_id: str,
        payload: ModerateRequest,
        request: Request,
        x_admin_passcode: str | None = Header(default=None),
    ):
        _require_admin(request, x_admin_passcode)
        updated = moderate_report(
            request.app.state.community_engine,
            report_id,
            payload.action,
            payload.reviewer_note,
        )
        if not updated:
            raise HTTPException(404, "Không tìm thấy hồ sơ phản ánh.")
        return updated

    # ---------------- RESULT FEEDBACK (labelled data for the next model) ----------------
    @router.post("/v2/feedback")
    def submit_url_feedback(payload: UrlFeedbackRequest, request: Request):
        try:
            return create_url_feedback(
                request.app.state.community_engine,
                url=payload.url,
                user_label=payload.user_label,
                shown_verdict=payload.shown_verdict,
                shown_score=payload.shown_score,
                note=payload.note,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/admin/api/feedback")
    def admin_list_feedback(
        request: Request,
        status: str = Query(default="pending", max_length=20),
        x_admin_passcode: str | None = Header(default=None),
    ):
        _require_admin(request, x_admin_passcode)
        return list_url_feedback(request.app.state.community_engine, status=status)

    @router.post("/admin/api/feedback/{feedback_id}/moderate")
    def admin_moderate_feedback(
        feedback_id: str,
        payload: ModerateRequest,
        request: Request,
        x_admin_passcode: str | None = Header(default=None),
    ):
        _require_admin(request, x_admin_passcode)
        updated = moderate_url_feedback(
            request.app.state.community_engine, feedback_id, payload.action
        )
        if not updated:
            raise HTTPException(404, "Không tìm thấy phản hồi.")
        return updated

    @router.post("/admin/api/config/gemini")
    def admin_configure_gemini(
        payload: GeminiConfigRequest,
        request: Request,
        x_admin_passcode: str | None = Header(default=None),
    ):
        _require_admin(request, x_admin_passcode)
        key = payload.gemini_api_key.strip()
        try:
            env_path = Path(".env")
            if env_path.exists():
                update_env_secret(env_path, "LYNVERIS_GEMINI_API_KEY", key)
            request.app.state.settings.gemini_api_key = key
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"status": "ok", "gemini_configured": True}

    return router
