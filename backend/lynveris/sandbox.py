"""Isolated Headless Browser Sandbox, Redirect Chain Unwrapper & DOM Brand Impersonation Engine."""

import asyncio
import base64
import io
import re
import secrets
import socket
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from PIL import Image

from .brand_registry import BRANDS as BRANDS_V2
from .brand_registry import (
    is_public_sector_host,
    is_trusted_host,
    match_brand,
    official_brand_for_host,
)
from .infra_inspector import SsrfBlockedError, is_public_ip, resolve_public_ips
from .urls import UrlError, parse_url

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

OTP_PATTERNS = re.compile(
    r"\b(otp|smart\s*otp|mã\s*xác\s*thực|ma\s*xac\s*thuc|mã\s*pin|verification\s*code)\b",
    re.IGNORECASE,
)
ID_CARD_PATTERNS = re.compile(
    r"\b(cccd|cmnd|căn\s*cước|số\s*thẻ|cvv|cvc|card\s*number|hạn\s*thẻ)\b",
    re.IGNORECASE,
)
URGENCY_PATTERNS = re.compile(
    r"(khóa\s*tài\s*khoản|tạm\s*khóa|trong\s*24\s*giờ|xác\s*minh\s*ngay|"
    r"trúng\s*thưởng|hoàn\s*tiền\s*nhiệm\s*vụ|tài\s*khoản\s*bất\s*thường|"
    r"nâng\s*cấp\s*định\s*danh|đồng\s*bộ\s*dữ\s*liệu)",
    re.IGNORECASE,
)


def _find_local_browser_executable() -> str | None:
    for candidate in CHROME_PATHS:
        if Path(candidate).exists():
            return candidate
    return None


def read_only_browser_route():
    @lru_cache(maxsize=256)
    def public_host(host: str) -> bool:
        try:
            addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except OSError:
            return False
        return bool(addresses) and all(is_public_ip(record[4][0]) for record in addresses)

    def guard(route):
        request = route.request
        parts = urlsplit(request.url)
        if parts.scheme.lower() in {"data", "blob", "about"}:
            return route.continue_()
        if request.method not in {"GET", "HEAD"} or parts.scheme.lower() not in {"http", "https"}:
            return route.abort()
        if parts.username is not None or not parts.hostname or not public_host(parts.hostname):
            return route.abort()
        return route.continue_()

    return guard


def analyze_dom_and_brands(html: str, final_url: str) -> dict:
    """Inspect HTML/DOM structure for credential harvesting, APK lures, and brand impersonation."""
    soup = BeautifulSoup(html or "", "html.parser")

    title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:300]
    meta_desc = ""
    og_site = ""
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or meta.get("property") or "").lower()
        content = (meta.get("content") or "").strip()
        if name == "description" and not meta_desc:
            meta_desc = content[:300]
        elif name == "og:site_name" and not og_site:
            og_site = content[:160]

    headings = [
        h.get_text(" ", strip=True)[:160]
        for h in soup.find_all(["h1", "h2", "h3"])[:8]
        if h.get_text(strip=True)
    ]

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    visible_text = soup.get_text(" ", strip=True)
    visible_snippet = re.sub(r"\s+", " ", visible_text)[:1200]

    try:
        parsed_final = parse_url(final_url)
        final_host = parsed_final.hostname
        final_reg = parsed_final.registered_domain or parsed_final.hostname
    except UrlError:
        parts = urlsplit(final_url)
        final_host = (parts.hostname or "").lower()
        final_reg = final_host

    forms = soup.find_all("form")
    inputs = soup.find_all("input")
    has_password = False
    has_otp = False
    has_id_or_card = False
    cross_origin_actions: list[str] = []
    telegram_exfil = False

    for inp in inputs:
        inp_type = (inp.get("type") or "text").lower()
        attrs_blob = " ".join(
            str(inp.get(k) or "") for k in ("name", "id", "placeholder", "aria-label")
        )
        if inp_type == "password":
            has_password = True
        if OTP_PATTERNS.search(attrs_blob):
            has_otp = True
        if ID_CARD_PATTERNS.search(attrs_blob):
            has_id_or_card = True

    if OTP_PATTERNS.search(visible_snippet) and len(inputs) >= 1:
        has_otp = True
    if ID_CARD_PATTERNS.search(visible_snippet) and len(inputs) >= 1:
        has_id_or_card = True

    for form in forms:
        action = (form.get("action") or "").strip()
        if action.startswith(("http://", "https://")):
            action_host = (urlsplit(action).hostname or "").lower()
            if action_host and final_reg and not action_host.endswith(final_reg):
                cross_origin_actions.append(action_host)
            if "api.telegram.org" in action_host:
                telegram_exfil = True

    raw_lower = (html or "").lower()
    if "api.telegram.org/bot" in raw_lower:
        telegram_exfil = True

    apk_links: list[str] = []
    mailto_emails: list[str] = []
    tel_phones: list[str] = []
    has_bct_badge = "online.gov.vn" in raw_lower or "đã thông báo bộ công thương" in raw_lower
    for a_tag in soup.find_all("a", href=True):
        href = str(a_tag["href"]).strip()
        if re.search(r"\.apk(\?|$)", href, re.IGNORECASE):
            apk_links.append(href[:200])
        elif href.lower().startswith("mailto:"):
            em = href[7:].split("?")[0].strip().lower()
            if "@" in em and em not in mailto_emails:
                mailto_emails.append(em)
        elif href.lower().startswith("tel:"):
            ph = re.sub(r"[^\d+]", "", href[4:])
            if len(ph) >= 8 and ph not in tel_phones:
                tel_phones.append(ph)

    # Extract contact emails, hotlines, Vietnamese Enterprise Tax ID (MST), and policy cues from page text
    text_for_contacts = re.sub(r"\s+", " ", visible_text)[:6000]
    for em_m in re.finditer(
        r"\b[a-zA-Z0-9._%+-]+@(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,10}\b",
        text_for_contacts,
    ):
        em = em_m.group(0).lower()
        if not em.endswith((".png", ".jpg", ".jpeg", ".svg", ".webp")) and em not in mailto_emails:
            mailto_emails.append(em)

    for ph_m in re.finditer(
        r"(?<!\d)(?:1900|1800|(?:\+?84|0)(?:24|28|3|5|7|8|9))[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}\b",
        text_for_contacts,
    ):
        ph_clean = re.sub(r"[^\d+]", "", ph_m.group(0))
        if 8 <= len(ph_clean) <= 13 and ph_clean not in tel_phones:
            tel_phones.append(ph_clean)

    tax_id: str | None = None
    tax_m = re.search(
        r"(?:mã\s*số\s*thuế|mã\s*số\s*doanh\s*nghiệp|m\.s\.d\.n|\bmst\b|đkkd)"
        r"[^0-9]{0,20}(\d{10}(?:-\d{3})?)\b",
        text_for_contacts,
        flags=re.IGNORECASE,
    )
    if tax_m:
        tax_id = tax_m.group(1)

    has_same_domain_email = bool(
        final_reg
        and any(e.endswith(f"@{final_reg}") or e.endswith(f".{final_reg}") for e in mailto_emails)
    )
    has_privacy_or_terms = bool(
        re.search(
            r"(chính\s*sách\s*bảo\s*mật|điều\s*khoản\s*sử\s*dụng|quyền\s*riêng\s*tư|privacy\s*policy|terms\s*of\s*service)",
            text_for_contacts,
            flags=re.IGNORECASE,
        )
    )

    urgency_matches = list({m.group(0) for m in URGENCY_PATTERNS.finditer(visible_snippet)})[:5]

    # Brand matching: compare prominent identity claims (title, og:site_name, headings) vs final domain!
    prominent_text = " | ".join([title, og_site, *headings[:3]]).lower()
    full_text_lower = f"{prominent_text} | {meta_desc.lower()} | {visible_snippet[:500].lower()}"

    # Same registry as the URL-only path, so a domain is judged identically with or without
    # the sandbox. User-content platforms (docs.google.com, facebook.com pages...) are never
    # "verified": the platform is real but the page author is unknown.
    verified_brand: dict | None = official_brand_for_host(final_host)
    platform = match_brand(final_host)
    impersonated_brands: list[dict] = []

    # Public-sector hosts (.gov.vn/.edu.vn) legitimately mention national services, so naming
    # them is not impersonation there; compromised public sites are left to threat intel.
    if not verified_brand and not is_public_sector_host(final_host):
        for brand in BRANDS_V2:
            if platform and brand["name"] == platform.name:
                continue  # a Google Form saying "Google" is not impersonating Google
            matched_kw = None
            for kw in brand.get("keywords", []):
                if kw.lower() in full_text_lower:
                    matched_kw = kw
                    break
            if not matched_kw:
                for tok in brand.get("tokens", []):
                    if len(tok) >= 4 and re.search(
                        rf"\b{re.escape(tok.lower())}\b", prominent_text
                    ):
                        matched_kw = tok
                        break
            if matched_kw:
                impersonated_brands.append(
                    {
                        "name": brand["name"],
                        "matched_evidence": matched_kw,
                        "official_domains": brand["domains"],
                        "actual_domain": final_reg,
                    }
                )

    return {
        "title": title,
        "meta_description": meta_desc,
        "og_site_name": og_site,
        "headings": headings[:5],
        "visible_text_excerpt": visible_snippet[:600],
        "form_count": len(forms),
        "input_count": len(inputs),
        "has_password_field": has_password,
        "has_otp_field": has_otp,
        "has_card_or_id_field": has_id_or_card,
        "has_apk_download": bool(apk_links),
        "apk_links": apk_links[:3],
        "cross_origin_form_hosts": list(dict.fromkeys(cross_origin_actions))[:5],
        "telegram_bot_exfiltration": telegram_exfil,
        "urgency_phrases": urgency_matches,
        "verified_official_brand": verified_brand,
        "impersonated_brands": impersonated_brands[:3],
        "contacts": {
            "emails": mailto_emails[:3],
            "phones": tel_phones[:3],
            "tax_id": tax_id,
            "has_same_domain_email": has_same_domain_email,
            "has_privacy_or_terms": has_privacy_or_terms,
            "has_bct_badge": has_bct_badge,
        },
    }


async def unwrap_http_redirects(start_url: str, max_hops: int = 8) -> tuple[list[dict], str, str]:
    """Follow HTTP 3xx redirects safely with per-hop SSRF validation. Returns (hops, final_url, html)."""
    hops: list[dict] = []
    current_url = start_url
    html_body = ""

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    async with httpx.AsyncClient(follow_redirects=False, timeout=6.0, verify=False) as client:
        for step in range(1, max_hops + 1):
            parts = urlsplit(current_url)
            host = (parts.hostname or "").rstrip(".")
            if not host or parts.scheme.lower() not in {"http", "https"}:
                break
            await resolve_public_ips(host)

            t0 = time.perf_counter()
            resp = await client.get(current_url, headers=headers)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            location = resp.headers.get("location")
            is_redirect = resp.status_code in {301, 302, 303, 307, 308} and bool(location)
            hops.append(
                {
                    "step": step,
                    "url": current_url,
                    "hostname": host.lower(),
                    "status_code": resp.status_code,
                    "elapsed_ms": elapsed_ms,
                    "kind": f"http_{resp.status_code}" if is_redirect else "destination",
                }
            )
            if is_redirect and location:
                current_url = urljoin(current_url, location.strip())
                continue

            ctype = (resp.headers.get("content-type") or "").lower()
            if "html" in ctype or not ctype:
                html_body = resp.text[:350000]
            break

    return hops, current_url, html_body


AUTH_ERROR_PATTERNS = re.compile(
    r"(sai\s*(tài\s*khoản|mật\s*khẩu|thông\s*tin)|không\s*(đúng|chính\s*xác|tồn\s*tại)|"
    r"invalid|incorrect|wrong\s*password|authentication\s*failed|login\s*failed|thất\s*bại)",
    re.IGNORECASE,
)


def _is_trusted_or_official_host(hostname: str) -> bool:
    return is_trusted_host(hostname)


def evaluate_canary_reaction(
    *,
    after_html: str,
    after_url: str,
    exfil_hosts: list[str],
    telegram_caught: bool,
) -> dict:
    """Classify how an unverified login page reacted to synthetic wrong credentials."""
    if telegram_caught or exfil_hosts:
        target_desc = "Telegram Bot API" if telegram_caught else ", ".join(exfil_hosts[:3])
        return {
            "executed": True,
            "status": "exfiltration_caught",
            "suspicious": True,
            "detail": (
                f"BẮT QUẢ TANG: Khi bơm tài khoản chim mồi giả, trang web lập tức tuồn mật khẩu "
                f"ra máy chủ thu thập bên ngoài ({target_desc})!"
            ),
        }

    after_dom = analyze_dom_and_brands(after_html, after_url)
    snippet = after_dom.get("visible_text_excerpt") or ""
    has_auth_error = bool(AUTH_ERROR_PATTERNS.search(snippet))

    if not has_auth_error and (
        after_dom.get("has_otp_field")
        or after_dom.get("has_card_or_id_field")
        or not after_dom.get("has_password_field")
    ):
        return {
            "executed": True,
            "status": "fake_login_accepted",
            "suspicious": True,
            "detail": (
                "CẢNH BÁO GIẢ MẠO: Trang web chấp nhận cả tài khoản/mật khẩu chim mồi sai 100% "
                "mà không báo lỗi, chuyển tiếp sang bước thu thập OTP/thông tin!"
            ),
        }

    return {
        "executed": True,
        "status": "rejected_normally",
        "suspicious": False,
        "detail": "Máy chủ từ chối tài khoản chim mồi sai như hệ thống xác thực thông thường.",
    }


def detect_mobile_cloaking(
    *,
    desktop_html: str,
    desktop_final_url: str,
    mobile_dom: dict | None,
    mobile_final_url: str,
) -> dict:
    """Detect mobile-only phishing evasion comparing Desktop HTTP response vs Mobile Android Sandbox."""
    if not mobile_dom:
        return {"detected": False, "detail": "Chưa đủ dữ liệu đối chiếu đa thiết bị."}

    m_host = (urlsplit(mobile_final_url).hostname or "").lower().rstrip(".")
    if not m_host or _is_trusted_or_official_host(m_host):
        return {
            "detected": False,
            "detail": "Giao diện di động đồng nhất trên cổng đã xác thực.",
        }

    d_host = (urlsplit(desktop_final_url).hostname or "").lower().rstrip(".")
    try:
        d_reg = (parse_url(desktop_final_url).registered_domain or d_host).lower()
    except UrlError:
        d_reg = d_host
    try:
        m_reg = (parse_url(mobile_final_url).registered_domain or m_host).lower()
    except UrlError:
        m_reg = m_host

    mobile_lure = bool(
        mobile_dom.get("has_password_field")
        or mobile_dom.get("has_otp_field")
        or mobile_dom.get("has_apk_download")
        or mobile_dom.get("impersonated_brands")
    )
    if d_reg and m_reg and d_reg != m_reg and mobile_lure:
        return {
            "detected": True,
            "kind": "domain_cloaking",
            "detail": (
                f"PHÁT HIỆN ẨN MÌNH DI ĐỘNG (Cloaking): Máy tính nhận trang '{d_reg}', "
                f"nhưng điện thoại tại Việt Nam bị chuyển hướng ngầm sang '{m_reg}' chứa bẫy thu thập thông tin!"
            ),
        }

    if desktop_html and len(desktop_html.strip()) > 600:
        d_dom = analyze_dom_and_brands(desktop_html, desktop_final_url)
        desktop_clean = not (
            d_dom.get("has_password_field")
            or d_dom.get("has_otp_field")
            or d_dom.get("has_apk_download")
        )
        # Exclude empty SPA root containers that simply render via JS
        is_spa_shell = len((d_dom.get("visible_text_excerpt") or "").strip()) < 80
        if (
            desktop_clean
            and not is_spa_shell
            and (mobile_dom.get("has_otp_field") or mobile_dom.get("has_apk_download"))
        ):
            return {
                "detected": True,
                "kind": "content_cloaking",
                "detail": (
                    "PHÁT HIỆN ĐÁNH TRÁO GIAO DIỆN: Phản hồi cho máy tính hoàn toàn sạch, "
                    "nhưng trình duyệt di động lại xuất hiện yêu cầu OTP / tải tệp .APK!"
                ),
            }

    return {
        "detected": False,
        "detail": "Không phát hiện hành vi đánh tráo nội dung giữa Máy tính và Điện thoại.",
    }


_SANDBOX_VIDEO_CACHE: OrderedDict[str, bytes] = OrderedDict()
_MAX_CACHED_VIDEOS = 20


def _store_sandbox_video(webm_bytes: bytes) -> str | None:
    if not webm_bytes:
        return None
    vid = secrets.token_urlsafe(12)
    _SANDBOX_VIDEO_CACHE[vid] = webm_bytes
    if len(_SANDBOX_VIDEO_CACHE) > _MAX_CACHED_VIDEOS:
        _SANDBOX_VIDEO_CACHE.popitem(last=False)
    return vid


def get_sandbox_video_bytes(video_id: str) -> bytes | None:
    data = _SANDBOX_VIDEO_CACHE.get(video_id)
    if data is not None:
        _SANDBOX_VIDEO_CACHE.move_to_end(video_id)
    return data


def _compress_screenshot_png(png_bytes: bytes) -> str:
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((960, 640), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=70, optimize=True)
        b64 = base64.b64encode(out.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"


def _sync_playwright_capture(target_url: str, timeout_sec: float = 18.0) -> dict:
    """Run Playwright in a dedicated worker thread (avoids Windows Proactor/Selector loop conflicts)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    exe_path = _find_local_browser_executable()
    nav_urls: list[str] = []

    with sync_playwright() as pw:
        launch_kwargs: dict = {
            "headless": True,
            "args": [
                "--disable-gpu",
                "--disable-extensions",
                "--disable-dev-shm-usage",
                "--mute-audio",
                "--no-first-run",
            ],
        }
        if exe_path:
            launch_kwargs["executable_path"] = exe_path

        browser = pw.chromium.launch(**launch_kwargs)
        try:
            context = browser.new_context(
                viewport={"width": 430, "height": 820},
                device_scale_factor=1.25,
                is_mobile=True,
                has_touch=True,
                locale="vi-VN",
                timezone_id="Asia/Ho_Chi_Minh",
                accept_downloads=False,
                service_workers="block",
                ignore_https_errors=True,
                user_agent=(
                    "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
                ),
            )

            _ssrf_route_guard = read_only_browser_route()
            context.route("**/*", _ssrf_route_guard)
            page = context.new_page()
            page.on(
                "framenavigated",
                lambda frame: (
                    nav_urls.append(frame.url)
                    if frame == page.main_frame and frame.url.startswith(("http://", "https://"))
                    else None
                ),
            )

            t_start = time.perf_counter()
            try:
                page.goto(
                    target_url,
                    wait_until="domcontentloaded",
                    timeout=int(timeout_sec * 1000),
                )
                page.wait_for_timeout(900)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(400)
            render_time_ms = int((time.perf_counter() - t_start) * 1000)
            final_url = page.url
            html = page.content()[:350000]
            png_bytes = page.screenshot(type="png", full_page=False)
            screenshot_b64 = _compress_screenshot_png(png_bytes)

            canary_result = {
                "executed": False,
                "status": "not_applicable",
                "suspicious": False,
                "detail": "Sandbox quan sát trang ở chế độ chỉ đọc.",
            }

            context.close()

            # Capture Desktop Viewport (1366x768) screenshot & Anti-Cloaking comparison in the same Chromium process
            desktop_screenshot_b64: str | None = None
            desktop_rendered_html = ""
            desktop_rendered_url = final_url
            try:
                desk_ctx = browser.new_context(
                    viewport={"width": 1366, "height": 768},
                    device_scale_factor=1.0,
                    is_mobile=False,
                    locale="vi-VN",
                    timezone_id="Asia/Ho_Chi_Minh",
                    accept_downloads=False,
                    service_workers="block",
                    ignore_https_errors=True,
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                )
                desk_ctx.route("**/*", _ssrf_route_guard)
                desk_page = desk_ctx.new_page()
                try:
                    desk_page.goto(
                        target_url,
                        wait_until="domcontentloaded",
                        timeout=int(min(7.0, timeout_sec) * 1000),
                    )
                    desk_page.wait_for_timeout(600)
                except PlaywrightTimeoutError:
                    desk_page.wait_for_timeout(250)
                desktop_rendered_url = desk_page.url
                desktop_rendered_html = desk_page.content()[:250000]
                desk_png = desk_page.screenshot(type="png", full_page=False)
                desktop_screenshot_b64 = _compress_screenshot_png(desk_png)
                desk_ctx.close()
            except Exception:
                pass

            return {
                "status": "captured",
                "final_url": final_url,
                "nav_urls": nav_urls,
                "html": html,
                "screenshot_b64": screenshot_b64,
                "desktop_screenshot_b64": desktop_screenshot_b64,
                "canary_screenshot_b64": None,
                "mobile_frames": [],
                "desktop_frames": [],
                "mobile_video_url": None,
                "desktop_video_url": None,
                "desktop_rendered_html": desktop_rendered_html,
                "desktop_rendered_url": desktop_rendered_url,
                "render_time_ms": render_time_ms,
                "canary_probe": canary_result,
            }
        finally:
            browser.close()


async def run_sandbox_inspection(
    original_url: str,
    *,
    enable_browser: bool = True,
    timeout_sec: float = 12.0,
) -> dict:
    """Full Sandbox pipeline: SSRF check -> HTTP redirect chain -> Headless Browser screenshot & JS redirect -> DOM analysis."""
    parts = urlsplit(original_url)
    initial_host = (parts.hostname or "").rstrip(".")
    try:
        await resolve_public_ips(initial_host)
    except SsrfBlockedError as exc:
        return {
            "status": "blocked_ssrf",
            "detail": str(exc),
            "initial_url": original_url,
            "final_url": original_url,
            "redirect_count": 0,
            "domain_changed": False,
            "hops": [],
            "screenshot_b64": None,
            "dom": None,
        }
    except ValueError as exc:
        return {
            "status": "dns_failed",
            "detail": str(exc),
            "initial_url": original_url,
            "final_url": original_url,
            "redirect_count": 0,
            "domain_changed": False,
            "hops": [],
            "screenshot_b64": None,
            "dom": None,
        }

    hops: list[dict] = []
    final_url = original_url
    html = ""
    desktop_html = ""
    desktop_final_url = original_url
    screenshot_b64: str | None = None
    desktop_screenshot_b64: str | None = None
    canary_screenshot_b64: str | None = None
    mobile_frames: list[dict] = []
    desktop_frames: list[dict] = []
    mobile_video_url: str | None = None
    desktop_video_url: str | None = None
    render_time_ms = 0
    canary_probe: dict = {
        "executed": False,
        "status": "not_applicable",
        "suspicious": False,
        "detail": "Chưa kích hoạt bơm tài khoản chim mồi.",
    }
    sandbox_status = "http_only"
    detail_msg = "Đã kiểm tra đường dẫn trực tiếp."

    try:
        hops, final_url, html = await unwrap_http_redirects(original_url)
        desktop_html = html
        desktop_final_url = final_url
    except SsrfBlockedError as exc:
        return {
            "status": "blocked_ssrf",
            "detail": str(exc),
            "initial_url": original_url,
            "final_url": final_url,
            "redirect_count": max(0, len(hops) - 1),
            "domain_changed": False,
            "hops": hops,
            "screenshot_b64": None,
            "dom": None,
        }
    except Exception as exc:
        detail_msg = f"Không phản hồi qua HTTP tiêu chuẩn ({type(exc).__name__}), chuyển sang trình duyệt cô lập."

    if enable_browser:
        try:
            # Verify final_url host before launching headless browser
            f_host = (urlsplit(final_url).hostname or initial_host).rstrip(".")
            await resolve_public_ips(f_host)
            pw_res = await asyncio.wait_for(
                asyncio.to_thread(_sync_playwright_capture, final_url, timeout_sec),
                timeout=timeout_sec + 18.0,
            )
            sandbox_status = "captured"
            screenshot_b64 = pw_res["screenshot_b64"]
            desktop_screenshot_b64 = pw_res.get("desktop_screenshot_b64")
            canary_screenshot_b64 = pw_res.get("canary_screenshot_b64")
            mobile_frames = pw_res.get("mobile_frames") or []
            desktop_frames = pw_res.get("desktop_frames") or []
            mobile_video_url = pw_res.get("mobile_video_url")
            desktop_video_url = pw_res.get("desktop_video_url")
            render_time_ms = int(pw_res.get("render_time_ms") or 0)
            if pw_res.get("desktop_rendered_html"):
                desktop_html = pw_res["desktop_rendered_html"]
                desktop_final_url = pw_res.get("desktop_rendered_url") or desktop_final_url
            canary_probe = pw_res.get("canary_probe") or canary_probe
            pw_final = pw_res["final_url"]
            if pw_res.get("html"):
                html = pw_res["html"]

            # Append JS / Meta-refresh hops if browser landed somewhere beyond HTTP 3xx!
            known_urls = {h["url"] for h in hops}
            for nav_u in pw_res.get("nav_urls", []):
                if nav_u not in known_urls:
                    n_host = (urlsplit(nav_u).hostname or "").lower()
                    hops.append(
                        {
                            "step": len(hops) + 1,
                            "url": nav_u,
                            "hostname": n_host,
                            "status_code": 200,
                            "elapsed_ms": 0,
                            "kind": "js_or_meta_redirect",
                        }
                    )
                    known_urls.add(nav_u)
            if pw_final and pw_final not in known_urls:
                hops.append(
                    {
                        "step": len(hops) + 1,
                        "url": pw_final,
                        "hostname": (urlsplit(pw_final).hostname or "").lower(),
                        "status_code": 200,
                        "elapsed_ms": 0,
                        "kind": "final_rendered",
                    }
                )
            if pw_final:
                final_url = pw_final
            detail_msg = "Đã mở trang an toàn trong Sandbox cô lập và chụp ảnh màn hình thực tế."
        except SsrfBlockedError as exc:
            return {
                "status": "blocked_ssrf",
                "detail": str(exc),
                "initial_url": original_url,
                "final_url": final_url,
                "redirect_count": max(0, len(hops) - 1),
                "domain_changed": False,
                "hops": hops,
                "screenshot_b64": None,
                "dom": None,
            }
        except Exception as exc:
            sandbox_status = "http_fallback" if html else "unreachable"
            detail_msg = (
                "Đã phân tích phản hồi HTTP/HTML (trình duyệt chụp ảnh quá thời gian chờ hoặc bị trang chặn)."
                if html
                else f"Trang đích hiện không truy cập được hoặc đã ngừng hoạt động ({type(exc).__name__})."
            )

    dom_info = analyze_dom_and_brands(html, final_url) if html else None
    cloaking_info = detect_mobile_cloaking(
        desktop_html=desktop_html,
        desktop_final_url=desktop_final_url,
        mobile_dom=dom_info,
        mobile_final_url=final_url,
    )

    try:
        init_p = parse_url(original_url)
        init_dom = (init_p.registered_domain or init_p.hostname).lower()
    except UrlError:
        init_dom = initial_host.lower()

    try:
        fin_p = parse_url(final_url)
        fin_dom = (fin_p.registered_domain or fin_p.hostname).lower()
    except UrlError:
        fin_dom = (urlsplit(final_url).hostname or initial_host).lower()

    domain_changed = bool(init_dom and fin_dom and init_dom != fin_dom)
    redirect_count = max(0, len(hops) - 1)

    return {
        "status": sandbox_status,
        "detail": detail_msg,
        "initial_url": original_url,
        "final_url": final_url,
        "initial_domain": init_dom,
        "final_domain": fin_dom,
        "domain_changed": domain_changed,
        "redirect_count": redirect_count,
        "hops": hops,
        "screenshot_b64": screenshot_b64,
        "desktop_screenshot_b64": desktop_screenshot_b64,
        "canary_screenshot_b64": canary_screenshot_b64,
        "mobile_frames": mobile_frames,
        "desktop_frames": desktop_frames,
        "mobile_video_url": mobile_video_url,
        "desktop_video_url": desktop_video_url,
        "render_time_ms": render_time_ms,
        "dom": dom_info,
        "canary_probe": canary_probe,
        "cloaking": cloaking_info,
    }
