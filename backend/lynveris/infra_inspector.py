"""Infrastructure reconnaissance: SSRF-safe DNS, TLS X.509 inspection, and RDAP domain age."""

import asyncio
import ipaddress
import socket
import ssl
import time
from datetime import datetime, timezone

import dns.asyncresolver
import httpx
from cryptography import x509
from cryptography.x509.oid import ExtensionOID, NameOID

HIGH_RISK_TLDS = frozenset(
    {
        "top",
        "xyz",
        "cc",
        "icu",
        "buzz",
        "click",
        "vip",
        "shop",
        "online",
        "site",
        "live",
        "fun",
        "cfd",
        "sbs",
        "cyou",
        "rest",
        "loan",
        "win",
        "monster",
    }
)

VERIFIED_VN_GOV_EDU_SUFFIXES = (
    ".gov.vn",
    ".edu.vn",
    ".ac.vn",
    ".chinhphu.vn",
)

_RDAP_CACHE: dict[str, tuple[float, dict]] = {}


class SsrfBlockedError(ValueError):
    """Raised when a hostname resolves to a non-public IP address."""


def is_public_ip(ip_text: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_text)
    except ValueError:
        return False
    return (
        addr.is_global
        and not addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_multicast
        and not addr.is_reserved
    )


async def resolve_public_ips(hostname: str) -> list[str]:
    """Resolve DNS records and block any private/loopback/internal IP (SSRF defense)."""
    try:
        ipaddress.ip_address(hostname)
        if not is_public_ip(hostname):
            raise SsrfBlockedError(f"Chặn truy cập địa chỉ IP nội bộ/đặc biệt: {hostname}")
        return [hostname]
    except ValueError as exc:
        if isinstance(exc, SsrfBlockedError):
            raise

    lower = hostname.lower().rstrip(".")
    if lower == "localhost" or lower.endswith((".local", ".internal", ".localhost", ".arpa")):
        raise SsrfBlockedError(f"Chặn truy cập tên máy nội bộ: {hostname}")

    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.getaddrinfo(lower, None, type=socket.SOCK_STREAM),
            timeout=4.0,
        )
    except (OSError, asyncio.TimeoutError) as exc:
        raise ValueError(f"Không phân giải được DNS cho tên miền {hostname}.") from exc

    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = sockaddr[0]
        if not is_public_ip(ip_str):
            raise SsrfBlockedError(
                f"Tên miền {hostname} trỏ về địa chỉ IP không công khai ({ip_str}), đã chặn để chống SSRF."
            )
        if ip_str not in ips:
            ips.append(ip_str)
    if not ips:
        raise ValueError(f"Tên miền {hostname} không có bản ghi IP hợp lệ.")
    return ips


def _extract_name_attr(name: x509.Name, oid) -> str | None:
    attrs = name.get_attributes_for_oid(oid)
    return str(attrs[0].value) if attrs else None


# OpenSSL: unable to get issuer certificate (2), ... locally (20), unable to verify leaf (21).
_CHAIN_GAP_CODES = {2, 20, 21}


def _sync_fetch_tls(hostname: str, port: int = 443, timeout: float = 4.0) -> dict:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as tls_sock:
                der_bytes = tls_sock.getpeercert(binary_form=True)
                protocol = tls_sock.version()
    except ssl.SSLCertVerificationError as exc:
        if getattr(exc, "verify_code", None) in _CHAIN_GAP_CODES:
            # The server left out an intermediate certificate. Browsers fetch it themselves
            # (AIA), so the page opens normally there: not a sign of a fake site.
            return {
                "status": "chain_incomplete",
                "valid": None,
                "detail": "Máy chủ không gửi đủ chuỗi chứng chỉ trung gian; trình duyệt vẫn tự bổ "
                "sung được nên không tính là dấu hiệu xấu.",
            }
        return {
            "status": "invalid_cert",
            "valid": False,
            "detail": f"Chứng chỉ SSL/TLS không hợp lệ hoặc tự ký: {exc.verify_message or str(exc)}",
        }
    except OSError as exc:
        return {
            "status": "unreachable",
            "valid": False,
            "detail": f"Không đọc được chứng chỉ TLS tại cổng {port}: {type(exc).__name__}",
        }

    if not der_bytes:
        return {"status": "missing", "valid": False, "detail": "Máy chủ không trả về chứng chỉ."}

    cert = x509.load_der_x509_certificate(der_bytes)
    issuer_org = _extract_name_attr(cert.issuer, NameOID.ORGANIZATION_NAME) or _extract_name_attr(
        cert.issuer, NameOID.COMMON_NAME
    )
    subject_cn = _extract_name_attr(cert.subject, NameOID.COMMON_NAME)
    subject_org = _extract_name_attr(cert.subject, NameOID.ORGANIZATION_NAME)

    san_domains: list[str] = []
    try:
        ext = cert.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME)
        san_domains = list(ext.value.get_values_for_type(x509.DNSName))[:15]
    except x509.ExtensionNotFound:
        pass

    now = datetime.now(timezone.utc)
    valid_from = cert.not_valid_before_utc
    valid_until = cert.not_valid_after_utc
    days_remaining = (valid_until - now).days
    cert_age_days = max(0, (now - valid_from).days)

    is_dv = not bool(subject_org)
    return {
        "status": "valid" if days_remaining >= 0 else "expired",
        "valid": days_remaining >= 0,
        "protocol": protocol,
        "issuer": issuer_org or "Không rõ",
        "subject_cn": subject_cn,
        "subject_org": subject_org,
        "validation_level": "DV (Chỉ xác thực tên miền)" if is_dv else "OV/EV (Xác thực tổ chức)",
        "valid_from": valid_from.isoformat(),
        "valid_until": valid_until.isoformat(),
        "days_remaining": days_remaining,
        "cert_age_days": cert_age_days,
        "san_count": len(san_domains),
        "detail": (
            f"Cấp bởi {issuer_org or 'CA'} ({'DV miễn phí/tự động' if is_dv else f'Tổ chức: {subject_org}'}), "
            f"còn hạn {days_remaining} ngày."
        ),
    }


async def inspect_tls_certificate(hostname: str, scheme: str, port: int | None) -> dict:
    if scheme != "https":
        return {
            "status": "no_https",
            "valid": False,
            "detail": "Đường dẫn dùng HTTP không mã hóa, không có chứng chỉ SSL/TLS.",
        }
    try:
        await resolve_public_ips(hostname)
    except SsrfBlockedError as exc:
        # Never connect to a private address. Some networks also answer 127.0.0.1 for blocked
        # domains, so this is reported, not treated as a scam sign.
        return {
            "status": "private_address",
            "valid": None,
            "detail": f"Không kiểm tra chứng chỉ: {exc}",
        }
    except ValueError as exc:
        return {
            "status": "dns_failed",
            "valid": False,
            "detail": str(exc),
        }
    target_port = port or 443
    return await asyncio.to_thread(_sync_fetch_tls, hostname, target_port, 4.0)


async def inspect_domain_registration(registered_domain: str | None, suffix: str) -> dict:
    """Query RDAP for domain creation age & registrar, handling VN gov/edu namespaces."""
    if not registered_domain:
        return {
            "status": "not_applicable",
            "domain": None,
            "age_days": None,
            "registrar": None,
            "detail": "Địa chỉ IP trực tiếp, không có hồ sơ đăng ký tên miền.",
        }

    dom = registered_domain.lower()
    now_mono = time.monotonic()
    cached = _RDAP_CACHE.get(dom)
    if cached and (now_mono - cached[0]) < 3600:
        return cached[1]

    is_vn_verified_ns = dom.endswith(VERIFIED_VN_GOV_EDU_SUFFIXES)
    is_high_risk_tld = suffix.lower() in HIGH_RISK_TLDS

    created_dt: datetime | None = None
    expires_dt: datetime | None = None
    updated_dt: datetime | None = None
    registrar: str | None = None
    nameservers: list[str] = []

    try:
        async with httpx.AsyncClient(timeout=4.5, follow_redirects=True) as client:
            resp = await client.get(
                f"https://rdap.org/domain/{dom}",
                headers={"Accept": "application/rdap+json, application/json"},
            )
            if resp.status_code == 200:
                payload = resp.json()
                for ev in payload.get("events", []) or []:
                    action = (ev.get("eventAction") or "").lower()
                    date_str = ev.get("eventDate")
                    if not date_str:
                        continue
                    try:
                        parsed_dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    if action in {"registration", "created"} and created_dt is None:
                        created_dt = parsed_dt
                    elif action == "expiration" and expires_dt is None:
                        expires_dt = parsed_dt
                    elif (
                        action in {"last changed", "last update of rdap database"}
                        and updated_dt is None
                    ):
                        updated_dt = parsed_dt

                for ns in payload.get("nameservers", []) or []:
                    ns_name = (ns.get("ldhName") or "").strip().upper()
                    if ns_name and ns_name not in nameservers:
                        nameservers.append(ns_name)

                for entity in payload.get("entities", []) or []:
                    if "registrar" in (entity.get("roles") or []):
                        vcard = entity.get("vcardArray")
                        if isinstance(vcard, list) and len(vcard) > 1:
                            for row in vcard[1]:
                                if isinstance(row, list) and len(row) >= 4 and row[0] == "fn":
                                    registrar = str(row[3])
                                    break
    except (httpx.HTTPError, ValueError):
        pass

    if not nameservers:
        try:
            ns_resolver = dns.asyncresolver.Resolver()
            ns_resolver.lifetime = 2.5
            ns_ans = await ns_resolver.resolve(dom, "NS")
            for r in ns_ans:
                ns_str = str(r.target).rstrip(".").upper()
                if ns_str and ns_str not in nameservers:
                    nameservers.append(ns_str)
        except Exception:
            pass
    if not registrar and is_vn_verified_ns:
        registrar = "VNNIC (Trung tâm Internet Việt Nam)"

    age_days: int | None = None
    if created_dt is not None:
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)
        age_days = max(0, (datetime.now(timezone.utc) - created_dt).days)

    if age_days is not None:
        if age_days < 30:
            detail = f"CẢNH BÁO: Tên miền {dom} mới đăng ký được {age_days} ngày!"
        elif age_days < 180:
            detail = f"Tên miền {dom} khá mới ({age_days} ngày tuổi)."
        else:
            years = round(age_days / 365.25, 1)
            detail = f"Tên miền {dom} đã hoạt động {age_days} ngày (~{years} năm)."
        status = "ok"
    elif is_vn_verified_ns:
        status = "vn_verified_namespace"
        detail = (
            f"Tên miền {dom} thuộc không gian định danh tổ chức giáo dục/nhà nước Việt Nam "
            f"({suffix}) do VNNIC quản lý xét duyệt hồ sơ pháp nhân."
        )
    else:
        status = "rdap_unavailable"
        detail = f"Chưa tra cứu được ngày đăng ký qua RDAP công khai cho đuôi .{suffix}." + (
            " Lưu ý: đuôi tên miền giá rẻ hay bị lạm dụng phishing." if is_high_risk_tld else ""
        )

    result = {
        "status": status,
        "domain": dom,
        "suffix": suffix,
        "is_vn_gov_or_edu": is_vn_verified_ns,
        "is_high_risk_tld": is_high_risk_tld,
        "created_at": created_dt.isoformat() if created_dt else None,
        "expires_at": expires_dt.isoformat() if expires_dt else None,
        "updated_at": updated_dt.isoformat() if updated_dt else None,
        "created_display": created_dt.strftime("%d/%m/%Y") if created_dt else None,
        "expires_display": expires_dt.strftime("%d/%m/%Y") if expires_dt else None,
        "updated_display": updated_dt.strftime("%d/%m/%Y") if updated_dt else None,
        "age_days": age_days,
        "registrar": registrar,
        "nameservers": nameservers[:6],
        "detail": detail,
    }
    _RDAP_CACHE[dom] = (now_mono, result)
    return result
