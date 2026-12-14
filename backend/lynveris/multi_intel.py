"""Multi-source threat intelligence aggregator.

Status values: ``malicious`` (listed), ``suspicious``, ``clean`` (the source answered and the
target is not listed - never proof of safety), ``unavailable`` (switched off, timed out or
refused - must never be shown or counted as clean) and ``info`` (reference data that is not a
phishing verdict). ``kind`` separates ``external`` intelligence from Lynveris' own
``internal`` layers, so counts such as "x/y external sources" only include real lookups.
"""

import asyncio
import time

import dns.asyncresolver
import httpx

_PHISHDESTROY_CACHE: tuple[float, set[str]] = (0.0, set())
_URLHAUS_CACHE: tuple[float, set[str], set[str]] = (0.0, set(), set())
_CLD_BLOCKLIST_CACHE: tuple[float, set[str]] = (0.0, set())
_DOMAIN_INTEL_CACHE: dict[str, tuple[float, list[dict]]] = {}


async def _load_phishdestroy_domains() -> set[str] | None:
    global _PHISHDESTROY_CACHE
    now = time.monotonic()
    if _PHISHDESTROY_CACHE[1] and (now - _PHISHDESTROY_CACHE[0]) < 3600:
        return _PHISHDESTROY_CACHE[1]
    try:
        async with httpx.AsyncClient(timeout=3.8, follow_redirects=True) as client:
            resp = await client.get(
                "https://raw.githubusercontent.com/PhishDestroy/destroylist/main/list.json"
            )
            if resp.status_code == 200:
                items = resp.json()
                if isinstance(items, list):
                    doms = {str(x).strip().lower() for x in items if x}
                    _PHISHDESTROY_CACHE = (now, doms)
                    return doms
    except Exception:
        pass
    return _PHISHDESTROY_CACHE[1] or None


async def _load_urlhaus_sets() -> tuple[set[str], set[str]] | None:
    global _URLHAUS_CACHE
    now = time.monotonic()
    if (_URLHAUS_CACHE[1] or _URLHAUS_CACHE[2]) and (now - _URLHAUS_CACHE[0]) < 1800:
        return _URLHAUS_CACHE[1], _URLHAUS_CACHE[2]

    host_feeds = [
        "https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-hosts-online.txt",
        "https://raw.githubusercontent.com/curbengh/urlhaus-filter/gh-pages/urlhaus-filter-hosts-online.txt",
    ]
    url_feeds = [
        "https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-online.txt",
        "https://raw.githubusercontent.com/curbengh/urlhaus-filter/gh-pages/urlhaus-filter-online.txt",
    ]
    urls: set[str] = set()
    hosts: set[str] = set()
    async with httpx.AsyncClient(timeout=4.2, follow_redirects=True) as client:
        for h_feed in host_feeds:
            try:
                resp = await client.get(h_feed)
                if resp.status_code == 200:
                    for line in resp.text.splitlines():
                        s = line.strip().lower()
                        if not s or s.startswith(("#", "!")):
                            continue
                        parts = s.split()
                        h = parts[-1] if parts else ""
                        if h and h not in {"127.0.0.1", "0.0.0.0", "localhost"}:
                            hosts.add(h)
                    if hosts:
                        break
            except Exception:
                continue

        for u_feed in url_feeds:
            try:
                resp = await client.get(u_feed)
                if resp.status_code == 200:
                    for line in resp.text.splitlines():
                        s = line.strip().lower()
                        if not s or s.startswith(("#", "!", "[")):
                            continue
                        cleaned = s.lstrip("|").split("$")[0].rstrip("^/")
                        if cleaned and "." in cleaned:
                            urls.add(cleaned)
                    if urls:
                        break
            except Exception:
                continue

    if hosts or urls:
        _URLHAUS_CACHE = (now, urls, hosts)
        return urls, hosts
    return (
        (_URLHAUS_CACHE[1], _URLHAUS_CACHE[2]) if (_URLHAUS_CACHE[1] or _URLHAUS_CACHE[2]) else None
    )


async def _load_vn_phishing_domains() -> set[str] | None:
    global _CLD_BLOCKLIST_CACHE
    now = time.monotonic()
    if _CLD_BLOCKLIST_CACHE[1] and (now - _CLD_BLOCKLIST_CACHE[0]) < 3600:
        return _CLD_BLOCKLIST_CACHE[1]
    feed_urls = [
        "https://raw.githubusercontent.com/curbengh/phishing-filter/gh-pages/phishing-filter-hosts.txt",
        "https://malware-filter.gitlab.io/malware-filter/phishing-filter-hosts.txt",
        "https://phishing.army/download/phishing_army_blocklist.txt",
    ]
    async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
        for f_url in feed_urls:
            try:
                resp = await client.get(f_url)
                if resp.status_code == 200:
                    doms: set[str] = set()
                    for line in resp.text.splitlines():
                        s = line.strip().lower()
                        if not s or s.startswith("#"):
                            continue
                        parts = s.split()
                        dom = parts[-1] if parts else ""
                        if dom and dom not in {"0.0.0.0", "127.0.0.1", "localhost"}:
                            doms.add(dom)
                    if doms:
                        _CLD_BLOCKLIST_CACHE = (now, doms)
                        return doms
            except Exception:
                continue
    return _CLD_BLOCKLIST_CACHE[1] or None


async def _check_phish_sinking_yachts(hostname: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=2.8, follow_redirects=True) as client:
            resp = await client.get(f"https://phish.sinking.yachts/v2/check/{hostname}")
            if resp.status_code == 200:
                is_phish = resp.json() is True
                return {
                    "name": "Phish.Sinking.Yachts",
                    "category": "Cơ sở dữ liệu Phishing thời gian thực",
                    "status": "malicious" if is_phish else "clean",
                    "detail": "Phát hiện trong danh sách đen"
                    if is_phish
                    else "Chưa ghi nhận trong danh sách đen",
                }
    except Exception:
        pass
    return {
        "name": "Phish.Sinking.Yachts",
        "category": "Cơ sở dữ liệu Phishing thời gian thực",
        "status": "unavailable",
        "detail": "Quá thời gian phản hồi",
    }


async def _check_hudson_rock(registered_domain: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
            resp = await client.get(
                f"https://cavalier.hudsonrock.com/api/json/v2/osint-tools/search-by-domain?domain={registered_domain}"
            )
            if resp.status_code == 200:
                data = resp.json()
                compromised = int(data.get("employees") or 0) + int(data.get("users") or 0)
                return {
                    "name": "Hudson Rock OSINT",
                    "category": "Tham khảo: tài khoản của tên miền từng bị mã độc đánh cắp",
                    "status": "info",
                    "detail": (
                        f"Tham khảo: {compromised} tài khoản liên quan tên miền từng bị lộ "
                        "(không phải kết luận lừa đảo)"
                        if compromised > 0
                        else "Tham khảo: chưa ghi nhận tài khoản bị lộ"
                    ),
                }
    except Exception:
        pass
    return {
        "name": "Hudson Rock OSINT",
        "category": "Kiểm tra rò rỉ Infostealer / Mã độc",
        "status": "unavailable",
        "detail": "Quá thời gian phản hồi",
    }


def _dnsbl_status(zone: str, codes: list[str]) -> tuple[str, str]:
    """Read a DNS blocklist answer by its documented return codes.

    * Spamhaus DBL: 127.0.1.4/5/6 phishing, malware, botnet -> malicious; 127.0.1.2 spam and
      127.0.1.10x "abused legitimate" (a real site that was hacked or misused) -> suspicious;
      127.255.255.x -> query refused.
    * SURBL multi (bitmask on 127.0.0.x): 8 phishing, 16 malware -> malicious; 64 abuse,
      128 cracked site -> suspicious; 127.0.0.1 -> query refused.
    * URIBL multi (bitmask on 127.0.0.x): 2 black (seen in spam) -> suspicious; 4 grey and
      8 red (bulk mail senders, new or "pending" domains) -> info only; 127.0.0.1 -> refused.

    Spam lists describe e-mail, not web pages, so only explicit phishing/malware codes may
    decide a verdict on their own.
    """
    refused = [c for c in codes if c.startswith("127.255.255.") or c == "127.0.0.1"]
    hits = [c for c in codes if c not in refused]
    if not hits:
        if refused:
            return (
                "unavailable",
                "Máy chủ danh sách từ chối truy vấn (DNS công cộng hoặc hết hạn mức)",
            )
        return "clean", "Chưa ghi nhận (không bị liệt kê)"
    if "spamhaus" in zone:
        if any(c in {"127.0.1.4", "127.0.1.5", "127.0.1.6"} for c in hits):
            return "malicious", f"Bị liệt kê là tên miền lừa đảo/mã độc ({', '.join(hits)})"
        if any(c.startswith("127.0.1.10") for c in hits):
            return "suspicious", f"Trang hợp pháp từng bị lợi dụng để phát tán ({', '.join(hits)})"
        return "suspicious", f"Bị liệt kê là tên miền gửi thư rác ({', '.join(hits)})"
    mask = 0
    for c in hits:
        try:
            mask |= int(c.rsplit(".", 1)[-1])
        except ValueError:
            continue
    if "surbl" in zone:
        if mask & (8 | 16):
            return "malicious", f"Bị liệt kê là tên miền lừa đảo/mã độc ({', '.join(hits)})"
        if mask & (64 | 128):
            return "suspicious", f"Trang bị lợi dụng hoặc bị xâm nhập ({', '.join(hits)})"
        return "info", f"Mã trả về không thuộc nhóm lừa đảo ({', '.join(hits)})"
    if "uribl" in zone:
        if mask & 2:
            return "suspicious", f"Danh sách đen thư rác URIBL ({', '.join(hits)})"
        return (
            "info",
            f"Danh sách xám/đỏ URIBL (gửi thư hàng loạt, không phải lừa đảo) ({', '.join(hits)})",
        )
    return "suspicious", f"Bị liệt kê ({', '.join(hits)})"


async def _check_domain_dnsbl(
    resolver: dns.asyncresolver.Resolver,
    domain: str,
    name: str,
    zone: str,
    category: str,
) -> dict:
    try:
        ans = await resolver.resolve(f"{domain}.{zone}", "A")
        status, detail = _dnsbl_status(zone, [str(r) for r in ans])
        return {"name": name, "category": category, "status": status, "detail": detail}
    except dns.resolver.NXDOMAIN:
        return {
            "name": name,
            "category": category,
            "status": "clean",
            "detail": "Chưa ghi nhận (không bị liệt kê)",
        }
    except Exception:
        return {
            "name": name,
            "category": category,
            "status": "unavailable",
            "detail": "Không kiểm tra được (lỗi hoặc quá thời gian DNS)",
        }


async def run_multi_source_intel(
    *,
    final_url: str,
    hostname: str,
    registered_domain: str | None,
    threat_result: dict,
    model_result: dict,
    community_result: dict,
    network_enabled: bool = True,
) -> dict:
    """Aggregate 12 genuine security engines into a unified ChongLuaDao/VirusTotal-style matrix."""
    dom = (registered_domain or hostname).lower()
    host = hostname.lower()
    norm_url = final_url.lower().rstrip("/")

    sources: list[dict] = []

    # 1 & 2: Extract Google Safe Browsing & OpenPhish from existing Lynveris ThreatResult
    child_checks = threat_result.get("checks") or []
    by_src = {c.get("source"): c for c in child_checks if isinstance(c, dict)}
    if not by_src and threat_result.get("source"):
        by_src[threat_result["source"]] = threat_result

    for label, key_match, cat in (
        ("Google Safe Browsing", "Google Safe Browsing", "Danh sách đen Web độc hại của Google"),
        ("OpenPhish Community", "OpenPhish Community", "Nguồn cấp dữ liệu Phishing toàn cầu"),
    ):
        chk = by_src.get(key_match)
        st_raw = chk.get("status") if chk else threat_result.get("status")
        if st_raw == "detected":
            sources.append(
                {
                    "name": label,
                    "category": cat,
                    "status": "malicious",
                    "detail": "Đã ghi nhận lừa đảo / mã độc!",
                }
            )
        elif st_raw == "not_found":
            sources.append(
                {
                    "name": label,
                    "category": cat,
                    "status": "clean",
                    "detail": "Chưa ghi nhận nguy cơ",
                }
            )
        else:
            sources.append(
                {
                    "name": label,
                    "category": cat,
                    "status": "unavailable",
                    "detail": "Đang tắt hoặc chưa cấu hình",
                }
            )

    # 3: Lynveris Community Shield
    if community_result.get("approved_reports_count", 0) > 0:
        sources.append(
            {
                "name": "Lynveris Cộng đồng",
                "category": "Cơ sở dữ liệu Phản ánh Lừa đảo Việt Nam",
                "status": "malicious",
                "detail": f"Bị tố cáo ({community_result['approved_reports_count']} hồ sơ xác minh)",
            }
        )
    elif community_result.get("pending_reports_count", 0) > 0:
        sources.append(
            {
                "name": "Lynveris Cộng đồng",
                "category": "Cơ sở dữ liệu Phản ánh Lừa đảo Việt Nam",
                "status": "suspicious",
                "detail": f"Có {community_result['pending_reports_count']} phản ánh đang chờ duyệt",
            }
        )
    else:
        sources.append(
            {
                "name": "Lynveris Cộng đồng",
                "category": "Cơ sở dữ liệu Phản ánh Lừa đảo Việt Nam",
                "status": "clean",
                "detail": "Chưa có phản ánh nào được duyệt",
            }
        )

    # 4: Lynveris HistGradientBoosting ML Model
    if model_result.get("status") == "ready":
        sc = round(float(model_result.get("score") or 0.0), 3)
        sources.append(
            {
                "name": "Lynveris ML (Boosting)",
                "category": "Mô hình học máy 20 đặc trưng cấu trúc URL",
                "status": "suspicious" if model_result.get("alert") else "clean",
                "detail": (
                    f"Cảnh báo cấu trúc URL bất thường (score={sc})"
                    if model_result.get("alert")
                    else f"Cấu trúc URL bình thường (score={sc})"
                ),
            }
        )
    else:
        sources.append(
            {
                "name": "Lynveris ML (Boosting)",
                "category": "Mô hình học máy 20 đặc trưng cấu trúc URL",
                "status": "unavailable",
                "detail": "Chưa nạp artifact mô hình",
            }
        )

    if network_enabled:
        now = time.monotonic()
        cached_ext = _DOMAIN_INTEL_CACHE.get(f"{host}|{norm_url}")
        if cached_ext and (now - cached_ext[0]) < 900:
            sources.extend(cached_ext[1])
        else:
            resolver = dns.asyncresolver.Resolver()
            resolver.lifetime = 2.2
            (
                pd_doms,
                uh_sets,
                vn_doms,
                psy_res,
                hr_res,
                spamhaus_res,
                surbl_res,
                uribl_res,
            ) = await asyncio.gather(
                _load_phishdestroy_domains(),
                _load_urlhaus_sets(),
                _load_vn_phishing_domains(),
                _check_phish_sinking_yachts(host),
                _check_hudson_rock(dom),
                _check_domain_dnsbl(
                    resolver,
                    dom,
                    "Spamhaus DBL",
                    "dbl.spamhaus.org",
                    "Danh tiếng tên miền chống Phishing",
                ),
                _check_domain_dnsbl(
                    resolver,
                    dom,
                    "SURBL Multi",
                    "multi.surbl.org",
                    "Liên minh chống URI lừa đảo/spam",
                ),
                _check_domain_dnsbl(
                    resolver,
                    dom,
                    "URIBL Blacklist",
                    "multi.uribl.com",
                    "Danh sách đen tên miền lừa đảo",
                ),
            )

            ext_list: list[dict] = []

            # 5: PhishDestroy
            if pd_doms is not None:
                pd_hit = host in pd_doms or dom in pd_doms
                ext_list.append(
                    {
                        "name": "PhishDestroy",
                        "category": "Danh sách chặn Web Phishing chủ động",
                        "status": "malicious" if pd_hit else "clean",
                        "detail": "Phát hiện trong PhishDestroy!" if pd_hit else "Chưa ghi nhận",
                    }
                )
            else:
                ext_list.append(
                    {
                        "name": "PhishDestroy",
                        "category": "Danh sách chặn Web Phishing",
                        "status": "unavailable",
                        "detail": "Không tải được feed",
                    }
                )

            # 6: URLhaus (abuse.ch)
            if uh_sets is not None:
                uh_urls, uh_hosts = uh_sets
                uh_hit = norm_url in uh_urls or host in uh_hosts
                ext_list.append(
                    {
                        "name": "URLhaus (abuse.ch)",
                        "category": "Cơ sở dữ liệu phát tán Mã độc Thụy Sĩ",
                        "status": "malicious" if uh_hit else "clean",
                        "detail": "Phát hiện phát tán mã độc!"
                        if uh_hit
                        else "Chưa ghi nhận phát tán mã độc",
                    }
                )
            else:
                ext_list.append(
                    {
                        "name": "URLhaus (abuse.ch)",
                        "category": "Cơ sở dữ liệu Mã độc",
                        "status": "unavailable",
                        "detail": "Không tải được feed",
                    }
                )

            # 7: Phishing.Army / VN Blocklist
            if vn_doms is not None:
                vn_hit = host in vn_doms or dom in vn_doms
                ext_list.append(
                    {
                        "name": "Phishing Army / Phishing Filter",
                        "category": "Tổng hợp danh sách đen chống lừa đảo mở",
                        "status": "malicious" if vn_hit else "clean",
                        "detail": "Nằm trong danh sách chặn!" if vn_hit else "Chưa ghi nhận",
                    }
                )
            else:
                ext_list.append(
                    {
                        "name": "Phishing Army / Phishing Filter",
                        "category": "Danh sách đen mở",
                        "status": "unavailable",
                        "detail": "Không tải được feed",
                    }
                )

            # 8..12
            ext_list.extend([psy_res, hr_res, spamhaus_res, surbl_res, uribl_res])
            if all(item.get("status") != "unavailable" for item in ext_list):
                _DOMAIN_INTEL_CACHE[f"{host}|{norm_url}"] = (now, ext_list)
            sources.extend(ext_list)

    for src in sources:
        src.setdefault("kind", _source_kind(src["name"]))

    external = [s for s in sources if s["kind"] == "external"]
    external_answered = [s for s in external if s["status"] in {"clean", "malicious", "suspicious"}]
    malicious_count = sum(1 for s in sources if s["status"] == "malicious")
    suspicious_count = sum(1 for s in sources if s["status"] == "suspicious")
    clean_count = sum(1 for s in sources if s["status"] == "clean")

    return {
        "total_sources": len(sources),
        "malicious_count": malicious_count,
        "suspicious_count": suspicious_count,
        "clean_count": clean_count,
        "unavailable_count": sum(1 for s in sources if s["status"] == "unavailable"),
        "external_total_count": len(external),
        "external_checked_count": len(external_answered),
        "external_clean_count": sum(1 for s in external if s["status"] == "clean"),
        "sources": sources,
    }


_INTERNAL_SOURCES = {"Lynveris Cộng đồng", "Lynveris ML (Boosting)"}
_INFO_SOURCES = {"Hudson Rock OSINT"}


def _source_kind(name: str) -> str:
    if name in _INTERNAL_SOURCES:
        return "internal"
    if name in _INFO_SOURCES:
        return "info"
    return "external"
