"""Vietnamese Scam Message & Psychological Manipulation Analyzer (works with or without URLs)."""

import re
import unicodedata
from datetime import datetime, timezone
from uuid import uuid4

from .community_db import lookup_entity


def _strip_vn_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D")


SCAM_ARCHETYPES = [
    {
        "code": "impersonate_family_emergency",
        "title": "Giả danh người thân / con cháu mượn tiền khẩn cấp",
        "weight": 54,
        "patterns": [
            r"(mẹ|bố|ba|má|ông|bà|chú|cô|anh|chị)\s*ơi.{0,45}(máy|điện\s*thoại|zalo).{0,35}(hư|hỏng|rớt\s*nước|mất|khóa)",
            r"(chuyển\s*(gấp|giúp|hộ|liền)|mượn\s*gấp).{0,55}(triệu|tr\b|nghìn|ngàn|stk|tài\s*khoản)",
            r"(đang\s*cấp\s*cứu|nhập\s*viện\s*gấp|tai\s*nạn\s*gấp).{0,60}(chuyển\s*tiền|đóng\s*viện\s*phí)",
        ],
        "advice": "DỪNG LẠI NGAY! Hãy bấm gọi điện thoại trực tiếp vào số di động cũ của người thân để kiểm chứng giọng nói thật (cẩn thận cả video call ngắn cắt ghép Deepfake).",
    },
    {
        "code": "impersonate_police_gov",
        "title": "Giả danh Công an / Tòa án / Cán bộ VNeID đe dọa pháp lý",
        "weight": 62,
        "patterns": [
            r"(công\s*an|cơ\s*quan\s*điều\s*tra|viện\s*kiểm\s*sát|tòa\s*án|bộ\s*công\s*an).{0,70}(triệu\s*tập|rửa\s*tiền|ma\s*túy|tài\s*khoản\s*tạm\s*giữ|khởi\s*tố|điều\s*tra)",
            r"(cập\s*nhật|đồng\s*bộ|kích\s*hoạt|nâng\s*cấp).{0,40}(vneid|định\s*danh\s*mức\s*2|cccd|thuế\s*điện\s*tử|bhxh|vssid)",
        ],
        "advice": "Cơ quan Công an, Thuế hay Phường/Xã KHÔNG BAO GIỜ làm việc qua Zalo, không gửi link cài ứng dụng và không bao giờ yêu cầu chuyển tiền để 'chứng minh trong sạch'.",
    },
    {
        "code": "bank_lock_otp",
        "title": "Giả mạo Ngân hàng báo khóa thẻ / trừ phí / đánh cắp OTP",
        "weight": 58,
        "patterns": [
            r"(tài\s*khoản|thẻ\s*ngân\s*hàng|digibank|smartbanking).{0,55}(tạm\s*khóa|bị\s*khóa|đăng\s*nhập\s*lạ|trừ\s*phí|hủy\s*dịch\s*vụ)",
            r"(cung\s*cấp|nhập|gửi|đọc).{0,30}(mã\s*otp|smart\s*otp|mật\s*khẩu|mã\s*xác\s*thực|số\s*cvv)",
            r"điểm\s*thưởng\s*sắp\s*hết\s*hạn.{0,50}(đổi\s*quà|nhận\s*quà)",
        ],
        "advice": "Ngân hàng không bao giờ gửi đường link trong SMS yêu cầu đăng nhập hoặc nhập mã OTP. Hãy tự mở ứng dụng ngân hàng chính thức trên máy để kiểm tra.",
    },
    {
        "code": "task_scam_ctv",
        "title": "Lừa đảo Cộng tác viên việc nhẹ lương cao / Sai cú pháp hoàn tiền",
        "weight": 60,
        "patterns": [
            r"(tuyển\s*cộng\s*tác\s*viên|tuyển\s*ctv|việc\s*nhẹ\s*lương\s*cao|nhiệm\s*vụ\s*chốt\s*đơn|tăng\s*tương\s*tác).{0,60}(hoa\s*hồng|hoàn\s*tiền|shopee|tiktok|lazada)",
            r"(sai\s*cú\s*pháp|sai\s*nội\s*dung\s*chuyển\s*khoản|đóng\s*băng\s*hệ\s*thống).{0,60}(nạp\s*thêm|chuyển\s*thêm|kích\s*hoạt\s*hoàn\s*tiền)",
        ],
        "advice": "Đây là bẫy 'làm nhiệm vụ hoàn tiền'! Kẻ gian luôn trả vài trăm nghìn ở 1-2 đơn đầu rồi vu khống bạn 'sai cú pháp' để chiếm đoạt hàng chục triệu đồng. Tuyệt đối không nạp thêm!",
    },
    {
        "code": "apk_malware",
        "title": "Dụ tải tệp cài đặt độc hại (.APK) & chiếm quyền điều khiển máy",
        "weight": 68,
        "patterns": [
            r"(\.apk\b|cài\s*đặt\s*file|tải\s*ứng\s*dụng\s*ngoài|cấp\s*quyền\s*trợ\s*năng|accessibility)",
        ],
        "advice": "NGUY HIỂM CỰC CAO! Cài tệp .APK lạ và bật Quyền Trợ năng sẽ giúp hacker đọc trộm màn hình, tự lấy mã OTP và rút sạch tiền trong điện thoại của bạn!",
    },
    {
        "code": "prize_scholarship_delivery",
        "title": "Dụ đóng phí trước để nhận Học bổng / Trúng thưởng / Bưu phẩm",
        "weight": 48,
        "patterns": [
            r"(trúng\s*thưởng|nhận\s*học\s*bổng|quà\s*tặng\s*quốc\s*tế|bưu\s*phẩm\s*hải\s*quan).{0,70}(đóng\s*phí|phí\s*hồ\s*sơ|phí\s*thông\s*quan|chứng\s*minh\s*tài\s*chính|chuyển\s*cọc)",
        ],
        "advice": "Mọi thông báo nhận học bổng, quà tặng hay đơn hàng bắt chuyển tiền 'phí giải ngân / phí hồ sơ' vào tài khoản cá nhân đều là lừa đảo.",
    },
]

URGENCY_CUES_RAW = (
    r"(ngay\s*lập\s*tức|ngay\s*hôm\s*nay|trong\s*vòng\s*\d+\s*(phút|giờ)|khẩn\s*cấp|thông\s*báo\s*khẩn|gấp\s*lắm|"
    r"không\s*được\s*nói\s*với\s*ai|giữ\s*bí\s*mật|hết\s*hạn\s*hôm\s*nay)"
)
URGENCY_CUES = re.compile(URGENCY_CUES_RAW, re.IGNORECASE)
URGENCY_CUES_ASCII = re.compile(_strip_vn_accents(URGENCY_CUES_RAW), re.IGNORECASE)

URL_REGEX = re.compile(
    r"(?:https?://[^\s<>\"'()]+|\b(?:[a-z0-9-]+\.)+(?:vn|com|net|org|top|xyz|cc|icu|vip|click|online|site|live|shop|co|me|ly|at|id)(?:/[^\s<>\"'()]*)?)",
    re.IGNORECASE,
)

VN_PHONE_REGEX = re.compile(r"(?<!\d)(?:\+?84|0)(?:3|5|7|8|9|24|28)\d{7,8}\b")

BANK_CONTEXT_RAW = (
    r"(?:stk|số\s*tài\s*khoản|tài\s*khoản|tk|vietcombank|vcb|vietinbank|bidv|techcombank|"
    r"mbbank|\bmb\b|agribank|acb|vpbank|tpbank|sacombank|vib|hdbank|shb|msb|lpbank)"
    r"[^0-9]{0,25}(\d{8,16})\b"
)
BANK_CONTEXT_REGEX = re.compile(_strip_vn_accents(BANK_CONTEXT_RAW), re.IGNORECASE)


def extract_message_entities(text: str) -> dict:
    urls: list[str] = []
    for m in URL_REGEX.finditer(text):
        raw_u = m.group(0).rstrip(".,;:!?)]}")
        full_u = raw_u if "://" in raw_u else f"https://{raw_u}"
        if full_u not in urls:
            urls.append(full_u)

    phones: list[str] = []
    for m in VN_PHONE_REGEX.finditer(text):
        ph = re.sub(r"\D", "", m.group(0))
        if ph.startswith("84") and len(ph) in {10, 11}:
            ph = "0" + ph[2:]
        if ph not in phones:
            phones.append(ph)

    banks: list[str] = []
    ascii_text = _strip_vn_accents(text)
    for m in BANK_CONTEXT_REGEX.finditer(ascii_text):
        acc = m.group(1)
        if acc not in phones and acc not in banks:
            banks.append(acc)

    return {
        "urls": urls[:5],
        "phones": phones[:5],
        "bank_accounts": banks[:5],
    }


def analyze_scam_message(text: str, community_engine) -> dict:
    """Analyze a Vietnamese SMS/Zalo/chat message for psychological manipulation & scam entities."""
    cleaned = unicodedata.normalize("NFC", (text or "").strip())
    if not cleaned:
        raise ValueError("Hãy dán nội dung tin nhắn cần kiểm tra.")
    cleaned_ascii = _strip_vn_accents(cleaned)

    score = 8
    tactics: list[dict] = []
    primary_advice = "Luôn gọi điện thoại trực tiếp qua số đã lưu sẵn để xác minh trước khi chuyển tiền hoặc gửi mã OTP."

    for arch in SCAM_ARCHETYPES:
        for pat in arch["patterns"]:
            match = re.search(pat, cleaned, flags=re.IGNORECASE | re.DOTALL)
            if not match:
                match = re.search(
                    _strip_vn_accents(pat),
                    cleaned_ascii,
                    flags=re.IGNORECASE | re.DOTALL,
                )
            if match:
                score += arch["weight"]
                tactics.append(
                    {
                        "code": arch["code"],
                        "title": arch["title"],
                        "evidence": match.group(0).strip()[:140],
                        "advice": arch["advice"],
                    }
                )
                if len(tactics) == 1:
                    primary_advice = arch["advice"]
                break

    urgency_hits = list({m.group(0) for m in URGENCY_CUES.finditer(cleaned)})[:4]
    if not urgency_hits:
        urgency_hits = list({m.group(0) for m in URGENCY_CUES_ASCII.finditer(cleaned_ascii)})[:4]
    if urgency_hits:
        score += 18
        tactics.append(
            {
                "code": "psychological_urgency",
                "title": "Đòn tâm lý hối thúc / ép giữ bí mật",
                "evidence": ", ".join(urgency_hits),
                "advice": "Kẻ lừa đảo luôn tạo áp lực khẩn cấp để nạn nhân không kịp hỏi ý kiến người thân.",
            }
        )

    entities = extract_message_entities(cleaned)
    entity_lookups: list[dict] = []

    for acc in entities["bank_accounts"]:
        try:
            lk = lookup_entity(community_engine, "bank", acc)
            entity_lookups.append({"type": "bank", "value": acc, "lookup": lk})
            if lk["approved_reports_count"] > 0:
                score = max(score, 96)
            elif lk["pending_reports_count"] > 0:
                score = max(score + 22, 62)
        except ValueError:
            pass

    for ph in entities["phones"]:
        try:
            lk = lookup_entity(community_engine, "phone", ph)
            entity_lookups.append({"type": "phone", "value": ph, "lookup": lk})
            if lk["approved_reports_count"] > 0:
                score = max(score, 94)
            elif lk["pending_reports_count"] > 0:
                score = max(score + 20, 60)
        except ValueError:
            pass

    for u in entities["urls"]:
        try:
            lk = lookup_entity(community_engine, "url", u)
            entity_lookups.append({"type": "url", "value": u, "lookup": lk})
            if lk["approved_reports_count"] > 0:
                score = max(score, 95)
        except ValueError:
            pass

    if entities["urls"] and tactics:
        score += 12

    score = max(5, min(99, score))
    if score >= 68:
        verdict = "high"
        verdict_title = "Cảnh báo: Tin nhắn có dấu hiệu lừa đảo cao!"
        voice_text = (
            f"Cảnh báo nguy hiểm! Tin nhắn này có dấu hiệu {tactics[0]['title'] if tactics else 'lừa đảo'}. "
            "Tuyệt đối không chuyển tiền, không bấm đường link và hãy gọi hỏi người thân ngay!"
        )
    elif score >= 36:
        verdict = "caution"
        verdict_title = "Cần thận trọng xác minh người gửi"
        voice_text = "Hãy thận trọng! Tin nhắn có nội dung nhạy cảm cần gọi điện xác minh trực tiếp với người gửi trước khi làm theo."
    else:
        verdict = "no_signs"
        verdict_title = "Chưa phát hiện kịch bản thao túng lừa đảo"
        voice_text = "Chưa phát hiện kịch bản lừa đảo quen thuộc trong đoạn tin nhắn này."

    return {
        "id": str(uuid4()),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "verdict_title": verdict_title,
        "risk_score": score,
        "tactics": tactics,
        "extracted_entities": entities,
        "entity_lookups": entity_lookups,
        "advice": primary_advice,
        "voice_warning": voice_text,
    }
