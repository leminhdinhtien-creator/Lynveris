"""Bounded public fetches and a script-free thumbnail in a fresh sandboxed Chromium."""

import base64
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import anyio
import httpx

from .redirects import BlockedDestination, _public_addresses
from .urls import BRANDS, inspect_url, parse_url
from .visual import difference_hash

CSP = (
    "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'none'; form-action 'none'; frame-src 'none'; base-uri 'none'"
)
LIMIT = 768 * 1024


async def fetch(url, limit=LIMIT):
    p = parse_url(url)
    port = 443 if p.scheme == "https" else 80
    checked = await _public_addresses(p, port)
    # Use a numeric peer, validated TLS server name and no system proxy/cookies.
    async with httpx.AsyncClient(trust_env=False, timeout=4) as client:
        for ip in sorted(checked, key=lambda address: ":" in address)[:3]:
            try:
                return await fetch_peer(client, p, ip, limit)
            except (httpx.ConnectTimeout, httpx.ConnectError):
                continue
        raise OSError("No checked public address responded")


async def fetch_peer(client, p, ip, limit):
    uri = httpx.URL(p.fetch_url).copy_with(host=ip)
    host = f"[{p.hostname}]" if ":" in p.hostname else p.hostname
    async with client.stream(
        "GET",
        uri,
        headers={"Host": host, "Accept-Encoding": "identity"},
        extensions={"sni_hostname": p.hostname},
    ) as response:
        headers = response.headers
        body = bytearray()
        if response.status_code == 200:
            if headers.get("content-encoding", "identity").lower() != "identity":
                raise ValueError("encoding")
            async for chunk in response.aiter_raw(chunk_size=16384):
                if len(body) + len(chunk) > limit:
                    raise ValueError("size")
                body.extend(chunk)
        return response.status_code, headers, bytes(body), ip


async def render(url, html, mime, executable):
    from playwright.async_api import async_playwright

    origin = httpx.URL(url)
    requests = 0
    main_served = False
    async with async_playwright() as automation:
        browser = await automation.chromium.launch(
            executable_path=executable or None,
            chromium_sandbox=True,
            args=[
                "--disable-background-networking",
                "--disable-quic",
                "--proxy-server=http://127.0.0.1:9",
                "--proxy-bypass-list=<-loopback>",
            ],
        )
        try:
            context = await browser.new_context(
                java_script_enabled=False,
                service_workers="block",
                accept_downloads=False,
                viewport={"width": 390, "height": 760},
            )
            page = await context.new_page()

            async def intercept(route):
                nonlocal requests, main_served
                req = route.request
                if req.is_navigation_request() and not main_served and req.frame == page.main_frame:
                    main_served = True
                    return await route.fulfill(
                        body=html, content_type=mime, headers={"Content-Security-Policy": CSP}
                    )
                uri = httpx.URL(req.url)
                if (
                    req.resource_type in {"image", "stylesheet"}
                    and requests < 14
                    and (uri.scheme, uri.host, uri.port)
                    == (origin.scheme, origin.host, origin.port)
                ):
                    requests += 1
                    try:
                        code, hdr, data, _ = await fetch(req.url, 250000)
                        typ = hdr.get("content-type", "").split(";")[0].lower()
                        if code == 200 and typ in {
                            "text/css",
                            "image/png",
                            "image/jpeg",
                            "image/webp",
                            "image/gif",
                        }:
                            return await route.fulfill(body=data, content_type=typ)
                    except (ValueError, OSError, httpx.HTTPError):
                        pass
                await route.abort()

            await context.route("**/*", intercept)
            await page.goto(url, wait_until="domcontentloaded", timeout=7000)
            with anyio.move_on_after(3):
                await page.wait_for_load_state("load")
            if not (await page.locator("body").inner_text(timeout=1800)).strip():
                return {"status": "empty"}
            fields = page.locator(
                'input[type=password]:visible,input[autocomplete="one-time-code"]:visible'
            )
            labels = []
            if await fields.count():
                field = fields.first
                otp = await field.get_attribute("autocomplete") == "one-time-code"
                labels.append(
                    "Biểu mẫu yêu cầu mã dùng một lần" if otp else "Biểu mẫu có ô mật khẩu"
                )
                page_title = (await page.title()).casefold()
                current_domain = parse_url(url).registered_domain
                for brand in BRANDS["brands"]:
                    if current_domain not in brand["domains"] and any(
                        token in page_title for token in brand["tokens"]
                    ):
                        labels.append(
                            f"Tiêu đề nhắc đến {brand['name']}. Miền {current_domain} khác các miền tham chiếu đã biết của tổ chức này."
                        )
                await field.evaluate(
                    "(el) => el.style.setProperty('outline','3px solid #cb351e','important')"
                )
            shot = await page.screenshot(type="jpeg", quality=65, timeout=4500)
            return {
                "status": "captured",
                "jpeg": base64.b64encode(shot).decode("ascii"),
                "title": (await page.title())[:160],
                "findings": labels,
                "fingerprint": difference_hash(shot),
            }
        finally:
            await browser.close()


class MetaRefresh(HTMLParser):
    def __init__(self):
        super().__init__()
        self.target = None
        self.base = None
        self.in_template = 0

    def handle_starttag(self, tag, attrs):
        if tag == "template":
            self.in_template += 1
        if self.in_template or tag not in {"base", "meta"}:
            return
        values = dict(attrs)
        if tag == "base" and self.base is None and values.get("href"):
            self.base = values["href"]
        if (
            tag == "meta"
            and self.target is None
            and (values.get("http-equiv") or "").strip().lower() == "refresh"
        ):
            match = re.fullmatch(
                r"""\s*([0-9]+(?:\.[0-9]+)?)\s*;\s*url\s*=\s*(.*?)\s*""",
                values.get("content") or "",
                flags=re.I,
            )
            if match and float(match[1]) <= 5:
                self.target = match[2].strip("'\"")

    def handle_endtag(self, tag):
        if tag == "template" and self.in_template:
            self.in_template -= 1


async def inspect_page(url, executable, *, on_destination=None):
    steps = []
    seen = set()
    result = {"status": "incomplete", "steps": steps, "preview": {"status": "unavailable"}}
    try:
        with anyio.fail_after(22):
            for _ in range(6):
                p = parse_url(url)
                if p.fetch_url in seen:
                    result["status"] = "loop"
                    break
                seen.add(p.fetch_url)
                code, hdr, body, ip = await fetch(url)
                steps.append(
                    {
                        "hostname": p.hostname,
                        "scheme": p.scheme,
                        "registered_domain": p.registered_domain,
                        "http_status": code,
                        "warnings": [
                            s.title for s in inspect_url(p).signals if s.severity == "strong"
                        ],
                    }
                )
                result["ip"] = ip
                if code in {301, 302, 303, 307, 308}:
                    location = hdr.get("location", "")
                    if not location or "\\" in location or any(c.isspace() for c in location):
                        break
                    url = urljoin(url, location)
                    continue
                if code == 200:
                    mime = hdr.get("content-type", "")
                    is_html = mime.split(";")[0].strip().lower() == "text/html"
                    if is_html:
                        refresh = MetaRefresh()
                        refresh.feed(body[:65536].decode("utf-8", errors="replace"))
                        if refresh.target:
                            url = urljoin(urljoin(url, refresh.base or ""), refresh.target)
                            steps[-1]["via"] = "meta_refresh"
                            continue
                    result["status"] = "complete"
                    if on_destination is not None:
                        on_destination(p.fetch_url)
                    if is_html:
                        try:
                            from playwright.async_api import Error as BrowserError

                            try:
                                result["preview"] = await render(
                                    p.fetch_url, body, mime, executable
                                )
                            except BrowserError:
                                result["preview"] = {"status": "browser_unavailable"}
                        except ImportError:
                            result["preview"] = {"status": "browser_unavailable"}
                break
            else:
                result["status"] = "limit"
    except BlockedDestination:
        result["status"] = "blocked"
    except TimeoutError:
        result["preview"]["status"] = "timeout"
        if result["status"] != "complete":
            result["status"] = "timeout"
    except (ValueError, OSError, httpx.HTTPError):
        pass
    return result


def url_key(url):
    p = parse_url(url)
    return hashlib.sha256(p.fetch_url.encode()).hexdigest()
