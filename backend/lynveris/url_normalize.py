"""Read a pasted link the way a browser will open it, and record every trick it used.

Python's URL parser and a browser can disagree about which site an address opens:

* ``https://evil.top\\@vietcombank.com.vn`` - a browser turns "\\" into "/" and opens evil.top,
  while a plain parser reads "vietcombank.com.vn" after the "@";
* ``https://vietcombank%2Ecom%2Evn.evil.top`` - a browser decodes "%2E" in the host to ".";
* ``http://2130706433/`` or ``http://0x7f.1/`` - a browser reads these as IPv4 addresses;
* invisible characters (zero-width space, soft hyphen) and full-width dots are dropped or
  mapped by the browser, but hide the address from SMS filters and from people;
* tab / new-line characters inside an address are removed by the browser.

Links shared as warnings are often "defanged" (``hxxps://abc[.]top``); they are turned back so
they can be checked. Inputs that are not web links (email, phone, scripts, app links) are
recognised and either converted (email -> its domain) or refused with a helpful message.

``browser_view`` returns the address to analyse plus ``InputNote`` items that the verdict uses
as reasons. A trick only counts as danger when the site that really opens is not an official
one: ``https://vietcombank.com.vn\\@x`` opens Vietcombank itself, so it is only noted.
"""

import ipaddress
import re
from dataclasses import asdict, dataclass
from urllib.parse import unquote

from .brand_registry import match_brand
from .urls import UrlError, parse_url

INVISIBLE_CHARS = "​‌‍‎‏⁠⁡⁢⁣⁤﻿­᠎"
_INVISIBLE = dict.fromkeys(map(ord, INVISIBLE_CHARS), None)
# Right-to-left overrides make "moc.knab..." display reversed: only ever used to fake a name.
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
# Ideographic / full-width / half-width full stops: IDNA maps them to "." in host names.
ODD_DOTS = dict.fromkeys(map(ord, "。．｡"), ".")
_DEFANG = (
    (
        re.compile(r"(?<![a-z])h(?:xx|\*\*)p(s?)(?=(?::|\[:\])//)", re.I),
        lambda m: "http" + m.group(1).lower(),
    ),
    (re.compile(r"\[:\]//|\[://\]"), "://"),
    (re.compile(r"\[\s*\.\s*\]|\(\s*\.\s*\)|\{\s*\.\s*\}|\[dot\]|\(dot\)|\{dot\}", re.I), "."),
)
_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):")
_EMAIL = re.compile(
    r"^(?:mailto:)?([A-Za-z0-9._%+\-]+)@([A-Za-z0-9.\-]+\.[A-Za-z]{2,24})(?:\?.*)?$"
)
_PHONE_SCHEMES = {"tel", "sms", "smsto", "callto"}
_SCRIPT_SCHEMES = {"javascript", "data", "vbscript", "blob"}
_LOCAL_SCHEMES = {"file", "about", "chrome", "content", "edge", "view-source"}
_APP_SCHEMES = {
    "intent",
    "market",
    "zalo",
    "fb",
    "fb-messenger",
    "viber",
    "whatsapp",
    "tg",
    "momo",
    "vnpay",
    "itms-apps",
    "itms-services",
}
# WHATWG forbidden host code points: a host that decodes to one of them never opens.
_FORBIDDEN_HOST = re.compile(r"[\x00-\x20#/:<>?@\[\\\]^|%]+")
_INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa", ".intranet")


class NotAWebLink(ValueError):
    """The text is not an address a browser opens as a web page."""


@dataclass(frozen=True)
class InputNote:
    code: str
    level: str  # danger / warning / info
    title: str
    detail: str
    floor: int = 0
    points: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def strip_invisible(text: str) -> str:
    return (text or "").translate(_INVISIBLE)


def refang(text: str) -> str:
    out = text or ""
    for pattern, repl in _DEFANG:
        out = pattern.sub(repl, out)
    return out


def _split(url: str) -> tuple[str, str, str]:
    """(scheme://, authority, rest) of an address that already has a scheme."""
    scheme, _, after = url.partition("://")
    cut = len(after)
    for ch in "/?#":
        i = after.find(ch)
        if i != -1:
            cut = min(cut, i)
    return scheme + "://", after[:cut], after[cut:]


def _authority_of(text: str) -> str:
    rest = text.split("://", 1)[1] if "://" in text else text
    return re.split(r"[/?#\\]", rest, maxsplit=1)[0]


def _host_of(authority: str) -> tuple[str, str, str]:
    """(user-info-with-@, host, :port) of an authority."""
    userinfo, at, hostport = authority.rpartition("@")
    prefix = userinfo + at
    if hostport.startswith("["):
        end = hostport.find("]")
        return prefix, hostport[: end + 1], hostport[end + 1 :]
    host, colon, port = hostport.partition(":")
    return prefix, host, (colon + port)


def _ipv4_number(part: str) -> int | None:
    try:
        if part.lower().startswith("0x"):
            return int(part[2:] or "0", 16)
        if len(part) > 1 and part.startswith("0"):
            return int(part, 8)
        return int(part, 10)
    except ValueError:
        return None


def whatwg_ipv4(host: str) -> str | None:
    """Dotted form of an IPv4 host written as 2130706433, 0x7f000001, 0177.0.0.1 or 127.1."""
    parts = host.rstrip(".").split(".")
    if not 1 <= len(parts) <= 4 or not all(
        re.fullmatch(r"0[xX][0-9a-fA-F]*|\d+", p) for p in parts
    ):
        return None
    numbers = [_ipv4_number(p) for p in parts]
    if any(n is None for n in numbers):
        return None
    *head, last = numbers
    if any(n > 255 for n in head) or last >= 256 ** (5 - len(numbers)):
        return None
    value = last
    for i, n in enumerate(head):
        value += n * 256 ** (3 - i)
    return str(ipaddress.IPv4Address(value))


def _official(host: str) -> bool:
    match = match_brand(host)
    return bool(match and not match.user_content)


def is_internal_host(host: str | None) -> bool:
    """Names that only exist inside a home or company network (IP literals are judged elsewhere)."""
    h = (host or "").lower().rstrip(".")
    if not h or h.startswith("[") or whatwg_ipv4(h):
        return False
    return h == "localhost" or h.endswith(_INTERNAL_SUFFIXES) or "." not in h


def _looks_like_site(local_part: str) -> bool:
    """ "vietcombank.com.vn@evil.top" is a disguised link, not an e-mail address."""
    if not re.search(r"\.(?:[a-z]{2}|com|net|org|info|biz|gov|edu)$", local_part, re.I):
        return False
    try:
        return bool(parse_url(f"https://{local_part}/").suffix)
    except UrlError:
        return False


def browser_view(text: str) -> tuple[str, list[InputNote]]:
    """The address a browser would open for ``text`` and the tricks found on the way.

    Raises ``NotAWebLink`` for inputs that are not web pages (phone, script, app or local links,
    a bare word without a domain suffix).
    """
    notes: list[InputNote] = []
    raw = (text or "").strip()
    if _BIDI.search(raw):
        raw = _BIDI.sub("", raw)
        notes.append(
            InputNote(
                "bidi_override",
                "danger",
                "Link chứa ký tự đảo chiều chữ để giả tên miền",
                "Ký tự điều khiển hướng chữ làm một phần địa chỉ hiển thị ngược, khiến tên miền "
                "giả trông như tên quen thuộc. Trang thật không bao giờ dùng cách này.",
                floor=86,
            )
        )

    s = strip_invisible(raw)
    s2 = s.translate(ODD_DOTS)
    hidden_in_host = _authority_of(raw) != _authority_of(s2)
    hidden_elsewhere = not hidden_in_host and s2 != raw
    s = s2
    broken = bool(re.search(r"[\t\r\n]", s))
    s = re.sub(r"[\t\r\n]+", "", s).strip()

    defanged = refang(s)
    if defanged != s:
        notes.append(
            InputNote(
                "defanged_link",
                "info",
                "Link được viết ở dạng vô hiệu hoá ([.] / hxxp)",
                "Người chia sẻ đã viết tránh để link không bấm được. Lynveris đã chuyển lại dạng "
                "thường để kiểm tra; đừng tự sửa lại rồi bấm vào.",
            )
        )
        s = defanged

    # "https:example.com", "https:/example.com", "https:\\example.com": a browser opens
    # https://example.com for all of them.
    s = re.sub(r"^(https?):[/\\]*", lambda m: m.group(1).lower() + "://", s, flags=re.I)

    email = _EMAIL.match(s)
    if email and "/" not in s.split("?", 1)[0] and not _looks_like_site(email.group(1)):
        domain = email.group(2).lower()
        notes.append(
            InputNote(
                "email_address",
                "info",
                f"Đây là địa chỉ email; Lynveris kiểm tra tên miền {domain}",
                "Kẻ gian hay dùng email có tên miền giả (ví dụ hotro@vietcombank-support.com). "
                "Kết quả dưới đây là của tên miền sau dấu @.",
            )
        )
        return f"https://{domain}/", notes

    scheme = _SCHEME.match(s)
    if scheme and not re.match(r"^(?:[^/:@]*\.[^/:@]*|localhost):\d", s, re.I):
        name = scheme.group(1).lower()
        if name in _PHONE_SCHEMES:
            raise NotAWebLink(
                "Đây là số điện thoại hoặc tin nhắn, không phải đường link. "
                'Hãy dùng mục "STK / SĐT" để kiểm tra số này.'
            )
        if name in _SCRIPT_SCHEMES:
            raise NotAWebLink(
                "Đây là đoạn mã chạy trực tiếp trong trình duyệt, không phải trang web. "
                "Trang thật không gửi link dạng này; đừng mở."
            )
        if name in _LOCAL_SCHEMES:
            raise NotAWebLink("Đây là địa chỉ trên máy của bạn, không phải trang web.")
        if name in _APP_SCHEMES or (name not in {"http", "https", "ftp"} and "//" in s[:12]):
            raise NotAWebLink(
                "Đây là liên kết mở ứng dụng, không phải trang web nên không kiểm tra được. "
                "Chỉ mở ứng dụng từ biểu tượng trên máy, không từ link trong tin nhắn."
            )
    if "://" not in s:
        s = "https://" + s.lstrip("/")

    head, authority, rest = _split(s)
    backslash_in_host = "\\" in authority
    hides_host = False
    if backslash_in_host:
        # Browsers treat "\" as "/" in http(s) addresses: everything after it is the path.
        before, _, after = authority.partition("\\")
        # "evil.top\@bank.vn" or "evil.top\bank.vn": the part after "\" looks like the site.
        hides_host = "@" in after or bool(re.match(r"[^/?#]*\.[a-z]{2,}", after, re.I))
        authority, rest = before, "/" + after.replace("\\", "/") + rest
    rest = rest.replace("\\", "/")

    prefix, host, port = _host_of(authority)
    encoded_host = "%" in host
    glued = False
    if encoded_host:
        decoded = unquote(host)
        # "%2E" / "%61" hide plain letters and dots; "%E1%BA%A1" is only an accented letter.
        encoded_ascii = decoded.isascii()
        if _FORBIDDEN_HOST.search(decoded):
            # "vietcombank.com.vn%2F.evil.top" / "evil.top%40vietcombank.com.vn": a browser
            # refuses a host that decodes to "/", "@", "?"... The pieces are glued into one
            # name so the trick can never read as the official site it shows.
            decoded = re.sub(r"[-.]*-[-.]*", "-", _FORBIDDEN_HOST.sub("-", decoded)).strip("-.")
            glued = True
        host = decoded
    numeric_ip = None
    if host and not host.startswith("["):
        dotted = whatwg_ipv4(host)
        if dotted and dotted != host.rstrip("."):
            numeric_ip = host
            host = dotted
    s = head + prefix + host + port + rest

    shown = host.lower().rstrip(".") or "(không rõ)"
    if host and "." not in host and not host.startswith("[") and shown != "localhost":
        raise NotAWebLink(
            f"'{host}' chưa phải tên miền đầy đủ. Hãy nhập cả phần đuôi, ví dụ shopee.vn hoặc "
            "vietcombank.com.vn."
        )
    official = _official(shown)
    trick_level = "info" if official else "danger"
    if backslash_in_host:
        notes.append(
            InputNote(
                "backslash_host",
                trick_level if hides_host else "info",
                f"Link dùng dấu \\ để che tên miền thật (trình duyệt sẽ mở {shown})",
                f"Dấu \\ trong địa chỉ được trình duyệt đổi thành /, nên phần phía sau chỉ là đường "
                f"dẫn. Trang thật được mở là {shown}.",
                floor=84,
            )
        )
    if encoded_host:
        notes.append(
            InputNote(
                "encoded_host",
                "danger"
                if glued
                else trick_level
                if encoded_ascii
                else ("info" if official else "warning"),
                f"Tên miền được viết dạng mã hoá % (thật ra là {shown})",
                "Viết tên miền bằng mã %xx là cách giấu địa chỉ thật; trang web thật không làm vậy.",
                floor=82,
                points=16,
            )
        )
    if numeric_ip:
        notes.append(
            InputNote(
                "encoded_ip",
                "danger",
                f"Địa chỉ IP được viết dạng số khó đọc ({numeric_ip} = {shown})",
                "Viết địa chỉ IP thành một dãy số hoặc mã thập lục phân là cách giấu máy chủ thật.",
                floor=80,
            )
        )
    if hidden_in_host or hidden_elsewhere:
        notes.append(
            InputNote(
                "invisible_characters",
                "warning" if hidden_in_host and not official else "info",
                "Link chứa ký tự vô hình hoặc dấu chấm lạ"
                + (" trong tên miền" if hidden_in_host else ""),
                "Ký tự vô hình (khoảng trắng 0 độ rộng, gạch nối mềm) hoặc dấu chấm toàn khổ hay "
                "được chèn để qua mặt bộ lọc tin nhắn. Trình duyệt bỏ chúng đi và mở "
                + shown
                + ".",
                points=24,
            )
        )
    if broken:
        notes.append(
            InputNote(
                "line_break_in_link",
                "info",
                "Link bị ngắt dòng hoặc có ký tự tab",
                "Lynveris đã nối lại như cách trình duyệt đọc. Hãy chắc chắn đây đúng là một link.",
            )
        )
    if is_internal_host(shown) and not numeric_ip:
        notes.append(
            InputNote(
                "internal_host",
                "warning",
                f"'{shown}' là địa chỉ trong mạng nội bộ, không phải trang web công khai",
                "Link gửi qua tin nhắn không bao giờ cần trỏ về máy của bạn hay mạng nội bộ "
                "(localhost, router). Đừng mở nếu không phải do chính bạn tạo ra.",
                points=30,
            )
        )
    return s, notes
