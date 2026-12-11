"""Deep IP Intelligence: Geolocation, ASN/BGP/RDAP, 15 Live DNSBL RBLs & Anonymity/Proxy/Tor checks."""

import asyncio
import ipaddress
import re
import socket
import time
from datetime import datetime

import dns.asyncresolver
import dns.reversename
import httpx

from .infra_inspector import SsrfBlockedError, is_public_ip

IP_RBL_ZONES: list[tuple[str, str]] = [
    ("Spamhaus ZEN", "zen.spamhaus.org"),
    ("SpamCop", "bl.spamcop.net"),
    ("Barracuda RBL", "b.barracudacentral.org"),
    ("SORBS DNSBL", "dnsbl.sorbs.net"),
    ("DroneBL", "dnsbl.dronebl.org"),
    ("PSBL Surriel", "psbl.surriel.com"),
    ("S5H All", "all.s5h.net"),
    ("Abuse.ch RBL", "rbl.interserver.net"),
    ("LashBack UBL", "ubl.unsubscore.com"),
    ("Backscatterer", "ips.backscatterer.org"),
    ("WPBL", "db.wpbl.info"),
    ("Blocklist.de", "bl.blocklist.de"),
    ("EFnet RBL", "rbl.efnetrbl.org"),
    ("Anonmails DNSBL", "spam.dnsbl.anonmails.de"),
    ("Tor Dan.me.uk", "tor.dan.me.uk"),
]

EDGE_KEYWORDS = [
    ("cloudflare", "Cloudflare"),
    ("fastly", "Fastly CDN"),
    ("akamai", "Akamai Edge"),
    ("cloudfront", "Amazon CloudFront"),
    ("amazonaws", "AWS Cloud"),
    ("google", "Google Cloud / Edge"),
    ("microsoft", "Microsoft Azure"),
    ("viettel", "Viettel IDC"),
    ("vnpt", "VNPT IDC"),
    ("fpt", "FPT Telecom"),
    ("cmc", "CMC Telecom"),
]

_IP_INTEL_CACHE: dict[str, tuple[float, dict]] = {}
_IP_SUMMARY_CACHE: dict[str, tuple[float, dict]] = {}


def _validate_public_ip(ip_text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    try:
        addr = ipaddress.ip_address(ip_text.strip())
    except ValueError as exc:
        raise ValueError("Địa chỉ IP không hợp lệ.") from exc
    if not is_public_ip(str(addr)):
        raise SsrfBlockedError("Không tra cứu địa chỉ IP nội bộ hoặc dành riêng.")
    return addr


async def _reverse_ptr(ip_str: str) -> str | None:
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = 2.2
    try:
        rev = dns.reversename.from_address(ip_str)
        ans = await resolver.resolve(rev, "PTR")
        return str(ans[0]).rstrip(".") if ans else None
    except Exception:
        return None


async def _check_single_ip_rbl(
    resolver: dns.asyncresolver.Resolver, reversed_ipv4: str, name: str, zone: str
) -> dict:
    qname = f"{reversed_ipv4}.{zone}"
    try:
        answers = await resolver.resolve(qname, "A")
        codes = [str(r) for r in answers]
        # Ignore Spamhaus/URIBL open-resolver informational return codes (127.255.255.x)
        real_hits = [c for c in codes if not c.startswith("127.255.255.")]
        if real_hits:
            return {"source": name, "zone": zone, "listed": True, "codes": real_hits}
        return {"source": name, "zone": zone, "listed": False, "codes": []}
    except Exception:
        return {"source": name, "zone": zone, "listed": False, "codes": []}


async def _check_tor_exit_dns(resolver: dns.asyncresolver.Resolver, reversed_ipv4: str) -> bool:
    try:
        ans = await resolver.resolve(f"{reversed_ipv4}.dnsel.torproject.org", "A")
        return any(str(r) == "127.0.0.2" for r in ans)
    except Exception:
        return False


async def _fetch_geo_and_asn(ip_str: str) -> dict:
    """Query ipwho.is (HTTPS) and ip-api.com (extended proxy/hosting/mobile flags) in parallel."""
    geo: dict = {}
    flags: dict = {}

    async with httpx.AsyncClient(timeout=4.0, follow_redirects=True) as client:
        tasks = [
            client.get(f"https://ipwho.is/{ip_str}"),
            client.get(
                f"http://ip-api.com/json/{ip_str}"
                "?fields=status,country,countryCode,regionName,city,lat,lon,timezone,"
                "isp,org,as,asname,reverse,mobile,proxy,hosting"
            ),
        ]
        res_who, res_api = await asyncio.gather(*tasks, return_exceptions=True)

    if isinstance(res_who, httpx.Response) and res_who.status_code == 200:
        data = res_who.json()
        if data.get("success") is not False:
            conn = data.get("connection") or {}
            tz = data.get("timezone") or {}
            geo = {
                "country": data.get("country"),
                "country_code": (data.get("country_code") or "").upper(),
                "region": data.get("region"),
                "city": data.get("city"),
                "latitude": data.get("latitude"),
                "longitude": data.get("longitude"),
                "timezone": tz.get("id") if isinstance(tz, dict) else str(tz or ""),
                "asn_number": conn.get("asn"),
                "org": conn.get("org"),
                "isp": conn.get("isp"),
                "domain": conn.get("domain"),
            }

    if isinstance(res_api, httpx.Response) and res_api.status_code == 200:
        d2 = res_api.json()
        if d2.get("status") == "success":
            as_raw = d2.get("as") or ""
            asn_match = re.match(r"^(AS\d+)\s*(.*)$", as_raw)
            if not geo.get("country"):
                geo["country"] = d2.get("country")
                geo["country_code"] = (d2.get("countryCode") or "").upper()
                geo["region"] = d2.get("regionName")
                geo["city"] = d2.get("city")
                geo["latitude"] = d2.get("lat")
                geo["longitude"] = d2.get("lon")
                geo["timezone"] = d2.get("timezone")
                geo["isp"] = d2.get("isp")
                geo["org"] = d2.get("org")
            flags = {
                "asn_code": asn_match.group(1) if asn_match else None,
                "asn_name": d2.get("asname") or (asn_match.group(2) if asn_match else None),
                "reverse": d2.get("reverse"),
                "mobile": bool(d2.get("mobile")),
                "proxy": bool(d2.get("proxy")),
                "hosting": bool(d2.get("hosting")),
            }

    return {"geo": geo, "flags": flags}


async def _fetch_ip_rdap(ip_str: str) -> dict:
    """Query official IANA Regional Internet Registry RDAP for CIDR route, RIR, and creation date."""
    out = {
        "cidr_route": None,
        "rir": None,
        "network_name": None,
        "created_at": None,
    }
    try:
        async with httpx.AsyncClient(timeout=4.2, follow_redirects=True) as client:
            resp = await client.get(
                f"https://rdap.org/ip/{ip_str}",
                headers={"Accept": "application/rdap+json, application/json"},
            )
            if resp.status_code != 200:
                return out
            payload = resp.json()
            out["network_name"] = payload.get("name")
            port43 = (payload.get("port43") or "").lower()
            for rir_name in ("apnic", "arin", "ripe", "lacnic", "afrinic"):
                if rir_name in port43:
                    out["rir"] = rir_name.upper()
                    break

            cidr_list = payload.get("cidr0_cidrs") or []
            if cidr_list and isinstance(cidr_list, list):
                c0 = cidr_list[0]
                prefix = c0.get("v4prefix") or c0.get("v6prefix")
                plen = c0.get("length")
                if prefix and plen is not None:
                    out["cidr_route"] = f"{prefix}/{plen}"
            elif payload.get("startAddress") and payload.get("endAddress"):
                out["cidr_route"] = f"{payload['startAddress']} - {payload['endAddress']}"

            for ev in payload.get("events") or []:
                if (ev.get("eventAction") or "").lower() in {"registration", "created"}:
                    dt_raw = ev.get("eventDate")
                    if dt_raw:
                        try:
                            dt = datetime.fromisoformat(dt_raw.replace("Z", "+00:00"))
                            out["created_at"] = dt.strftime("%d/%m/%Y")
                            break
                        except ValueError:
                            pass
    except Exception:
        pass
    return out


async def quick_ip_summary(hostname: str) -> dict:
    """Fast IP + Location + ASN summary embedded directly in URL analysis response."""
    try:
        loop = asyncio.get_running_loop()
        infos = await asyncio.wait_for(
            loop.getaddrinfo(hostname, None, type=socket.SOCK_STREAM), timeout=3.0
        )
        ips = []
        for info in infos:
            ip_s = info[4][0]
            if is_public_ip(ip_s) and ip_s not in ips:
                ips.append(ip_s)
        if not ips:
            return {"ip": None}
        # Prefer IPv4 for readability when available
        primary_ip = next((x for x in ips if ":" not in x), ips[0])
    except Exception:
        return {"ip": None}

    now = time.monotonic()
    cached = _IP_SUMMARY_CACHE.get(primary_ip)
    if cached and (now - cached[0]) < 1800:
        return cached[1]

    geo_bundle = await _fetch_geo_and_asn(primary_ip)
    geo = geo_bundle["geo"]
    flags = geo_bundle["flags"]
    asn_num = flags.get("asn_code") or (f"AS{geo['asn_number']}" if geo.get("asn_number") else None)
    isp_label = geo.get("org") or geo.get("isp") or ""
    provider = f"{asn_num} {isp_label}".strip() if asn_num else isp_label

    loc_parts = [p for p in (geo.get("city"), geo.get("region"), geo.get("country")) if p]
    summary = {
        "ip": primary_ip,
        "all_ips": ips[:5],
        "location": ", ".join(loc_parts) if loc_parts else "Không rõ",
        "country_code": geo.get("country_code") or "",
        "provider": provider or "Không rõ",
        "isp": geo.get("isp") or isp_label or "Không rõ",
        "asn": asn_num,
    }
    _IP_SUMMARY_CACHE[primary_ip] = (now, summary)
    return summary


async def inspect_ip_deep(ip_text: str) -> dict:
    """Full IP Intelligence report (Overview, 15 Blacklists, Geo, ASN/CIDR/RIR, Anonymity)."""
    addr = _validate_public_ip(ip_text)
    ip_str = str(addr)
    now = time.monotonic()
    cached = _IP_INTEL_CACHE.get(ip_str)
    if cached and (now - cached[0]) < 900:
        return cached[1]

    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = 2.4

    is_v4 = isinstance(addr, ipaddress.IPv4Address)
    reversed_v4 = ".".join(reversed(ip_str.split("."))) if is_v4 else ""

    rbl_coros = (
        [_check_single_ip_rbl(resolver, reversed_v4, name, zone) for name, zone in IP_RBL_ZONES]
        if is_v4
        else []
    )
    tor_coro = _check_tor_exit_dns(resolver, reversed_v4) if is_v4 else asyncio.sleep(0, False)

    geo_bundle, rdap_info, ptr_host, is_tor_dns, *rbl_results = await asyncio.gather(
        _fetch_geo_and_asn(ip_str),
        _fetch_ip_rdap(ip_str),
        _reverse_ptr(ip_str),
        tor_coro,
        *rbl_coros,
    )

    geo = geo_bundle["geo"]
    flags = geo_bundle["flags"]
    listed_rbls = [r for r in rbl_results if r.get("listed")]
    is_tor = bool(is_tor_dns or any(r["zone"] == "tor.dan.me.uk" for r in listed_rbls))
    is_proxy = bool(flags.get("proxy") or is_tor)
    is_hosting = bool(flags.get("hosting"))
    is_mobile = bool(flags.get("mobile"))

    blob_lower = " ".join(
        str(x or "")
        for x in (
            geo.get("isp"),
            geo.get("org"),
            flags.get("asn_name"),
            rdap_info.get("network_name"),
        )
    ).lower()

    edge_service = None
    for kw, label in EDGE_KEYWORDS:
        if kw in blob_lower:
            edge_service = label
            break

    is_vpn = bool(
        "vpn" in blob_lower
        or "mullvad" in blob_lower
        or "nord" in blob_lower
        or "proton" in blob_lower
    )
    is_relay = bool(
        "relay" in blob_lower
        or "cloudflare" in blob_lower
        or "fastly" in blob_lower
        or "akamai" in blob_lower
    )

    if any(k in blob_lower for k in ("university", "edu", "college", "school", "academic")):
        usage_type = "Giáo dục / Học thuật (Education)"
    elif edge_service and is_relay:
        usage_type = "CDN / Bảo vệ biên (Edge & Hosting)"
    elif is_hosting:
        usage_type = "Máy chủ / Trung tâm dữ liệu (Hosting)"
    elif is_mobile:
        usage_type = "Mạng di động (Mobile Carrier)"
    else:
        usage_type = "Nhà mạng ISP / Tổ chức"

    # Compute transparent IP risk score (0-100)
    risk_score = 0
    if listed_rbls:
        risk_score += min(75, len(listed_rbls) * 22)
    if is_tor:
        risk_score += 35
    elif is_vpn:
        risk_score += 18
    elif is_proxy and not is_relay:
        risk_score += 20
    risk_score = min(100, risk_score)

    asn_code = flags.get("asn_code") or (
        f"AS{geo['asn_number']}" if geo.get("asn_number") else "Không rõ"
    )
    coords = (
        f"{geo['latitude']}, {geo['longitude']}"
        if geo.get("latitude") is not None and geo.get("longitude") is not None
        else "Không rõ"
    )
    cc = (geo.get("country_code") or "").lower()
    country_display = f"{cc} {geo['country']}".strip() if geo.get("country") else "Không rõ"

    report = {
        "ip": ip_str,
        "version": "IPv4" if is_v4 else "IPv6",
        "risk_score": risk_score,
        "reverse_dns": ptr_host or flags.get("reverse") or None,
        "blacklists": {
            "listed_count": len(listed_rbls),
            "total_sources": len(rbl_results) if is_v4 else 0,
            "listed_sources": [r["source"] for r in listed_rbls],
            "checks": rbl_results,
        },
        "location": {
            "country": country_display,
            "country_code": geo.get("country_code") or "",
            "region": geo.get("region") or "Không rõ",
            "city": geo.get("city") or "Không rõ",
            "isp": geo.get("isp") or "Không rõ",
            "edge_service": edge_service or "Trực tiếp (Không qua CDN)",
            "coordinates": coords,
            "timezone": geo.get("timezone") or "Không rõ",
        },
        "asn": {
            "asn": asn_code,
            "name": flags.get("asn_name") or rdap_info.get("network_name") or "Không rõ",
            "organization": geo.get("org") or geo.get("isp") or "Không rõ",
            "route": rdap_info.get("cidr_route") or "Không công bố",
            "type": usage_type,
            "domain": geo.get("domain") or "Không rõ",
            "rir": rdap_info.get("rir") or "IANA",
            "created_at": rdap_info.get("created_at") or "Không công bố",
        },
        "anonymity": {
            "proxy": is_proxy and not is_relay,
            "vpn": is_vpn,
            "tor": is_tor,
            "web_proxy": is_proxy and not is_tor and not is_vpn and not is_relay,
            "hosting": is_hosting,
            "relay": is_relay,
            "mobile_carrier": is_mobile,
        },
    }
    _IP_INTEL_CACHE[ip_str] = (now, report)
    return report
