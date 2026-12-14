"""Multimodal AI & Heuristic Risk Engine combining Local ML, DOM, Infra, Community DB, and Gemini."""

import asyncio
import base64
import ipaddress
import json
import re

from .brand_registry import (
    free_hosting_suffix,
    is_trusted_host,
    lure_token_in_host,
    lure_token_in_text,
    match_brand,
)
from .community_db import lookup_entity
from .lookalike import (
    age_is_meaningful,
    embedded_destinations,
    redirector_name,
    url_findings,
    url_parts,
)
from .qr_scanner import BANK_BINS, decode_qr_codes_from_bytes, sanitize_and_compress_image
from .scoring import verdict_for_score

DOMAIN_SPAM_LISTS = frozenset({"Spamhaus DBL", "SURBL Multi", "URIBL Blacklist"})


def _extract_gemini_bytes(data_uri: str | None) -> tuple[bytes, str] | None:
    if not data_uri or not data_uri.startswith("data:"):
        return None
    header, _, b64 = data_uri.partition(",")
    if not b64:
        return None
    mime = header.split(";")[0].replace("data:", "") or "image/jpeg"
    try:
        return base64.b64decode(b64), mime
    except Exception:
        return None


def _generate_gemini_json(client, preferred_model: str, contents: list, types_mod) -> dict | None:
    """Prioritize lightweight Flash-Lite models (1.7s, minimal token usage, high free quota; no Gemini 4)."""
    candidates: list[str] = []
    for m in (
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        preferred_model,
        "gemini-3.5-flash",
        "gemini-2.5-flash",
    ):
        if m and m not in candidates and not m.startswith("gemini-4"):
            candidates.append(m)
    cfg = types_mod.GenerateContentConfig(
        temperature=0.15,
        response_mime_type="application/json",
    )
    for model_id in candidates:
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents=contents,
                config=cfg,
            )
            if resp and resp.text:
                return json.loads(resp.text)
        except Exception:
            continue
    return None


def _sync_gemini_url_review(
    api_key: str,
    model_name: str,
    summary_context: dict,
    screenshot_data_uri: str | None,
) -> dict | None:
    if not api_key:
        return None
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = (
        "Bạn là chuyên gia phân tích chống lừa đảo mạng tại Việt Nam của hệ thống Lynveris. "
        "Dựa trên dữ liệu kỹ thuật đã thu thập từ Sandbox và ảnh chụp trang đích (nếu có), "
        "hãy đánh giá ngắn gọn bằng tiếng Việt dễ hiểu cho người dùng phổ thông.\n"
        "Trả về ĐÚNG JSON với các trường:\n"
        '{"ai_risk_adjustment": số nguyên từ -15 đến +25, '
        '"headline": "1 câu kết luận ngắn dưới 22 từ", '
        '"explanation": "đoạn giải thích 2-4 câu nêu rõ trang này thực chất là gì, có giả mạo thương hiệu/trường học/ngân hàng không, có đòi thông tin nhạy cảm không", '
        '"detected_tactics": ["danh sách tối đa 3 thủ đoạn nếu có, hoặc mảng rỗng"]}\n\n'
        f"Dữ liệu kỹ thuật:\n{json.dumps(summary_context, ensure_ascii=False)}"
    )
    contents: list = [prompt]
    img_part = _extract_gemini_bytes(screenshot_data_uri)
    if img_part:
        contents.append(types.Part.from_bytes(data=img_part[0], mime_type=img_part[1]))

    return _generate_gemini_json(client, model_name, contents, types)


def _sync_gemini_image_review(
    api_key: str,
    model_name: str,
    image_data_uri: str,
    user_note: str,
    qr_findings: list[dict],
) -> dict | None:
    if not api_key:
        return None
    from google import genai
    from google.genai import types

    img_part = _extract_gemini_bytes(image_data_uri)
    if not img_part:
        return None

    client = genai.Client(api_key=api_key)
    prompt = (
        "Bạn là chuyên gia nhận diện lừa đảo qua hình ảnh (tin nhắn Zalo/SMS/Messenger, "
        "hóa đơn chuyển khoản giả, mã QR, trang web lừa đảo) tại Việt Nam.\n"
        "Hãy đọc toàn bộ chữ trong ảnh và phân tích dấu hiệu thao túng tâm lý, giả mạo thương hiệu, "
        "tuyển CTV hoàn tiền, giả danh công an/VNeID/trường học/ngân hàng.\n"
        "Trả về ĐÚNG JSON:\n"
        '{"risk_score": số nguyên 0-100, '
        '"verdict": "high" | "caution" | "no_signs", '
        '"headline": "1 câu tóm tắt kết luận", '
        '"explanation": "giải thích chi tiết 2-4 câu bằng tiếng Việt rõ ràng", '
        '"tactics": ["các dấu hiệu/chiêu trò phát hiện được"], '
        '"extracted_urls": ["các URL đọc được trong ảnh nếu có"], '
        '"extracted_bank_accounts": ["các số tài khoản đọc được trong ảnh nếu có"], '
        '"extracted_phones": ["các số điện thoại đọc được trong ảnh nếu có"]}\n'
        f"Ghi chú người dùng: {user_note or '(không có)'}\n"
        f"Dữ liệu mã QR đã giải mã sẵn: {json.dumps(qr_findings, ensure_ascii=False)}"
    )
    return _generate_gemini_json(
        client,
        model_name,
        [
            prompt,
            types.Part.from_bytes(data=img_part[0], mime_type=img_part[1]),
        ],
        types,
    )


async def synthesize_deep_url_verdict(
    *,
    initial_url_info: dict,
    final_url_info: dict | None,
    url_signals: list[dict],
    sandbox: dict,
    tls_info: dict,
    domain_info: dict,
    threat_initial: dict,
    threat_final: dict | None,
    model_initial: dict,
    model_final: dict | None,
    community_initial: dict,
    community_final: dict | None,
    multi_intel: dict | None = None,
    input_notes: list[dict] | None = None,
    gemini_api_key: str = "",
    gemini_model: str = "gemini-3.5-flash-lite",
) -> dict:
    """Combine all 5 inspection layers into a unified Risk Score (0-100), Verdict, and Explanation."""
    score = 10
    reasons: list[dict] = []

    def add_reason(level: str, title: str, detail: str, layer: str):
        reasons.append({"level": level, "title": title, "detail": detail, "layer": layer})

    # How the link was written (url_normalize.browser_view): "\\" or %2E hiding the real site,
    # an IP written as one number, invisible characters, a defanged or e-mail form.
    for note in input_notes or []:
        if note.get("level") == "danger":
            score = max(score + 20, int(note.get("floor") or 0))
        elif note.get("level") == "warning":
            score += int(note.get("points") or 0)
        add_reason(note.get("level") or "info", note["title"], note.get("detail") or "", "input")

    dom = sandbox.get("dom") or {}
    sandbox_opened = sandbox.get("status") == "captured" and bool(dom)
    final_info = final_url_info or initial_url_info
    final_host = (final_info.get("hostname") or "").strip().lower()
    signal_codes = {s.get("code") for s in url_signals}

    # Identity comes from the domain registry, so it no longer depends on the sandbox having
    # opened the page. A link that only forwards somewhere else (google.com/url?q=..., a
    # parameter holding another address) is not verified until the sandbox saw the real target.
    platform = match_brand(final_host)
    initial_host_name, initial_path = url_parts(initial_url_info.get("original"))
    final_host_name, final_path = url_parts(final_info.get("original"))
    # A forwarding page (google.com/url?q=..., l.facebook.com/l.php?u=...) is never the
    # destination: even after the sandbox opened it, Google shows its own "redirect notice".
    forwarding_page = redirector_name(final_host_name, final_path)
    lookalike_findings = [
        *url_findings(initial_url_info.get("original") or "", destination_known=sandbox_opened),
        *url_findings(final_info.get("original") or "", destination_known=True),
    ]
    lookalike_danger = any(f.level == "danger" for f in lookalike_findings)
    # A user page that bounced to the platform's sign-in (sites.google.com/... ->
    # accounts.google.com/...?continue=<that page>) still carries the page the user was sent.
    redirected = bool(initial_host_name) and initial_host_name != final_host_name
    wraps_unofficial = redirected and any(
        not ((owner := match_brand(url_parts(dest)[0])) and not owner.user_content)
        for dest in embedded_destinations(final_info.get("original") or "")
    )
    verified_brand = dom.get("verified_official_brand")
    # Look-alike domains that redirect to the real bank are a known trick to fool scanners,
    # so a danger finding on the address also withdraws the "official" label.
    if (
        (platform and platform.user_content)
        or forwarding_page
        or lookalike_danger
        or wraps_unofficial
    ):
        verified_brand = None
    elif (
        not verified_brand
        and platform
        and (sandbox_opened or "embedded_destination" not in signal_codes)
    ):
        verified_brand = platform.as_verified()
    hosted_platform = platform if (platform and platform.user_content) else None
    impersonated = dom.get("impersonated_brands") or []
    canary = sandbox.get("canary_probe") or {}
    cloaking = sandbox.get("cloaking") or {}

    if canary.get("suspicious"):
        score = max(score, 96)
        add_reason(
            "danger",
            "Bắt sống hành vi Phishing bằng Tài khoản Chim mồi (Canary Probe)",
            canary.get("detail", "Trang web chấp nhận mật khẩu giả hoặc tuồn dữ liệu ra ngoài."),
            "canary_probe",
        )

    if cloaking.get("detected"):
        score = max(score, 92)
        add_reason(
            "danger",
            "Phát hiện kỹ thuật Ẩn mình Di động (Anti-Cloaking)",
            cloaking.get("detail", "Trang web đánh tráo giao diện giữa máy tính và điện thoại."),
            "anti_cloaking",
        )

    # 1. Threat Intelligence (12 Multi-Source Engines) & Community Scam Database
    intel_sources = (multi_intel or {}).get("sources") or []
    mal_sources = [
        s["name"]
        for s in intel_sources
        if s.get("status") == "malicious" and s.get("name") != "Lynveris Cộng đồng"
    ]
    # Domain spam lists (Spamhaus/SURBL/URIBL) judge a whole registered domain from e-mail
    # traffic. One such listing must not overturn an organisation's own verified domain;
    # URL-level phishing feeds still do.
    if verified_brand and mal_sources and set(mal_sources) <= DOMAIN_SPAM_LISTS:
        add_reason(
            "warning",
            f"Danh sách thư rác liệt kê tên miền này ({', '.join(mal_sources)})",
            "Tên miền thuộc tổ chức chính thức nên Lynveris không kết luận lừa đảo chỉ từ danh sách "
            "thư rác; hãy cẩn thận nếu trang đòi mật khẩu hoặc OTP lạ.",
            "threat_intel",
        )
        mal_sources = []
    suspicious_sources = [
        s["name"]
        for s in intel_sources
        if s.get("status") == "suspicious" and s.get("kind", "external") == "external"
    ]
    if suspicious_sources and not mal_sources and not verified_brand:
        score += min(32, 16 * len(suspicious_sources))
        add_reason(
            "warning",
            f"Bị nghi ngờ trên {len(suspicious_sources)} nguồn: {', '.join(suspicious_sources[:3])}",
            "Nguồn này ghi nhận tên miền từng gửi thư rác hoặc bị lợi dụng, chưa phải bằng chứng lừa đảo.",
            "threat_intel",
        )
    if mal_sources:
        score = max(score, 95)
        add_reason(
            "danger",
            f"Phát hiện độc hại trên {len(mal_sources)} nguồn an ninh: {', '.join(mal_sources[:4])}",
            "Đường dẫn hoặc tên miền đích đã bị liệt kê trong các cơ sở dữ liệu chống lừa đảo/mã độc quốc tế.",
            "threat_intel",
        )
    elif threat_initial.get("status") == "detected" or (
        threat_final and threat_final.get("status") == "detected"
    ):
        hit = (
            threat_final
            if (threat_final and threat_final.get("status") == "detected")
            else threat_initial
        )
        score = max(score, 95)
        add_reason(
            "danger",
            f"Bị ghi nhận độc hại bởi {hit.get('source', 'Nguồn an ninh mạng')}",
            "Đường dẫn hoặc trang đích cuối cùng đã nằm trong danh sách cảnh báo phishing/malware quốc tế.",
            "threat_intel",
        )

    comm_hit = (
        community_final
        if (community_final and community_final.get("approved_reports_count", 0) > 0)
        else community_initial
    )
    # A report matches the exact page or any page of the same registered domain. On a scam
    # domain that is the point (the whole domain is bad); on a large established site
    # (wikipedia.org, facebook.com, a bank) one report about another page must not condemn
    # every page, so such a domain-only match is a warning, not a verdict.
    comm_reports = comm_hit.get("reports") or []
    comm_exact = any(
        r.get("normalized_key") == comm_hit.get("normalized_key") for r in comm_reports
    )
    comm_established = (
        platform is not None
        or is_trusted_host(final_host)
        or (domain_info.get("age_days") or 0) >= 5 * 365
    )
    community_danger = comm_hit.get("approved_reports_count", 0) > 0 and (
        comm_exact or not comm_established or not comm_reports
    )
    if community_danger:
        score = max(score, 94)
        add_reason(
            "danger",
            f"Cộng đồng đã tố cáo ({comm_hit['approved_reports_count']} hồ sơ xác minh)",
            comm_hit["summary"],
            "community",
        )
    elif comm_hit.get("approved_reports_count", 0) > 0:
        score += 20
        add_reason(
            "warning",
            "Có hồ sơ tố cáo một trang khác trên cùng tên miền",
            f"Cộng đồng đã tố cáo {comm_hit['approved_reports_count']} địa chỉ thuộc "
            f"{comm_hit.get('domain_key') or final_host}, nhưng không phải đúng trang này. "
            "Tên miền này lâu năm hoặc thuộc tổ chức lớn, nên Lynveris không kết luận cả trang là lừa đảo.",
            "community",
        )
    elif comm_hit.get("pending_reports_count", 0) > 0:
        score = max(score + 30, 58)
        add_reason(
            "warning",
            "Đang có phản ánh chờ kiểm duyệt từ cộng đồng",
            comm_hit["summary"],
            "community",
        )

    # 2. Redirect Chain & Official Brand Verification (solves the HUTECH redirect scenario!)
    if sandbox.get("redirect_count", 0) > 0:
        if sandbox.get("domain_changed"):
            if verified_brand:
                add_reason(
                    "safe",
                    f"Chuyển hướng đến đúng cổng chính thức: {verified_brand['name']}",
                    f"Link ban đầu ({sandbox.get('initial_domain')}) tự động chuyển hướng ({sandbox['redirect_count']} bước) "
                    f"đến tên miền chính chủ {verified_brand['matched_domain']}.",
                    "redirect",
                )
            else:
                score += 14
                add_reason(
                    "warning",
                    f"Link đổi tên miền qua {sandbox['redirect_count']} bước chuyển hướng",
                    f"Từ {sandbox.get('initial_domain')} chuyển sang đích thực tế là {sandbox.get('final_domain')}. "
                    "Hãy kiểm tra kỹ tên miền cuối cùng và ảnh chụp màn hình.",
                    "redirect",
                )
        else:
            add_reason(
                "info",
                f"Chuyển hướng nội bộ ({sandbox['redirect_count']} bước)",
                f"Vẫn giữ nguyên tên miền đăng ký {sandbox.get('final_domain')}.",
                "redirect",
            )
    elif verified_brand:
        add_reason(
            "safe",
            f"Xác thực tên miền chính chủ: {verified_brand['name']}",
            f"Tên miền {verified_brand['matched_domain']} khớp với danh mục tổ chức chính thức.",
            "brand",
        )

    # 3. Zero-day Brand Impersonation & Sensitive DOM Forms!
    harvests_data = bool(
        dom.get("has_password_field")
        or dom.get("has_otp_field")
        or dom.get("has_card_or_id_field")
        or dom.get("has_apk_download")
        or dom.get("cross_origin_form_hosts")
        or dom.get("telegram_bot_exfiltration")
    )
    host_lure = lure_token_in_host(final_host)
    if impersonated and not verified_brand:
        top_imp = impersonated[0]
        if harvests_data or host_lure or dom.get("urgency_phrases"):
            score = max(score + 55, 84)
            add_reason(
                "danger",
                f"Phát hiện dấu hiệu GIẢ MẠO giao diện/nội dung: {top_imp['name']}",
                f"Nội dung trang đích chứa nhận diện của '{top_imp['name']}' ('{top_imp['matched_evidence']}'), "
                f"nhưng tên miền thực tế lại là '{top_imp['actual_domain']}' "
                f"(không thuộc miền chính thức {', '.join(top_imp['official_domains'])}) "
                "và trang có biểu mẫu thu thập thông tin hoặc lời hối thúc.",
                "dom_brand",
            )
        else:
            score += 12
            add_reason(
                "warning",
                f"Trang nhắc tới {top_imp['name']} nhưng không thuộc tên miền chính thức",
                f"Tên miền thực tế là '{top_imp['actual_domain']}', không thuộc "
                f"{', '.join(top_imp['official_domains'][:3])}. Trang chưa yêu cầu nhập thông tin; "
                "có thể là bài viết hoặc cửa hàng nhắc tên tổ chức này.",
                "dom_brand",
            )

    if hosted_platform and not verified_brand:
        score += 14 if harvests_data else 8
        add_reason(
            "warning",
            f"Trang do người dùng tự tạo trên nền tảng {hosted_platform.name}",
            f"Tên miền {final_host} đúng là của {hosted_platform.name}, nhưng ai cũng đăng được biểu mẫu, "
            "trang hoặc kênh tại đây. Điều này không chứng minh người gửi là tổ chức chính thức.",
            "brand",
        )

    free_host = free_hosting_suffix(final_host)
    if free_host and not verified_brand:
        score += 18 if harvests_data else 10
        add_reason(
            "warning",
            f"Trang dựng trên dịch vụ tạo web miễn phí ({free_host})",
            "Ai cũng có thể tạo trang tại đây trong vài phút mà không cần xác minh danh tính; "
            "đây là nơi các bộ kit lừa đảo thường được đặt.",
            "infra",
        )

    if dom.get("telegram_bot_exfiltration"):
        score = max(score + 60, 96)
        add_reason(
            "danger",
            "Mã nguồn lén gửi dữ liệu về Telegram Bot",
            "Kỹ thuật điển hình của bộ kit phishing thu thập tài khoản/OTP của nạn nhân về nhóm Telegram kẻ gian.",
            "dom_security",
        )

    if dom.get("has_apk_download") and not verified_brand:
        score = max(score + 48, 86)
        add_reason(
            "danger",
            "Trang web dụ tải tệp cài đặt Android (.apk) ngoài kho ứng dụng",
            "Tuyệt đối không cài file .apk từ đường link lạ (nguy cơ mã độc giả danh VNeID/Thuế/Ngân hàng chiếm quyền điều khiển máy).",
            "dom_security",
        )

    # Direct URL path / hostname malware & impersonation lures (catches offline or direct-download .apk / raw-IP links!)
    raw_url_pair = f"{initial_url_info.get('original', '')} {(final_url_info or initial_url_info).get('original', '')}"
    final_host_chk = ((final_url_info or initial_url_info).get("hostname") or "").strip().lower()
    if not verified_brand:
        if re.search(r"\.(apk|exe|msi|scr|bat)(\?|#|$|/|\b)", raw_url_pair, flags=re.IGNORECASE):
            score = max(score + 52, 88)
            add_reason(
                "danger",
                "Đường dẫn tải trực tiếp tệp cài đặt độc hại (.APK / .EXE) ngoài kho ứng dụng",
                "Tuyệt đối không tải hoặc cài tệp .apk từ đường link tin nhắn (thủ đoạn phổ biến giả danh Ngân hàng, VNeID, Công an để chiếm quyền điều khiển máy).",
                "url_security",
            )
        try:
            ipaddress.ip_address(final_host_chk)
            score = max(score + 26, 65)
            add_reason(
                "danger",
                f"Sử dụng địa chỉ IP máy chủ thô ({final_host_chk}) thay vì tên miền chính thức",
                "Không có bất kỳ ngân hàng, ví điện tử hay cơ quan nhà nước hợp pháp nào gửi đường link xác thực bằng dãy số IP trần.",
                "infra",
            )
        except ValueError:
            pass
        initial_host = (initial_url_info.get("hostname") or "").strip().lower()
        lure_host_token = host_lure or lure_token_in_host(initial_host)
        path_text = " ".join(
            f"{info.get('original', '')}".split("://", 1)[-1].partition("/")[2]
            for info in (initial_url_info, final_url_info or initial_url_info)
        )
        lure_path_token = None if lure_host_token else lure_token_in_text(path_text)
        if lure_host_token:
            score = max(score + 28, 74)
            add_reason(
                "danger",
                f"Tên miền chứa từ khóa mạo danh Ngân hàng / Định danh / OTP ('{lure_host_token}')",
                "Tên miền này không thuộc tổ chức nào trong danh mục chính thức. Kẻ gian ghép tên ngân hàng "
                "hoặc chữ 'otp', 'vneid', 'xac-minh' vào tên miền lạ để đánh lừa người nhận tin nhắn.",
                "lexical",
            )
        elif lure_path_token and not is_trusted_host(final_host):
            score += 10
            add_reason(
                "warning",
                f"Đường dẫn nhắc tới '{lure_path_token}' trên tên miền chưa xác minh",
                "Tên ngân hàng hay chữ 'otp' trong phần đường dẫn không chứng minh trang thuộc tổ chức đó.",
                "lexical",
            )

    # v2 look-alike rules (brand registry): fake spellings, brand + scam word, brand placed in
    # a sub-domain, hidden destinations behind forwarding links, unexpanded shorteners.
    lookalike_seen: set[tuple[str, str]] = set()
    for finding in lookalike_findings:
        key = (finding.code, finding.host)
        if key in lookalike_seen:
            continue
        lookalike_seen.add(key)
        if finding.level == "danger":
            score = max(score + 20, finding.floor)
        elif finding.level == "warning":
            score += finding.points
        add_reason(finding.level, finding.title, finding.detail, "lookalike")

    if (dom.get("has_otp_field") or dom.get("has_card_or_id_field")) and not verified_brand:
        score = max(score + 34, 72)
        add_reason(
            "danger",
            "Trang đích yêu cầu nhập mã OTP / CCCD / Thẻ ngân hàng",
            "Phát hiện trường thu thập dữ liệu định danh hoặc xác thực giao dịch trên tên miền chưa được xác thực thương hiệu.",
            "dom_security",
        )
    elif dom.get("has_password_field") and not verified_brand:
        score += 20
        add_reason(
            "warning",
            "Trang đích có biểu mẫu đăng nhập mật khẩu",
            "Không nhập mật khẩu tài khoản trường học, ngân hàng hay mạng xã hội nếu tên miền không phải trang chính thức.",
            "dom_security",
        )

    if dom.get("cross_origin_form_hosts") and not verified_brand:
        score += 18
        add_reason(
            "warning",
            "Biểu mẫu gửi dữ liệu sang máy chủ bên thứ ba",
            f"Form gửi thông tin tới: {', '.join(dom['cross_origin_form_hosts'])}.",
            "dom_security",
        )

    if dom.get("urgency_phrases") and not verified_brand:
        score += 12
        add_reason(
            "warning",
            "Ngôn từ thúc giục / đe dọa khóa tài khoản",
            f"Phát hiện cụm từ gây áp lực tâm lý trên trang: {', '.join(dom['urgency_phrases'])}.",
            "dom_security",
        )

    # 4. Infrastructure: Domain Age (RDAP), High-Risk TLD & SSL/TLS
    age_days = domain_info.get("age_days")
    if age_days is not None:
        if age_days < 30 and not verified_brand:
            score += 28
            add_reason(
                "danger",
                f"Tên miền vừa mới đăng ký ({age_days} ngày tuổi)",
                "Các website lừa đảo thường mua tên miền mới tinh sử dụng trong vài ngày rồi bỏ.",
                "infra",
            )
        elif age_days < 120 and not verified_brand:
            score += 12
            add_reason(
                "warning",
                f"Tên miền còn mới ({age_days} ngày tuổi)",
                domain_info.get("detail", ""),
                "infra",
            )
        elif (
            age_days >= 365
            and age_is_meaningful(final_host_name or final_host, final_path)
            and not any(r["level"] == "danger" for r in reasons)
        ):
            # Age of the registered domain says nothing about a page on a shared platform,
            # shortener or resold suffix (vn.com), and must not soften a danger finding.
            score = max(5, score - 6)
            add_reason(
                "safe",
                f"Tên miền lâu năm ({round(age_days / 365.25, 1)} năm)",
                domain_info.get("detail", ""),
                "infra",
            )
    elif domain_info.get("is_vn_gov_or_edu"):
        score = max(5, score - 12)
        add_reason(
            "safe",
            "Không gian tên miền Giáo dục / Cơ quan Nhà nước Việt Nam (.edu.vn / .gov.vn)",
            domain_info.get("detail", ""),
            "infra",
        )

    if domain_info.get("is_high_risk_tld") and not verified_brand:
        score += 16
        add_reason(
            "warning",
            f"Sử dụng đuôi tên miền rủi ro cao (.{domain_info.get('suffix')})",
            "Đuôi tên miền giá rẻ thường xuyên xuất hiện trong các chiến dịch phát tán tin nhắn rác lừa đảo.",
            "infra",
        )

    if tls_info.get("status") == "private_address":
        add_reason(
            "info",
            "Tên miền trỏ về địa chỉ trong mạng nội bộ",
            "Lynveris không kết nối tới địa chỉ nội bộ. Có thể nhà mạng đang chặn tên miền này "
            "hoặc link được tạo để dò mạng nhà bạn.",
            "infra",
        )
    if tls_info.get("status") in {"invalid_cert", "expired", "no_https"}:
        score += 22 if dom.get("has_password_field") else 14
        add_reason(
            "warning",
            "Kết nối bảo mật SSL/TLS không đảm bảo",
            tls_info.get("detail", "Không có chứng chỉ HTTPS hợp lệ."),
            "infra",
        )

    # 5. Lexical Signals & Local HistGradientBoosting ML Model
    strong_url = [
        s for s in url_signals if s.get("severity") == "strong" and s.get("source") == "url"
    ]
    if strong_url and not verified_brand:
        score = max(score + 24, 65)
        for s in strong_url[:2]:
            add_reason("danger", s["title"], s["detail"], "lexical")

    active_model = model_final or model_initial
    # The URL model reads the shape of an address. On a known platform (youtube.com/watch?v=...,
    # facebook.com/groups/...) the shape is the platform's, not the author's, so the model only
    # adds false alarms there; the platform warnings above already cover such pages.
    if (
        active_model.get("status") == "ready"
        and active_model.get("alert")
        and not verified_brand
        and platform is None
    ):
        ml_score = round(float(active_model.get("score") or 0), 3)
        if active_model.get("feature_version") == "url-v2":
            # Two thresholds chosen on validation: "high" keeps false alarms <= 1%, "caution"
            # <= 3%. Alone, the model can raise a link to caution at most, never to high risk.
            strong_ml = active_model.get("level") == "high"
            if active_model.get("low_support"):
                # The training data had almost no normal sites with this suffix (.vn had one),
                # so a high score here is extrapolation: keep it as a light hint only.
                score += 8
                add_reason(
                    "info",
                    "Mô hình học máy chưa đủ dữ liệu cho loại tên miền này",
                    f"Điểm mô hình {ml_score}, nhưng dữ liệu huấn luyện có rất ít trang hợp lệ cùng "
                    "đuôi tên miền, nên Lynveris chỉ dùng điểm này như gợi ý nhẹ.",
                    "ml_model",
                )
            else:
                score += 30 if strong_ml else 16
                add_reason(
                    "warning",
                    "Mô hình học máy nhận ra cấu trúc giống link lừa đảo"
                    + (" (độ tin cậy cao)" if strong_ml else ""),
                    f"Mô hình URL v2 (đọc ký tự, tên miền và đường dẫn) cho điểm {ml_score}, vượt "
                    + (
                        "ngưỡng chỉ 1% link sạch vượt qua trong tập kiểm định."
                        if strong_ml
                        else "ngưỡng chỉ 3% link sạch vượt qua trong tập kiểm định."
                    ),
                    "ml_model",
                )
        else:
            score += 20
            add_reason(
                "warning",
                "Mô hình học máy HistGradientBoosting cảnh báo cấu trúc URL bất thường",
                f"Điểm phân loại URL ({ml_score}) vượt ngưỡng kiểm định.",
                "ml_model",
            )

    external_clean = int((multi_intel or {}).get("external_clean_count") or 0)
    external_checked = int((multi_intel or {}).get("external_checked_count") or 0)

    if (
        verified_brand
        and not mal_sources
        and threat_initial.get("status") != "detected"
        and (not threat_final or threat_final.get("status") != "detected")
        and not community_danger
    ):
        score = min(score, 8)
    elif (
        not mal_sources
        and not community_danger
        and not any(r["level"] == "danger" for r in reasons)
        # Clean lists for tinyurl.com or google.com say nothing about where the link goes.
        and age_is_meaningful(final_host_name or final_host, final_path)
        and external_clean >= 6
        and not hosted_platform
        and not free_host
        and tls_info.get("valid") is True
        and (age_days or 0) >= 365
        and not impersonated
    ):
        score = min(score, 12)

    score = max(2, min(99, score))

    # System 1 -> System 2 Ambiguity Gating (0-token fast path for clear-cut cases):
    # Clearly safe sites (score <= 22) and high-certainty threats (score >= 88) are decided
    # directly by System 1 (HistGradientBoosting ML + 12 sources + DOM/Canary) at 0 token cost.
    # System 2 (Gemini Flash-Lite Vision) is invoked ONLY for gray-zone pages (23 <= score < 88).
    ai_mode = "local_expert"
    ai_headline = ""
    ai_explanation = ""
    ai_tactics: list[str] = []

    needs_system2_llm = bool(
        gemini_api_key and not verified_brand and 23 <= score < 88 and sandbox.get("screenshot_b64")
    )
    if needs_system2_llm:
        try:
            ctx = {
                "initial_url": initial_url_info.get("original"),
                "final_url": (final_url_info or initial_url_info).get("original"),
                "redirect_hops": sandbox.get("redirect_count", 0),
                "page_title": dom.get("title"),
                "verified_official_brand": verified_brand,
                "impersonated_brands": impersonated,
                "has_password": dom.get("has_password_field"),
                "has_otp": dom.get("has_otp_field"),
                "has_apk": dom.get("has_apk_download"),
                "domain_age_days": age_days,
                "tls": tls_info.get("detail"),
                "preliminary_risk_score": score,
            }
            gem = await asyncio.wait_for(
                asyncio.to_thread(
                    _sync_gemini_url_review,
                    gemini_api_key,
                    gemini_model,
                    ctx,
                    sandbox.get("screenshot_b64"),
                ),
                timeout=9.0,
            )
            if gem:
                ai_mode = "gemini_multimodal"
                adj = int(gem.get("ai_risk_adjustment") or 0)
                if not verified_brand:
                    score = max(2, min(99, score + max(-15, min(25, adj))))
                ai_headline = str(gem.get("headline") or "").strip()
                ai_explanation = str(gem.get("explanation") or "").strip()
                ai_tactics = [str(x) for x in (gem.get("detected_tactics") or [])[:4]]
        except Exception:
            ai_mode = "local_expert_fallback"

    verdict, verdict_title = verdict_for_score(score)
    if verdict == "no_signs":
        if sandbox.get("status") == "unreachable" and not verified_brand:
            verdict = "insufficient"
            verdict_title = "Trang đích không phản hồi"
        elif verified_brand:
            verdict_title = f"Tên miền chính thức của {verified_brand['name']}"
        elif external_checked:
            verdict_title = (
                f"Chưa phát hiện dấu hiệu lừa đảo ({external_clean}/{external_checked} nguồn "
                "bên ngoài chưa ghi nhận)"
            )

    if not ai_explanation:
        final_host = (final_url_info or initial_url_info).get("hostname", "")
        page_title = dom.get("title") or "Không có tiêu đề"
        if verified_brand and not sandbox_opened:
            ai_headline = f"Tên miền thuộc {verified_brand['name']}."
            ai_explanation = (
                f"'{final_host}' nằm trong danh mục tên miền chính thức của {verified_brand['name']} "
                f"({verified_brand['matched_domain']}). Sandbox chưa mở trang nên Lynveris chưa xem nội dung; "
                "hãy chắc chắn địa chỉ trên trình duyệt đúng từng ký tự trước khi đăng nhập."
            )
        elif verified_brand:
            ai_headline = f"Đích đến hợp lệ thuộc {verified_brand['name']}."
            ai_explanation = (
                f"Hệ thống đã mở link trong Sandbox an toàn và xác nhận trang cuối cùng thuộc tên miền chính thức "
                f"{verified_brand['matched_domain']} (Tiêu đề trang: '{page_title}'). "
                + (
                    f"Mặc dù link gốc đi qua {sandbox.get('redirect_count')} bước chuyển hướng, điểm đến thực tế là cổng chính thống."
                    if sandbox.get("redirect_count", 0) > 0
                    else "Chứng chỉ bảo mật và định danh tên miền đều khớp."
                )
            )
        elif verdict == "high":
            ai_headline = "Phát hiện nhiều bằng chứng lừa đảo / giả mạo nguy hiểm!"
            top_reasons = "; ".join(r["title"] for r in reasons if r["level"] == "danger")[:240]
            ai_explanation = (
                f"Phân tích đa tầng trên trang đích '{final_host}' (Tiêu đề: '{page_title}') ghi nhận rủi ro rất cao ({score}/100): "
                f"{top_reasons}. Tuyệt đối không đăng nhập, không cung cấp mã OTP và không tải ứng dụng từ trang này."
            )
        elif verdict == "caution":
            ai_headline = "Trang web có một số đặc điểm kỹ thuật cần kiểm chứng thêm."
            ai_explanation = (
                f"Trang đích thực tế nằm tại '{final_host}'"
                + (f" (Tiêu đề: '{page_title}')" if sandbox_opened else "")
                + ". Dù chưa nằm trong danh sách đen, hãy đối chiếu kỹ tên miền"
                + (" và ảnh chụp trang bên dưới" if sandbox_opened else "")
                + " trước khi nhập thông tin cá nhân."
            )
        elif sandbox_opened:
            ai_headline = "Chưa ghi nhận hành vi thu thập dữ liệu hay giả mạo thương hiệu."
            ai_explanation = (
                f"Sandbox đã truy cập '{final_host}' (Tiêu đề: '{page_title}'), không phát hiện kịch bản giả mạo thương hiệu, "
                "tệp cài đặt .apk độc hại hay cảnh báo từ cộng đồng."
            )
        else:
            ai_headline = "Chưa phát hiện dấu hiệu lừa đảo trong địa chỉ link."
            ai_explanation = (
                f"Lynveris đã phân tích địa chỉ '{final_host}' (cấu trúc URL, mô hình học máy, nguồn đã bật) "
                "nhưng chưa mở trang. Bật Sandbox để xem trang đích, chuyển hướng và biểu mẫu thu thập thông tin."
            )

    risk_score_10 = max(1, min(10, round(score / 10)))
    ai_bullets = _build_forensic_ai_bullets(
        verdict=verdict,
        score=score,
        verified_brand=verified_brand,
        hosted_platform=hosted_platform.name if hosted_platform else None,
        sandbox_opened=sandbox_opened,
        final_url_info=final_url_info or initial_url_info,
        sandbox=sandbox,
        tls_info=tls_info,
        domain_info=domain_info,
        multi_intel=multi_intel,
        comm_hit=comm_hit,
        ai_explanation=ai_explanation,
    )

    return {
        "risk_score": score,
        "risk_score_10": risk_score_10,
        "verdict": verdict,
        "verdict_title": verdict_title,
        "ai_mode": ai_mode,
        "ai_headline": ai_headline,
        "ai_explanation": ai_explanation,
        "ai_bullets": ai_bullets,
        "ai_tactics": ai_tactics,
        "reasons": reasons,
        "verified_brand": verified_brand,
        "hosted_platform": hosted_platform.name if hosted_platform else None,
    }


def _build_forensic_ai_bullets(
    *,
    verdict: str,
    score: int,
    final_url_info: dict,
    sandbox: dict,
    verified_brand: dict | None = None,
    hosted_platform: str | None = None,
    sandbox_opened: bool = True,
    tls_info: dict,
    domain_info: dict,
    multi_intel: dict | None,
    comm_hit: dict,
    ai_explanation: str,
) -> list[str]:
    """Generate 6 detailed, ChongLuaDao-surpassing forensic AI analysis bullets in clear Vietnamese."""
    dom = sandbox.get("dom") or {}
    contacts = dom.get("contacts") or {}
    verified = verified_brand or dom.get("verified_official_brand")
    impersonated = dom.get("impersonated_brands") or []
    canary = sandbox.get("canary_probe") or {}
    cloaking = sandbox.get("cloaking") or {}
    final_host = final_url_info.get("hostname") or ""
    reg_dom = final_url_info.get("registered_domain") or final_host
    title = (dom.get("title") or "").strip()
    meta_desc = (dom.get("meta_description") or "").strip()
    hops_n = int(sandbox.get("redirect_count") or 0)

    bullets: list[str] = []

    # Bullet 1: Website identity, purpose & redirect resolution
    if verified and not sandbox_opened:
        b1 = (
            f"Tên miền {final_host} nằm trong danh mục tên miền chính thức của {verified['name']} "
            f"({verified['matched_domain']}); Sandbox chưa mở trang nên chưa xem nội dung."
        )
    elif hosted_platform and not verified:
        b1 = (
            f"Trang {final_host} thuộc nền tảng {hosted_platform}, nơi ai cũng đăng được nội dung; "
            "tên miền thật không chứng minh người tạo trang là tổ chức chính thức."
        )
    elif verified:
        b1 = (
            f"Trang {final_host} được xác thực là cổng thông tin chính thức của {verified['name']}"
            + (f' (tiêu đề: "{title[:95]}")' if title else "")
            + (
                f", đã tự động giải mã qua {hops_n} bước chuyển hướng về đúng tên miền gốc {verified['matched_domain']}."
                if hops_n > 0
                else ", nội dung và định danh tên miền hoàn toàn hợp lệ."
            )
        )
    elif impersonated:
        imp = impersonated[0]
        b1 = (
            f'CẢNH BÁO MẠO DANH: Giao diện trang {final_host} sử dụng nhận diện của "{imp["name"]}" '
            f'(dấu hiệu: "{imp["matched_evidence"]}"), nhưng lại chạy trên tên miền lạ {imp["actual_domain"]} '
            f"thay vì cổng chính thức ({', '.join(imp['official_domains'][:2])})."
        )
    elif title or meta_desc:
        desc_part = f' — mô tả: "{meta_desc[:120]}"' if meta_desc else ""
        b1 = (
            f'Trang đích {final_host} hiển thị tiêu đề "{title[:95] or "Không tiêu đề"}"{desc_part}'
            + (
                f" (sau khi bóc tách {hops_n} chặng chuyển hướng trong Sandbox)."
                if hops_n > 0
                else "."
            )
        )
    else:
        b1 = ai_explanation

    bullets.append(b1)

    # Bullet 2: Domain registration lifecycle (RDAP / VNNIC)
    created_at = domain_info.get("created_at")
    expires_at = domain_info.get("expires_at")
    registrar = domain_info.get("registrar")
    age_days = domain_info.get("age_days")
    if created_at and age_days is not None:
        years = round(age_days / 365.25, 1)
        exp_txt = f" và còn hạn đến {expires_at[:10]}" if expires_at else ""
        reg_txt = f" tại nhà đăng ký {registrar}" if registrar else ""
        stability = (
            f"cho thấy tên miền có lịch sử hoạt động lâu năm ({years} năm) và ổn định, không phải miền rác mới tạo."
            if age_days >= 365
            else (
                f"tên miền mới chỉ tồn tại {age_days} ngày — dấu hiệu rất phổ biến ở các chiến dịch dựng web lừa đảo ngắn hạn!"
                if age_days < 45
                else f"thời gian hoạt động khoảng {age_days} ngày, cần kết hợp kiểm tra thêm nội dung."
            )
        )
        bullets.append(
            f"Tên miền {reg_dom} đăng ký từ ngày {created_at[:10]}{exp_txt}{reg_txt}, {stability}"
        )
    elif domain_info.get("is_vn_gov_or_edu"):
        bullets.append(
            f"Tên miền {reg_dom} thuộc không gian định danh Giáo dục / Cơ quan Nhà nước Việt Nam (.edu.vn / .gov.vn) "
            "do VNNIC thẩm định hồ sơ pháp lý trước khi cấp phát, độ tin cậy nguồn gốc cao."
        )
    else:
        bullets.append(
            f"Thông tin vòng đời WHOIS/RDAP của {reg_dom}: {domain_info.get('detail') or 'Nhà đăng ký ẩn thông tin công khai'}."
        )

    # Bullet 3: Business transparency, Tax ID, Contact Email & Hotline extracted from DOM
    emails = contacts.get("emails") or []
    phones = contacts.get("phones") or []
    tax_id = contacts.get("tax_id")
    same_email = contacts.get("has_same_domain_email")
    has_policy = contacts.get("has_privacy_or_terms")
    has_bct = contacts.get("has_bct_badge")

    trust_parts: list[str] = []
    if tax_id:
        trust_parts.append(f"Mã số thuế/ĐKKD {tax_id}")
    if emails:
        trust_parts.append(
            f"email liên hệ {emails[0]}"
            + (" (trùng khớp tên miền chính thức)" if same_email else "")
        )
    if phones:
        trust_parts.append(f"điện thoại/hotline {phones[0]}")
    if has_bct:
        trust_parts.append("liên kết xác nhận Bộ Công Thương (online.gov.vn)")
    if has_policy:
        trust_parts.append("có mục Chính sách bảo mật / Điều khoản minh bạch")

    if not sandbox_opened:
        bullets.append(
            "Chưa kiểm tra thông tin pháp nhân (Mã số thuế, email, hotline) vì Sandbox chưa mở trang đích."
        )
    elif trust_parts:
        bullets.append(
            "Trang công khai thông tin định danh & liên hệ gồm: "
            + ", ".join(trust_parts)
            + ", giúp người dùng có cơ sở đối chiếu pháp nhân thực tế."
        )
    else:
        bullets.append(
            "Trên giao diện hiển thị chưa ghi nhận Mã số thuế doanh nghiệp hay email liên hệ thuộc cùng tên miền; "
            "người dùng không nên tự ý giao dịch tài chính nếu chưa xác minh đơn vị chủ quản."
        )

    # Bullet 4: SSL/TLS X.509 & 12-Source Threat Intelligence Matrix
    tls_detail = tls_info.get("detail") or "Chưa xác định chứng chỉ SSL"
    total_src = int((multi_intel or {}).get("external_checked_count") or 0)
    clean_src = int((multi_intel or {}).get("external_clean_count") or 0)
    mal_src = int((multi_intel or {}).get("malicious_count") or 0)
    skipped_src = int((multi_intel or {}).get("unavailable_count") or 0)
    comm_cnt = int(comm_hit.get("approved_reports_count") or 0)
    if mal_src > 0 or comm_cnt > 0:
        bullets.append(
            f"ĐỐI CHIẾU ĐA NGUỒN PHÁT HIỆN NGUY HIỂM: Có {mal_src}/{total_src} nguồn tình báo an ninh mạng "
            f"và {comm_cnt} hồ sơ cộng đồng xác nhận độc hại ({tls_detail})."
        )
    elif total_src:
        bullets.append(
            f"Đã đối chiếu {total_src} nguồn tình báo bên ngoài: {clean_src}/{total_src} nguồn chưa ghi nhận cảnh báo"
            + (f", {skipped_src} nguồn không kiểm tra được hoặc đang tắt" if skipped_src else "")
            + f". Chưa ghi nhận không đồng nghĩa an toàn tuyệt đối; chứng chỉ bảo mật: {tls_detail}"
        )
    else:
        bullets.append(
            "Chưa tra nguồn tình báo bên ngoài (tùy chọn tra nguồn đang tắt hoặc nguồn không phản hồi); "
            f"chứng chỉ bảo mật: {tls_detail}"
        )

    # Bullet 5: Proactive Sandbox Behavioral Forensics (Anti-Cloaking + Forms + Active Canary Probe)
    behav_parts: list[str] = []
    if not sandbox_opened:
        behav_parts.append(
            "chưa chạy vì Sandbox đang tắt hoặc không mở được trang, nên chưa kiểm tra biểu mẫu, "
            "tệp .APK hay hành vi đánh tráo giao diện"
        )
    if not sandbox_opened:
        pass
    elif cloaking.get("detected"):
        behav_parts.append("PHÁT HIỆN ĐÁNH TRÁO GIAO DIỆN (Cloaking) giữa Máy tính và Điện thoại")
    else:
        behav_parts.append(
            "giao diện Máy tính và Điện thoại đồng nhất (không có hành vi ẩn mình Cloaking)"
        )

    if not sandbox_opened:
        pass
    elif canary.get("executed"):
        behav_parts.append(canary.get("detail") or "đã kiểm thử bơm tài khoản chim mồi Canary")
    elif dom.get("has_otp_field") or dom.get("has_apk_download"):
        behav_parts.append("phát hiện yêu cầu mã OTP hoặc tải tệp .APK rủi ro cao")
    elif dom.get("has_password_field"):
        behav_parts.append("trang có biểu mẫu đăng nhập mật khẩu")
    else:
        behav_parts.append(
            "không phát hiện biểu mẫu thu thập mật khẩu, mã OTP, thẻ ngân hàng hay tệp .APK ẩn"
        )

    bullets.append("Kiểm định hành vi chủ động trong Sandbox: " + "; ".join(behav_parts) + ".")

    # Bullet 6: Clear family-friendly actionable conclusion
    if verdict == "high" or score >= 70:
        bullets.append(
            "Khuyến nghị hành động: TUYỆT ĐỐI KHÔNG đăng nhập, không cung cấp mã OTP, không cài ứng dụng lạ và không chuyển khoản. "
            "Nếu đã lỡ nhập thông tin, hãy khóa thẻ/đổi mật khẩu trên ứng dụng chính thức ngay lập tức."
        )
    elif verdict == "caution" or score >= 38:
        bullets.append(
            "Khuyến nghị hành động: Hãy đối chiếu kỹ ảnh ghi hình trực tiếp Máy tính/Điện thoại bên cạnh, "
            "không nhập mật khẩu quan trọng và gọi điện hỏi người thân nếu nhận link từ tin nhắn lạ."
        )
    else:
        bullets.append(
            "Khuyến nghị hành động: Chưa thấy dấu hiệu lừa đảo. Khi thao tác, vẫn nên giữ thói quen kiểm tra đúng địa chỉ tên miền trên thanh trình duyệt."
        )

    return bullets


async def analyze_screenshot_and_qr(
    *,
    raw_bytes: bytes,
    user_note: str,
    community_engine,
    url_model=None,
    gemini_api_key: str = "",
    gemini_model: str = "gemini-3.5-flash-lite",
) -> dict:
    """Scan uploaded screenshot/photo for VietQR, URL QR, scam chat patterns, and lookup Community DB."""
    from .message_analyzer import assess_message_urls  # local: message_analyzer is heavier

    preview_b64, dimensions = sanitize_and_compress_image(raw_bytes, max_side=1024, quality=72)
    qr_items = decode_qr_codes_from_bytes(raw_bytes)

    entity_checks: list[dict] = []
    risk_score = 12
    findings: list[str] = []

    for qr in qr_items:
        if qr["kind"] == "vietqr":
            vq = qr["vietqr"]
            lookup = lookup_entity(
                community_engine,
                "bank",
                vq["account_number"],
                bank_bin=vq["bank_bin"],
            )
            entity_checks.append(
                {
                    "source": "Mã VietQR trong ảnh",
                    "vietqr_details": vq,
                    "community_lookup": lookup,
                }
            )
            findings.append(
                f"Giải mã thành công VietQR chuyển khoản: Ngân hàng {vq['bank_name']} · "
                f"STK {vq['account_number']}"
                + (f" · Chủ TK: {vq['account_holder']}" if vq.get("account_holder") else "")
                + (f" · Số tiền: {vq['amount_vnd']:,}đ" if vq.get("amount_vnd") else "")
            )
            if lookup["approved_reports_count"] > 0:
                risk_score = max(risk_score, 96)
                findings.append(lookup["summary"])
            elif lookup["pending_reports_count"] > 0:
                risk_score = max(risk_score, 62)
                findings.append(lookup["summary"])
        elif qr["kind"] == "url":
            lookup = lookup_entity(community_engine, "url", qr["url"])
            # Same offline rules as a link in a message: fake brand names, hidden hosts, ML.
            offline = next(iter(assess_message_urls([qr["url"]], url_model)), None)
            entity_checks.append(
                {
                    "source": "Mã QR chứa đường link",
                    "url": qr["url"],
                    "community_lookup": lookup,
                    "offline_check": offline,
                }
            )
            findings.append(f"Phát hiện mã QR dẫn tới đường link: {qr['url']}")
            level = (offline or {}).get("level")
            if lookup["approved_reports_count"] > 0:
                risk_score = max(risk_score, 94)
                findings.append(lookup["summary"])
            elif level == "danger":
                risk_score = max(risk_score, 88)
                findings.append(
                    "Link trong mã QR có dấu hiệu giả mạo: "
                    + (offline.get("lookalike") or offline.get("lure_token") or "tên miền lạ")
                )
            elif level == "warning":
                risk_score = max(risk_score, 55)
            elif not (offline or {}).get("official_brand"):
                # An unknown site behind a QR code still needs checking before paying or logging in.
                risk_score = max(risk_score, 38)

    # Also extract URLs/phones/accounts from user_note if provided
    for url_m in re.findall(r"https?://[^\s<>\"']+", user_note or "", flags=re.IGNORECASE)[:3]:
        lk = lookup_entity(community_engine, "url", url_m)
        offline = next(iter(assess_message_urls([url_m], url_model)), None)
        entity_checks.append(
            {
                "source": "Link trong mô tả",
                "url": url_m,
                "community_lookup": lk,
                "offline_check": offline,
            }
        )
        if lk["approved_reports_count"] > 0:
            risk_score = max(risk_score, 92)
        elif (offline or {}).get("level") == "danger":
            risk_score = max(risk_score, 85)

    ai_mode = "local_qr_and_db"
    ai_headline = ""
    ai_explanation = ""
    tactics: list[str] = []

    if gemini_api_key:
        try:
            gem = await asyncio.wait_for(
                asyncio.to_thread(
                    _sync_gemini_image_review,
                    gemini_api_key,
                    gemini_model,
                    preview_b64,
                    user_note,
                    qr_items,
                ),
                timeout=12.0,
            )
            if gem:
                ai_mode = "gemini_vision"
                gem_score = int(gem.get("risk_score") or 0)
                risk_score = max(risk_score, min(99, gem_score))
                ai_headline = str(gem.get("headline") or "").strip()
                ai_explanation = str(gem.get("explanation") or "").strip()
                tactics = [str(t) for t in (gem.get("tactics") or [])[:5]]

                for ext_acc in (gem.get("extracted_bank_accounts") or [])[:3]:
                    try:
                        lk = lookup_entity(community_engine, "bank", str(ext_acc))
                        entity_checks.append(
                            {
                                "source": "STK đọc từ ảnh (AI OCR)",
                                "account": ext_acc,
                                "community_lookup": lk,
                            }
                        )
                        if lk["approved_reports_count"] > 0:
                            risk_score = max(risk_score, 95)
                    except ValueError:
                        pass
                for ext_ph in (gem.get("extracted_phones") or [])[:3]:
                    try:
                        lk = lookup_entity(community_engine, "phone", str(ext_ph))
                        entity_checks.append(
                            {
                                "source": "SĐT đọc từ ảnh (AI OCR)",
                                "phone": ext_ph,
                                "community_lookup": lk,
                            }
                        )
                        if lk["approved_reports_count"] > 0:
                            risk_score = max(risk_score, 92)
                    except ValueError:
                        pass
        except Exception:
            ai_mode = "local_qr_fallback"

    if risk_score >= 70:
        verdict = "high"
        verdict_title = "Nguy cơ lừa đảo cao"
    elif risk_score >= 38:
        verdict = "caution"
        verdict_title = "Cần kiểm chứng kỹ trước khi thao tác"
    else:
        verdict = "no_signs"
        verdict_title = (
            "Đã giải mã thông tin — Chưa có cảnh báo đỏ"
            if qr_items
            else "Chưa phát hiện mã QR độc hại trong ảnh"
        )

    if not ai_explanation:
        if qr_items:
            ai_headline = findings[0]
            ai_explanation = " ".join(findings) + (
                " Bạn có thể bấm kiểm tra sâu URL trong mã QR hoặc đối chiếu tên chủ tài khoản ngân hàng trước khi chuyển khoản."
                if risk_score < 70
                else " TUYỆT ĐỐI DỪNG GIAO DỊCH: Đối tượng trong mã QR đã bị cộng đồng tố cáo lừa đảo!"
            )
        else:
            ai_headline = "Chưa tìm thấy mã QR chuyển khoản/URL trong ảnh."
            ai_explanation = (
                "Ảnh đã được xóa siêu dữ liệu vị trí (EXIF) an toàn. Để phân tích sâu nội dung đoạn chat trong ảnh chụp màn hình "
                "bằng thị giác máy tính, quản trị viên có thể bật khóa Gemini Vision miễn phí tại trang /admin."
            )

    return {
        "verdict": verdict,
        "verdict_title": verdict_title,
        "risk_score": risk_score,
        "ai_mode": ai_mode,
        "ai_headline": ai_headline,
        "ai_explanation": ai_explanation,
        "tactics": tactics,
        "qr_codes": qr_items,
        "entity_checks": entity_checks,
        "image_dimensions": {"width": dimensions[0], "height": dimensions[1]},
        "banks_supported": len(BANK_BINS),
    }


def prescreen_community_report(
    *,
    target_type: str,
    target_value: str,
    scam_category: str,
    title: str,
    description: str,
    loss_amount_vnd: int,
    has_evidence_image: bool,
) -> tuple[int, str]:
    """Automatic AI/Rule pre-screening score & moderator note for newly submitted scam reports."""
    score = 52
    notes: list[str] = []

    if len(description.strip()) >= 80:
        score += 16
        notes.append("Mô tả tình huống cụ thể")
    elif len(description.strip()) < 25:
        score -= 15
        notes.append("Mô tả khá ngắn, cần kiểm tra kỹ")

    if has_evidence_image:
        score += 18
        notes.append("Có đính kèm ảnh chụp bằng chứng")

    if loss_amount_vnd > 0:
        score += 8
        notes.append(f"Khai báo thiệt hại {loss_amount_vnd:,}đ")

    lower_blob = f"{title} {description} {target_value}".lower()
    if any(
        kw in lower_blob
        for kw in (
            "otp",
            "cccd",
            "vneid",
            "công an",
            "nhiệm vụ",
            "cọc",
            "học bổng",
            "hutech",
            "apk",
            "khóa tài khoản",
            "sai cú pháp",
        )
    ):
        score += 10
        notes.append("Khớp từ khóa kịch bản lừa đảo phổ biến")

    if target_type == "url" and any(
        target_value.lower().endswith(tld) or f"{tld}/" in target_value.lower()
        for tld in (".top", ".xyz", ".cc", ".icu", ".vip", ".click", ".online", ".site")
    ):
        score += 10
        notes.append("URL thuộc nhóm tên miền rủi ro cao")

    score = max(15, min(98, score))
    prefix = "Đề xuất DUYỆT NHANH" if score >= 78 else "Đề xuất XEM XÉT THỦ CÔNG"
    return score, f"{prefix} ({score}/100): " + "; ".join(notes) + "."
