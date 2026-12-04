import time
from collections import OrderedDict
from typing import Literal
from uuid import UUID, uuid4

import anyio
from fastapi import APIRouter, HTTPException
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from .community import evidence, receipt, submit
from .domain_info import details
from .preview import inspect_page, url_key
from .schemas import RedirectRequest
from .urls import UrlError, parse_url


class Submission(RedirectRequest):
    kind: Literal["phishing", "mistake"]
    note: str = Field(min_length=4, max_length=800)
    evidence_id: UUID | None = None


def create_router(engine, executable):
    router = APIRouter(prefix="/v1")
    capacity = anyio.CapacityLimiter(2)
    captures = OrderedDict()

    def checked(url):
        try:
            return parse_url(url)
        except UrlError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.post("/inspect")
    async def inspect(request: RedirectRequest):
        p = checked(request.url)
        try:
            capacity.acquire_nowait()
        except anyio.WouldBlock:
            raise HTTPException(429, "Máy quét đang bận. Hãy thử lại.") from None
        try:
            result = await inspect_page(p.original, executable)
            steps = result["steps"]
            preview = result["preview"]
            location = steps[-1] if steps else {}
            domain = location.get("registered_domain") or location.get("hostname")
            result["domain_info"] = (
                await details(domain, result["ip"]) if domain and result.get("ip") else {}
            )
            key = url_key(p.original)
            result.update(
                await run_in_threadpool(
                    evidence,
                    engine,
                    key,
                    location.get("hostname", p.hostname),
                    preview.get("fingerprint"),
                )
            )
            now = time.monotonic()
            while captures and next(iter(captures.values()))[0] < now:
                captures.popitem(last=False)
            if preview.get("jpeg"):
                token = str(uuid4())
                captures[token] = (now + 600, key, preview, location.get("hostname") or p.hostname)
                if len(captures) > 64:
                    captures.popitem(last=False)
                result["evidence_id"] = token
            return result
        finally:
            capacity.release()

    @router.post("/reports", status_code=201)
    def report(request: Submission):
        p = checked(request.url)
        key = url_key(p.original)
        if len(request.note.strip()) < 4:
            raise HTTPException(422, "Vui lòng mô tả lý do phản ánh.")
        capture = captures.get(str(request.evidence_id))
        if request.evidence_id and (
            not capture or capture[0] < time.monotonic() or capture[1] != key
        ):
            raise HTTPException(422, "Ảnh đã hết hiệu lực. Hãy phân tích lại.")
        return submit(
            engine,
            key,
            capture[3] if capture else p.hostname,
            request.kind,
            request.note.strip(),
            capture[2] if capture else {},
        )

    @router.get("/reports/{ticket}")
    def status(ticket: UUID):
        row = receipt(engine, str(ticket))
        if row is None:
            raise HTTPException(404, "Không tìm thấy phiếu.")
        return row

    return router
