"""Single source of truth for "does this host belong to a known organisation?".

Every layer (URL rules, sandbox DOM checks, verdict synthesis, voice and family alerts) asks
this module, so a domain is judged the same way whether or not the sandbox opened the page.
To support a new organisation, add it to ``data/vn_brands_v2.json``; no code change is needed.

Three answers are possible for a host:

* ``official``      the host is one of the organisation's own domains (e.g. vietcombank.com.vn);
* ``user_content``  the domain is the organisation's, but anyone can publish there
                    (docs.google.com forms, facebook.com pages, t.me channels). It proves the
                    platform, never the author, so it is not shown as a verified official site;
* ``None``          no known organisation owns the host.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_DATA = json.loads(
    (Path(__file__).with_name("data") / "vn_brands_v2.json").read_text(encoding="utf-8")
)

BRANDS: list[dict] = _DATA["brands"]
_USER_CONTENT = tuple(_DATA.get("user_content_hosts", {}).get("hosts", ()))
_FREE_HOSTING = tuple(_DATA.get("free_hosting_suffixes", {}).get("suffixes", ()))

# Vietnamese public-sector namespaces: only state bodies / accredited schools can register
# under these, so a brand keyword inside them is not an impersonation signal on its own.
# (A compromised public site is still caught by threat intelligence and DOM checks.)
PUBLIC_SECTOR_SUFFIXES = ("gov.vn", "edu.vn", "ac.vn")


def _clean(host: str | None) -> str:
    return (host or "").strip().lower().rstrip(".")


def _under(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _matches_entry(host: str, entry: str) -> bool:
    if entry.startswith("="):
        return host == entry[1:]
    return _under(host, entry)


@dataclass(frozen=True)
class BrandMatch:
    name: str
    official_domains: tuple[str, ...]
    matched_domain: str
    user_content: bool

    def as_verified(self) -> dict:
        """Shape used by the sandbox/verdict layers for a verified official site."""
        return {
            "name": self.name,
            "official_domains": list(self.official_domains),
            "matched_domain": self.matched_domain,
            "source": "domain_registry",
        }


@lru_cache(maxsize=4096)
def match_brand(hostname: str | None) -> BrandMatch | None:
    """Return the organisation owning ``hostname`` (longest matching domain wins)."""
    host = _clean(hostname)
    if not host:
        return None
    best: tuple[int, dict, str] | None = None
    for brand in BRANDS:
        for domain in brand["domains"]:
            if _under(host, domain) and (best is None or len(domain) > best[0]):
                best = (len(domain), brand, domain)
    if best is None:
        return None
    _, brand, domain = best
    return BrandMatch(
        name=brand["name"],
        official_domains=tuple(brand["domains"]),
        matched_domain=domain,
        user_content=is_user_content_host(host),
    )


def official_brand_for_host(hostname: str | None) -> dict | None:
    """A verified-official dict for the host, or None (user-content platforms return None)."""
    match = match_brand(hostname)
    if match is None or match.user_content:
        return None
    return match.as_verified()


def is_user_content_host(hostname: str | None) -> bool:
    host = _clean(hostname)
    return bool(host) and any(_matches_entry(host, entry) for entry in _USER_CONTENT)


def free_hosting_suffix(hostname: str | None) -> str | None:
    host = _clean(hostname)
    for suffix in _FREE_HOSTING:
        if _under(host, suffix):
            return suffix
    return None


def is_public_sector_host(hostname: str | None) -> bool:
    host = _clean(hostname)
    return any(_under(host, suffix) for suffix in PUBLIC_SECTOR_SUFFIXES)


def is_trusted_host(hostname: str | None) -> bool:
    """Official organisation domain (not a user-content platform) or VN public-sector host."""
    return official_brand_for_host(hostname) is not None or is_public_sector_host(hostname)


# Words scammers put into look-alike host names ("vietcombank-xacthuc.top", "vneid-capnhat.xyz").
LURE_TOKENS = (
    "vcb",
    "vietcombank",
    "bidv",
    "techcombank",
    "mbbank",
    "agribank",
    "vietinbank",
    "vpbank",
    "acb",
    "sacombank",
    "tpbank",
    "vib",
    "shb",
    "hdbank",
    "msb",
    "lpbank",
    "seabank",
    "eximbank",
    "momo",
    "zalopay",
    "vnpay",
    "viettelmoney",
    "vneid",
    "dichvucong",
    "baohiemxahoi",
    "vssid",
    "thuedientu",
    "evn",
    "otp",
    "xacminh",
    "xac-minh",
    "xac_minh",
    "xacthuc",
    "xac-thuc",
    "khoataikhoan",
    "khoa-tai-khoan",
    "capnhat",
    "cap-nhat",
    "dinhdanh",
    "dinh-danh",
    "hoantien",
    "hoan-tien",
)
_LURE_RE = re.compile(
    r"(?:^|[^a-z0-9])(" + "|".join(re.escape(t) for t in LURE_TOKENS) + r")(?:[^a-z0-9]|$)"
)


def lure_token_in_host(hostname: str | None) -> str | None:
    """First scam lure word found in a host name that does not belong to a trusted owner."""
    host = _clean(hostname)
    if not host or is_trusted_host(host):
        return None
    match = _LURE_RE.search(host)
    return match.group(1) if match else None


def lure_token_in_text(text: str | None) -> str | None:
    match = _LURE_RE.search((text or "").lower())
    return match.group(1) if match else None
