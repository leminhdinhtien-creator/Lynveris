"""URL features for the v2 model ("url-v2").

v2 reads a link three ways and lets a gradient-boosted model weigh them:

1. the 20 locked ``url-v1`` features (``features.py``, unchanged) plus ~20 extra counts that
   describe the address shape (suffix, phishing words, path depth, digits in the name, ...);
2. character n-grams of the whole address, so the model learns spellings and fragments that
   phishing kits reuse ("-secure-", "/wp-includes/", "0ffice") instead of only counts;
3. character n-grams of the host name and word tokens of the path/query.

Views 2 and 3 are scored by linear models; their scores feed the boosted model (stacking).
Nothing here depends on the brand registry, so registry edits never invalidate the model:
brand look-alikes are judged by ``lookalike.py`` rules in the verdict layer instead.
"""

import re
from urllib.parse import unquote

from .features import features as v1_features
from .urls import UrlError, parse_url

FEATURE_VERSION = "url-v2"

_WORDS = re.compile(
    r"login|log-in|signin|sign-in|verify|verif|secure|account|update|confirm|bank|wallet|"
    r"support|service|billing|payment|invoice|recover|unlock|suspend|auth|webscr|session|token|"
    r"password|passwd|otp|kyc|claim|reward|gift|bonus|promo|free|win|prize|"
    r"xacminh|xacthuc|dangnhap|taikhoan|capnhat|nhanqua|quatang|hoantien|khuyenmai"
)
_DOMAIN_IN_SUB = re.compile(r"(^|\.)(com|net|org|co|gov|edu|vn)(\.|$)")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://")


def _parts(url: str):
    try:
        p = parse_url(url)
    except UrlError:
        return None
    rest = unquote(p.path + ("?" + p.query if p.query else "")).lower()
    return p, rest


def extra_features(url: str) -> dict:
    parsed = _parts(url)
    if parsed is None:
        return {"parse_error": 1}
    p, rest = parsed
    host = p.hostname
    labels = host.split(".")
    reg = p.registered_domain or ""
    sub = p.subdomain or ""
    path = p.path or ""
    return {
        "parse_error": 0,
        "tld": p.suffix or "none",
        "words_host": len(_WORDS.findall(host)),
        "words_rest": len(_WORDS.findall(rest)),
        "path_depth": path.count("/"),
        "php": int(".php" in path),
        "html": int(path.endswith((".html", ".htm"))),
        "wp": int("wp-" in path or "/wp/" in path),
        "tilde": int("~" in path),
        "reg_len": len(reg),
        "reg_digits": sum(c.isdigit() for c in reg),
        "reg_hyphens": reg.count("-"),
        "sub_len": len(sub),
        "sub_labels": len([x for x in sub.split(".") if x]),
        "max_label": max((len(x) for x in labels), default=0),
        "domain_in_sub": int(bool(_DOMAIN_IN_SUB.search(sub))),
        "www": int(host.startswith("www.")),
        "vowel_ratio": sum(c in "aeiou" for c in reg) / max(1, len(reg)),
        "root_only": int(path in ("", "/") and not p.query),
        "query_len": len(p.query or ""),
        "fragment": int(bool(p.fragment)),
    }


def engineered(url: str) -> dict:
    """v1 features plus the v2 shape counts, as one dict for a DictVectorizer."""
    return v1_features(url) | extra_features(url)


def url_text(url: str) -> str:
    return _SCHEME.sub("", (url or "").lower())[:400]


def host_text(url: str) -> str:
    parsed = _parts(url)
    return parsed[0].hostname if parsed else ""


def rest_text(url: str) -> str:
    parsed = _parts(url)
    return parsed[1][:300] if parsed else (url or "").lower()[:300]


TEXT_VIEWS = {"url_char": url_text, "host_char": host_text, "rest_word": rest_text}
