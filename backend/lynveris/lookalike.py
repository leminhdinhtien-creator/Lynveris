"""Look-alike, lure and redirect detection built on the brand registry (v2 rules).

Kept apart from ``urls.py`` on purpose: the locked research model (``url-v1``) hashes
``urls.py``/``features.py``/``brands.json``, so new rules live here and feed only the v2
engine and the v2 model. Every check works on the URL text alone (no network).

Findings carry a ``level`` (``danger`` / ``warning`` / ``info``) and scoring hints
(``floor`` for danger, ``points`` for warnings) that ``ai_analyzer`` applies.
"""

import re
import unicodedata
from dataclasses import asdict, dataclass
from functools import lru_cache
from urllib.parse import parse_qsl, unquote

import idna

from .brand_registry import (
    _DATA,
    BRANDS,
    LURE_TOKENS,
    free_hosting_suffix,
    is_public_sector_host,
    lure_token_in_host,
    lure_token_in_text,
    match_brand,
    restricted_registry_host,
)
from .urls import UrlError, edit_distance, parse_url, skeleton

# Public link shorteners: the address says nothing about the destination.
SHORTENER_HOSTS = frozenset(
    {
        "bit.ly",
        "bitly.com",
        "j.mp",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "shorturl.at",
        "is.gd",
        "v.gd",
        "buff.ly",
        "cutt.ly",
        "rebrand.ly",
        "rb.gy",
        "s.id",
        "lnkd.in",
        "ow.ly",
        "t.ly",
        "tiny.cc",
        "short.gy",
        "shorten.asia",
        "me-l.co",
        "bom.so",
        "bom.to",
        "urlz.fr",
        "x.gd",
        "qrco.de",
    }
)

# Pages that forward to an address carried in a parameter.
REDIRECTOR_PATHS = (
    ("google.com", "/url"),
    ("google.com.vn", "/url"),
    ("l.facebook.com", "/l.php"),
    ("lm.facebook.com", "/l.php"),
    ("l.messenger.com", "/l.php"),
    ("l.instagram.com", "/"),
    ("youtube.com", "/redirect"),
    ("linkedin.com", "/redir"),
    ("safelinks.protection.outlook.com", "/"),
    ("href.li", "/"),
    ("out.reddit.com", "/"),
)

# Second-level "registries" sold by private companies (vneid-gov.vn.com): the owner of
# vn.com says nothing about the owner of the sub-domain.
SHARED_REGISTRY_SUFFIXES = (
    "vn.com",
    "us.com",
    "uk.com",
    "eu.com",
    "cn.com",
    "br.com",
    "za.com",
    "de.com",
    "jpn.com",
    "ru.com",
    "sa.com",
    "co.com",
    "uk.net",
    "gb.net",
    "in.net",
    "com.de",
)

# Words glued to a brand in scam host names ("shopee-vn", "vcb-hotro", "garena-nhanqua").
# STRONG words ask for identity, money or a prize: next to any brand they mark a fake site.
STRONG_AFFIXES = frozenset(
    {
        "vn",
        "vietnam",
        "gov",
        "govvn",
        "official",
        "chinhthuc",
        "login",
        "dangnhap",
        "signin",
        "secure",
        "security",
        "verify",
        "verification",
        "xacthuc",
        "xacminh",
        "xacnhan",
        "hotro",
        "cskh",
        "support",
        "helpdesk",
        "update",
        "capnhat",
        "account",
        "taikhoan",
        "auth",
        "otp",
        "apk",
        "confirm",
        "unlock",
        "mokhoa",
        "khoa",
        "hoantien",
        "refund",
        "claim",
        "recovery",
        "khoiphuc",
        "dinhdanh",
        "id",
        "quatang",
        "nhanqua",
        "nhanthuong",
        "trian",
        "sukien",
        "event",
        "gift",
        "giftcode",
        "reward",
        "bonus",
        "vongquay",
        "trungthuong",
        "khuyenmai",
        "uudai",
        "mienphi",
        "free",
        # delivery-fee and parcel scams ("ghn-phigiaohang", "vnpost-donhang")
        "giaohang",
        "phigiaohang",
        "vanchuyen",
        "donhang",
        "buucuc",
        "phiship",
        # job / task scams ("shopee-tuyendung", "tiktok-shop-ctv")
        "tuyendung",
        "ctv",
        "congtacvien",
        "vieclam",
        "lamthem",
        "hoahong",
        "nhiemvu",
        "kiemtien",
        # fines and refunds from the state ("csgt-phatnguoi", "thue-hoanthue")
        "phatnguoi",
        "nopphat",
        "hoanthue",
        # account security and "your page broke copyright" scams ("facebook-baomat",
        # "meta-khieunai", "fb-vipham-banquyen"), money transfer ("momo-nhantien")
        "baomat",
        "khieunai",
        "khangnghi",
        "vipham",
        "banquyen",
        "canhbao",
        "nhantien",
        "rutien",
    }
)
# SOFT words are ordinary commerce words: a fake site only for banks, wallets and the state.
SOFT_AFFIXES = frozenset(
    {
        "online",
        "app",
        "web",
        "ebank",
        "ebanking",
        "ibank",
        "ibanking",
        "digital",
        "mobile",
        "card",
        "the",
        "vay",
        "vaytien",
        "giaingan",
        "pay",
        "payment",
        "thanhtoan",
        "wallet",
        "service",
        "dichvu",
        "center",
        "group",
        "help",
        "check",
        "sale",
        "giamgia",
        "shop",
        "store",
    }
)

# Host words typical of "free gift" scams (game currency, prizes, customer appreciation).
GIFT_TOKENS = (
    "nhanqua",
    "quatang",
    "nhanthuong",
    "trian",
    "vongquay",
    "giftcode",
    "kimcuong",
    "quanhuy",
    "trungthuong",
)

# Whole phrases of the scams that impersonate nobody: instant loans, "work from home" task
# jobs, guaranteed-profit investment and fake refunds. Each was checked against the Tranco top
# million and 2,513 crawled Vietnamese sites (none use them); shorter words such as "vaynhanh",
# "kiemtien" or "dautu" are real-site names and stay out.
SCAM_THEMES = (
    (
        "vay tiền nhanh",
        (
            "vaytiennhanh",
            "vaygap",
            "vayonline",
            "vaytienonline",
            "giaingannhanh",
            "giainganngay",
            "vaykhongthechap",
            "vaynong",
            "hotrovayvon",
        ),
    ),
    (
        "việc làm thêm / nhiệm vụ ăn hoa hồng",
        (
            "lamthemtainha",
            "lamthemonline",
            "kiemtientainha",
            "kiemtienonline",
            "kiemtiennhanh",
            "vieclamonline",
            "vieclamtainha",
            "lamviectainha",
            "lamvieconline",
            "tuyenctv",
            "congtacvienonline",
            "nhiemvuhoahong",
            "lamnhiemvu",
            "hoahongcao",
            "chotdonhoahong",
            "thunhapcao",
        ),
    ),
    (
        "đầu tư lãi cao",
        (
            "loinhuancao",
            "dautuloinhuan",
            "laicaomoingay",
            "nhandoitien",
            "x2tien",
            "x3tien",
            "dautusinhloi",
            "laisuatcao",
            "sanforex",
        ),
    ),
    (
        "hoàn tiền / nhận tiền",
        ("hoanthue", "nhanhoantien", "hoantienngay", "nhantienngay", "rutienngay"),
    ),
)

# Brand tokens that are ordinary words or belong to companies with many own domains:
# only a scam affix next to them counts (apple-id-verify, google-security-check).
# Labels of official domains that are ordinary words or short-link names, not brand names
# (forms.gle -> "forms", shope.ee -> "shope").
NOT_BRAND_WORDS = frozenset(
    {"forms", "chat", "login", "account", "online", "store", "shop", "shope"}
)

GENERIC_TOKENS = frozenset(
    {
        "apple",
        "amazon",
        "google",
        "gmail",
        "microsoft",
        "outlook",
        "office365",
        "facebook",
        "messenger",
        "github",
        "discord",
        "telegram",
        "whatsapp",
        "instagram",
        "linkedin",
        "netflix",
        "binance",
        "cloudflare",
        "youtube",
        "tiktok",
        "grab",
        "cake",
        "cakebank",
        "smartbanking",
        "ipay",
        "etax",
        "timo",
        "event",
    }
)

HIGH_RISK_TLDS = frozenset(
    {
        "top",
        "xyz",
        "click",
        "link",
        "online",
        "site",
        "shop",
        "store",
        "live",
        "icu",
        "cyou",
        "sbs",
        "buzz",
        "vip",
        "win",
        "bond",
        "cc",
        "tk",
        "ml",
        "ga",
        "cf",
        "gq",
        "rest",
        "mom",
        "lol",
        "fun",
        "asia",
        "info",
        "pro",
        "work",
        "monster",
        "cfd",
        "qpon",
    }
)


@dataclass(frozen=True)
class Finding:
    code: str
    level: str  # danger | warning | info
    title: str
    detail: str
    floor: int = 0  # danger: minimum score
    points: int = 0  # warning: points added
    host: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def fold(text: str) -> str:
    """Lowercase, drop Vietnamese diacritics and combining marks (ạ -> a, đ -> d)."""
    lowered = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFKD", lowered)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _shape(text: str) -> str:
    """Visual shape used for homograph comparison (diacritics folded, confusables mapped)."""
    return skeleton(fold(text).replace("-", ""))


# Bank acronyms from the BIN table (OCB, NCB, SCB, UOB ...): their names do not say "bank".
BANK_ACRONYMS = frozenset(
    name.lower() for name in _DATA["bank_bins"].values() if re.fullmatch(r"[A-Za-z]{3,4}", name)
)


def _is_sensitive(brand: dict, token: str) -> bool:
    """Banks, wallets, payment and state services: a look-alike of these is never harmless.

    Judged per word, so "zalopay" is sensitive while plain "zalo" (chat) is not.
    """
    return bool(
        token in LURE_TOKENS
        or token in BANK_ACRONYMS
        or "bank" in token
        or "pay" in token
        or "bank" in brand["name"].lower()
        or any(d.endswith(".gov.vn") or d == "gov.vn" for d in brand["domains"])
    )


@dataclass(frozen=True)
class BrandToken:
    token: str
    name: str
    domains: frozenset
    sensitive: bool

    @property
    def official(self) -> str:
        return ", ".join(sorted(self.domains)[:3])


@lru_cache(maxsize=1)
def brand_tokens() -> tuple[BrandToken, ...]:
    """Every distinctive brand word (registry tokens plus official domain labels), longest first."""
    seen: dict[str, BrandToken] = {}
    for brand in BRANDS:
        domains = frozenset(brand["domains"])
        named = {fold(w).replace("-", "") for w in brand.get("tokens") or []}
        words = set(brand.get("tokens") or [])
        for domain in brand["domains"]:
            try:
                label = parse_url(f"https://{domain}/").domain_label
            except UrlError:
                continue
            if label and "." not in label:
                words.add(label)
        for word in words:
            token = fold(word).replace("-", "")
            if token in NOT_BRAND_WORDS:
                continue
            sensitive = _is_sensitive(brand, token)
            # A 3-letter name only counts as a whole word next to a scam word (ghn-phigiaohang),
            # and only when the registry lists it as the brand's own short name.
            short_ok = len(token) == 3 and (sensitive or token in named)
            if (len(token) >= 4 or short_ok) and token not in seen:
                seen[token] = BrandToken(token, brand["name"], domains, sensitive)
    return tuple(sorted(seen.values(), key=lambda item: -len(item.token)))


def _unicode_label(label: str) -> str:
    try:
        return idna.decode(label) if label.startswith("xn--") else label
    except idna.IDNAError:
        return label


def _site_parts(hostname: str) -> tuple[str, str, str]:
    """(site label, sub-domain, suffix) with shared registries treated as suffixes."""
    p = parse_url(f"https://{hostname}/")
    label, sub, suffix = p.domain_label, p.subdomain, p.suffix
    registered = p.registered_domain or ""
    for shared in SHARED_REGISTRY_SUFFIXES:
        if registered == shared and sub:
            pieces = sub.split(".")
            label, sub, suffix = pieces[-1], ".".join(pieces[:-1]), shared
            break
    return _unicode_label(label), sub, suffix


def _parts(label: str) -> list[str]:
    return [x for x in re.split(r"[-_.0-9]+", fold(label)) if x]


def _owned_by(hostname: str, domains: frozenset) -> bool:
    return any(hostname == d or hostname.endswith("." + d) for d in domains)


def _typo_candidate(bt: BrandToken) -> bool:
    """Tokens long and distinctive enough that one changed letter is not another real name.

    Short bank names ("tpbank", "vpbank", "hdbank") sit one letter from other real banks
    (gpbank, vrbank, cbbank), so only stems of four or more letters before "bank" qualify.
    """
    if bt.token in GENERIC_TOKENS or len(bt.token) < 6:
        return False
    if bt.token.endswith("bank") and len(bt.token) - 4 < 4:
        return False
    return True


def _affixes(rest_parts: list[str], joined: str) -> tuple[list[str], list[str]]:
    strong = [x for x in rest_parts if x in STRONG_AFFIXES]
    strong += [g for g in GIFT_TOKENS if g in joined and g not in strong]
    strong += [
        a
        for a in STRONG_AFFIXES
        if len(a) >= 5 and a in joined and a not in strong and a not in GIFT_TOKENS
    ]
    soft = [x for x in rest_parts if x in SOFT_AFFIXES]
    return strong, soft


@lru_cache(maxsize=8192)
def _host_findings_cached(hostname: str) -> tuple[Finding, ...]:
    host = (hostname or "").strip().lower().rstrip(".")
    if not host:
        return ()
    platform = match_brand(host)
    if (
        (platform and not platform.user_content)
        or is_public_sector_host(host)
        or restricted_registry_host(host)
    ):
        return ()  # official organisation, or a state / school namespace nobody can buy into
    try:
        label, sub, suffix = _site_parts(host)
    except UrlError:
        return ()
    findings: list[Finding] = []
    folded = fold(label).replace("-", "").replace("_", "")
    shape = _shape(label)
    parts = _parts(label)
    tld = suffix.rsplit(".", 1)[-1]
    risky_tld = tld in HIGH_RISK_TLDS

    raw_plain = label.lower().replace("-", "").replace("_", "")
    foreign_cc = len(tld) == 2 and tld != "vn" and not risky_tld
    vn_suffix = tld == "vn"

    for bt in brand_tokens():
        if _owned_by(host, bt.domains):
            continue
        token, name, official = bt.token, bt.name, bt.official
        generic = token in GENERIC_TOKENS
        short = len(token) < 4  # only exact parts with a scam word count for 3-letter names
        if not short and (
            (folded == token and raw_plain != token)
            or (not generic and shape == _shape(token) and folded != token)
        ):
            findings.append(
                Finding(
                    "vn_brand_homograph",
                    "danger",
                    f"Tên miền giả chữ của {name}",
                    f"'{label}' nhìn giống '{token}' nhưng dùng ký tự khác (chữ có dấu, 'rn' thay 'm', "
                    f"số thay chữ...). Tên miền chính thức: {official}.",
                    floor=88,
                    host=host,
                )
            )
            break
        if not short and folded == token:
            official_vn = all(d.endswith(".vn") for d in bt.domains)
            if label == token and vn_suffix and official_vn and not risky_tld:
                # vietcombank.vn next to vietcombank.com.vn: almost always the same owner's
                # defensive registration, but not in the registry, so ask the user to compare.
                level, floor, points = "warning", 0, 12
            elif foreign_cc and not official_vn and label == token:
                # International brands run country sites (shopeepay.com.br, paypal.me): the
                # exact name on another country's suffix is a caution, not proof of a fake.
                level, floor, points = "warning", 0, 18
            elif bt.sensitive or risky_tld or label != token:
                level, floor, points = "danger", 76, 0
            else:
                level, floor, points = "warning", 0, 18
            findings.append(
                Finding(
                    "vn_brand_tld_swap",
                    level,
                    f"Tên giống {name} nhưng không phải tên miền chính thức",
                    f"{host} không nằm trong danh sách tên miền chính thức của {name} ({official}).",
                    floor=floor,
                    points=points,
                    host=host,
                )
            )
            break
        if (
            not short
            and _typo_candidate(bt)
            and abs(len(folded) - len(token)) <= 1
            and edit_distance(folded, token) == 1
        ):
            findings.append(
                Finding(
                    "vn_brand_typo",
                    # shacombank.com.hk is a real Hong Kong bank, not a Sacombank typo: a
                    # foreign country suffix makes a one-letter difference a caution only.
                    "danger" if (bt.sensitive and not foreign_cc) else "warning",
                    f"Tên miền sai chính tả của {name}",
                    f"'{label}' chỉ khác '{token}' một ký tự (thêm, bớt, đổi hoặc đảo chữ). "
                    f"Tên miền chính thức: {official}.",
                    floor=78,
                    points=30,
                    host=host,
                )
            )
            break
        whole_part = token in parts
        inside = not short and len(token) >= 5 and token in folded and not generic
        if not (whole_part or inside):
            continue
        joined = folded.replace(token, "", 1)
        rest = [x for x in parts if x != token] if whole_part else []
        if not whole_part:
            rest = [joined]
        rest = [x for x in rest if x]
        strong, soft = _affixes(rest, joined)
        if short and not (strong or soft or risky_tld):
            continue
        if (
            strong
            or ((soft or (joined and risky_tld)) and (bt.sensitive or risky_tld))
            or (bt.sensitive and whole_part and rest)
        ):
            words = "-".join(dict.fromkeys(strong + soft)) or "-".join(rest) or joined
            findings.append(
                Finding(
                    "vn_brand_combo",
                    "danger",
                    f"Tên miền ghép tên {name} với từ khác",
                    f"'{label}' ghép '{token}' với '{words}', nhưng không thuộc tên miền chính thức "
                    f"({official}). Ngân hàng, ví và cơ quan nhà nước không dùng tên miền kiểu này.",
                    floor=78 if (strong or soft) else 74,
                    host=host,
                )
            )
            break
        if joined and (not generic or soft):
            findings.append(
                Finding(
                    "vn_brand_combo",
                    "warning",
                    f"Tên miền chứa tên {name} nhưng không phải tên miền chính thức",
                    f"'{label}' chứa '{token}'. Có thể là trang của bên khác; hãy đối chiếu với {official}.",
                    points=20 if (soft or bt.sensitive) else 8,
                    host=host,
                )
            )
            break

    sub_labels = [x for x in sub.split(".") if x] if sub else []
    sub_parts = {piece for s in sub_labels for piece in _parts(s)}
    host_parts = set(parts) | sub_parts
    # "facebook.com.evil.top": the front copies a whole address, not just a word.
    embedded_like = any(x in {"com", "net", "org", "gov", "edu", "vn"} for x in sub_labels)
    strong_host = bool(host_parts & STRONG_AFFIXES) or any(g in fold(host) for g in GIFT_TOKENS)
    if not any(f.code.startswith("vn_brand") for f in findings):
        for bt in brand_tokens():
            if _owned_by(host, bt.domains) or bt.token not in sub_parts:
                continue
            if (bt.token in GENERIC_TOKENS or not bt.sensitive) and not (
                embedded_like or strong_host or risky_tld
            ):
                continue
            findings.append(
                Finding(
                    "vn_brand_subdomain",
                    "danger" if (embedded_like or risky_tld or strong_host) else "warning",
                    f"Tên {bt.name} đặt ở phần đầu của một tên miền khác",
                    f"Phần đầu '{sub}' chứa '{bt.token}', nhưng tên miền thật là '{label}.{suffix}'. "
                    "Kẻ gian dùng cách này để người xem chỉ nhìn thấy chữ đầu.",
                    floor=80,
                    points=30 if bt.sensitive else 16,
                    host=host,
                )
            )
            break

    if len(sub_labels) >= 2 and any(
        x in {"com", "net", "org", "gov", "edu", "vn"} for x in sub_labels[1:]
    ):
        findings.append(
            Finding(
                "embedded_domain_in_host",
                "warning",
                "Tên miền chứa một tên miền khác ở phần đầu",
                f"'{host}' có dạng '{sub}.{label}.{suffix}': phần trước giả làm địa chỉ quen thuộc, "
                f"còn tên miền thật là '{label}.{suffix}'.",
                points=18,
                host=host,
            )
        )

    gift = next((g for g in GIFT_TOKENS if g in folded), None)
    if gift and not any(f.level == "danger" for f in findings):
        findings.append(
            Finding(
                "gift_lure_host",
                "warning",
                f"Tên miền chứa lời mời nhận quà ('{gift}')",
                "Trang 'nhận quà / tri ân / vòng quay' trên tên miền lạ là kiểu lừa lấy tài khoản game, "
                "mạng xã hội hoặc ngân hàng rất phổ biến.",
                points=30,
                host=host,
            )
        )

    whole = fold(f"{sub}.{label}" if sub else label).replace("-", "").replace("_", "")
    whole = whole.replace(".", "")
    theme = next(
        ((topic, p) for topic, phrases in SCAM_THEMES for p in phrases if p in whole), None
    )
    if theme and not any(f.level == "danger" for f in findings):
        topic, phrase = theme
        findings.append(
            Finding(
                "scam_theme_host",
                "warning",
                f"Tên miền mang lời mời {topic} ('{phrase}')",
                "Trang có tên miền kiểu này thường là chiêu lừa không cần giả danh ai: cho vay "
                "nhanh rồi đòi phí, giao nhiệm vụ ăn hoa hồng, hứa lãi cao, hoặc hứa hoàn tiền. "
                "Doanh nghiệp thật hiếm khi đặt tên miền như vậy; đừng chuyển tiền hay nhập thông tin.",
                points=28,
                host=host,
            )
        )

    if suffix in SHARED_REGISTRY_SUFFIXES:
        findings.append(
            Finding(
                "shared_registry",
                "warning",
                f"Tên miền dùng chung đuôi .{suffix}",
                f"'.{suffix}' là đuôi do công ty tư nhân bán lại; tuổi và chủ của '{suffix}' không nói gì "
                f"về chủ của '{label}.{suffix}'.",
                points=16,
                host=host,
            )
        )
    return tuple(findings)


def host_findings(hostname: str | None) -> list[Finding]:
    return list(_host_findings_cached((hostname or "").strip().lower()))


def is_shortener(hostname: str | None) -> bool:
    host = (hostname or "").strip().lower().rstrip(".")
    return host in SHORTENER_HOSTS or host.removeprefix("www.") in SHORTENER_HOSTS


def is_shared_registry(hostname: str | None) -> bool:
    host = (hostname or "").strip().lower().rstrip(".")
    return any(host.endswith("." + s) for s in SHARED_REGISTRY_SUFFIXES)


def redirector_name(hostname: str | None, path: str | None) -> str | None:
    host = (hostname or "").strip().lower().rstrip(".")
    for domain, prefix in REDIRECTOR_PATHS:
        if (host == domain or host.endswith("." + domain)) and (path or "/").startswith(prefix):
            return domain
    return None


_URL_IN_TEXT = re.compile(r"(?:https?://|www\.)[^\s\"'<>]+", re.IGNORECASE)


def embedded_destinations(url: str) -> list[str]:
    """Other web addresses carried inside parameters or the fragment (decoded up to 2x)."""
    try:
        p = parse_url(url)
    except UrlError:
        return []
    found: list[str] = []
    blobs = [p.query, p.fragment]
    for blob in blobs:
        for _key, value in parse_qsl(blob or "", keep_blank_values=False, max_num_fields=4096)[
            :150
        ]:
            candidate = value
            for _ in range(2):
                if "%" in candidate:
                    candidate = unquote(candidate)
            for match in _URL_IN_TEXT.findall(candidate):
                address = match if "://" in match else f"https://{match}"
                try:
                    dest = parse_url(address)
                except UrlError:
                    continue
                if dest.hostname != p.hostname and address not in found:
                    found.append(address)
    return found[:5]


def destination_risk(address: str) -> list[Finding]:
    """Danger findings for an embedded destination address (text only)."""
    try:
        dest = parse_url(address)
    except UrlError:
        return []
    host = dest.hostname
    findings = [f for f in host_findings(host) if f.level == "danger"]
    token = lure_token_in_host(host)
    if token:
        findings.append(
            Finding(
                "lure_host",
                "danger",
                f"Tên miền chứa từ khóa mạo danh ('{token}')",
                f"{host} ghép '{token}' vào tên miền lạ.",
                floor=76,
                host=host,
            )
        )
    if free_hosting_suffix(host) and (token or lure_token_in_text(dest.path)):
        findings.append(
            Finding(
                "free_hosting_lure",
                "danger",
                "Trang miễn phí giả danh tổ chức",
                f"{host} là trang dựng miễn phí và nhắc tới tên tổ chức.",
                floor=76,
                host=host,
            )
        )
    return findings


def path_brand_finding(hostname: str | None, path: str | None) -> Finding | None:
    """A bank or state name inside a page anyone can publish (sites.google.com/view/vietcombank...).

    ``path`` may include the query string: form links carry their lure there too.
    """
    host = (hostname or "").strip().lower().rstrip(".")
    platform = match_brand(host)
    hosted = (platform is not None and platform.user_content) or free_hosting_suffix(host)
    if not hosted:
        return None
    text = unquote(path or "")
    folded = fold(text)
    for bt in brand_tokens():
        if bt.sensitive and not _owned_by(host, bt.domains) and bt.token in folded:
            return Finding(
                "brand_on_user_page",
                "warning",
                f"Trang tự tạo mang tên {bt.name}",
                f"Đường dẫn trên {host} nhắc tới '{bt.token}', nhưng đây là trang ai cũng tạo được, "
                f"không phải trang của {bt.name} ({bt.official}).",
                points=20,
                host=host,
            )
    token = lure_token_in_text(folded)
    if token:
        return Finding(
            "brand_on_user_page",
            "warning",
            f"Trang tự tạo nhắc tới '{token}'",
            f"Đường dẫn trên {host} nhắc tới '{token}' (ngân hàng, định danh hoặc OTP), nhưng đây là "
            "trang ai cũng tạo được, không phải trang của tổ chức chính thức.",
            points=20,
            host=host,
        )
    return None


def userinfo_finding(userinfo: str, hostname: str | None) -> Finding:
    """Text before "@" is a login name the browser ignores when choosing the site.

    "https://vietcombank.com.vn@evil.top/" opens evil.top. Real services never put an address
    or a brand there, so that form is a disguise; any other user part is only unusual.
    """
    text = fold(unquote(userinfo))
    address_like = bool(re.search(r"[a-z0-9-]+\.[a-z]{2,}", text))
    brand = next((bt for bt in brand_tokens() if len(bt.token) >= 4 and bt.token in text), None)
    owner = match_brand(hostname or "")
    # "https://x@vietcombank.com.vn" still opens the bank itself: odd, but nothing is hidden.
    real_is_official = bool(owner and not owner.user_content)
    if (address_like or brand) and not real_is_official:
        shown = (brand.name if brand else unquote(userinfo).split(":", 1)[0])[:60]
        return Finding(
            "userinfo_disguise",
            "danger",
            f"Địa chỉ giả đặt trước dấu @ (trang thật: {hostname})",
            f"Phần '{shown}' trước dấu @ chỉ là tên đăng nhập bị bỏ qua; trình duyệt sẽ mở "
            f"{hostname}. Đây là cách giấu tên miền thật để trông giống trang quen thuộc.",
            floor=86,
            host=hostname,
        )
    return Finding(
        "userinfo",
        "warning",
        "Link có tên đăng nhập trước dấu @",
        f"Trang thật là {hostname}. Link bình thường gửi qua tin nhắn không có phần này.",
        points=12,
        host=hostname,
    )


def url_findings(url: str, *, destination_known: bool = False) -> list[Finding]:
    """All text-only v2 findings for one address: host look-alikes, hidden destinations,
    redirectors and shorteners. ``destination_known`` means the sandbox already followed it."""
    try:
        p = parse_url(url)
    except UrlError:
        return []
    found = list(host_findings(p.hostname))
    if p.has_userinfo:
        found.append(userinfo_finding(p.userinfo, p.hostname))
    on_page = path_brand_finding(p.hostname, f"{p.path}?{p.query}" if p.query else p.path)
    if on_page:
        found.append(on_page)
    redirector = redirector_name(p.hostname, p.path)
    for dest in embedded_destinations(url):
        risks = destination_risk(dest)
        dest_host = parse_url(dest).hostname
        if risks:
            top = max(risks, key=lambda f: f.floor)
            found.append(
                Finding(
                    "embedded_destination_risk",
                    "danger",
                    "Link chuyển tiếp tới trang giả mạo",
                    f"Địa chỉ này dẫn sang {dest_host}. {top.title}: {top.detail}",
                    floor=max(top.floor, 76),
                    host=dest_host,
                )
            )
            break
        if redirector:
            official = match_brand(dest_host)
            found.append(
                Finding(
                    "redirector",
                    "info" if (official and not official.user_content) else "warning",
                    f"Link chỉ chuyển tiếp qua {redirector} tới {dest_host}",
                    f"Tên miền {redirector} không phải trang đích. Trang thật là {dest_host}; "
                    "hãy đánh giá theo trang đích này.",
                    points=10,
                    host=dest_host,
                )
            )
            break
    if is_shortener(p.hostname) and not destination_known:
        found.append(
            Finding(
                "unexpanded_shortener",
                "warning",
                f"Link rút gọn ({p.hostname}) che giấu trang đích",
                "Chưa mở link nên chưa biết trang thật là gì. Bật chế độ mở trang an toàn (Sandbox) "
                "hoặc hỏi lại người gửi trước khi bấm.",
                points=20,
                host=p.hostname,
            )
        )
    return found


def age_is_meaningful(hostname: str | None, path: str | None = "/") -> bool:
    """Whether the registered domain's age says anything about who runs this page."""
    host = (hostname or "").strip().lower().rstrip(".")
    platform = match_brand(host)
    return not (
        (platform is not None and platform.user_content)
        or free_hosting_suffix(host)
        or is_shortener(host)
        or is_shared_registry(host)
        or redirector_name(host, path)
    )


def url_parts(url: str | None) -> tuple[str, str]:
    """(hostname, path) of an address, or empty strings when it cannot be parsed."""
    try:
        p = parse_url(url or "")
    except UrlError:
        return "", ""
    return p.hostname, p.path or "/"
