"""Vietnamese Scam Message & Psychological Manipulation Analyzer (works with or without URLs)."""

import re
import unicodedata
from datetime import datetime, timezone
from uuid import uuid4

from .brand_registry import free_hosting_suffix, is_trusted_host, lure_token_in_host, match_brand
from .community_db import lookup_entity
from .lookalike import url_findings
from .scoring import verdict_for_score
from .url_normalize import ODD_DOTS, NotAWebLink, browser_view, refang, strip_invisible
from .urls import UrlError, inspect_url, parse_url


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
            r"(tài\s*khoản|thẻ|ngân\s*hàng).{0,40}(đăng\s*nhập|truy\s*cập|giao\s*dịch).{0,30}(thiết\s*bị\s*lạ|bất\s*thường|nước\s*ngoài)",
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
        "weight": 62,
        "patterns": [
            r"(trúng\s*thưởng|trúng\s*giải|quà\s*tặng|tri\s*ân\s*khách\s*hàng|vòng\s*quay|nhận\s*thưởng|giải\s*thưởng|"
            r"học\s*bổng|bưu\s*phẩm|kiện\s*hàng\s*quốc\s*tế).{0,90}"
            r"(đóng\s*phí|nộp\s*phí|chuyển\s*phí|thanh\s*toán\s*phí|phí\s*(nhận|hồ\s*sơ|thông\s*quan|vận\s*chuyển|kích\s*hoạt|giải\s*ngân|làm\s*thủ\s*tục)|"
            r"thuế\s*thu\s*nhập|chuyển\s*(khoản\s*)?trước|chuyển\s*cọc|đặt\s*cọc|chứng\s*minh\s*tài\s*chính)",
        ],
        "advice": "Mọi thông báo nhận học bổng, quà tặng hay giải thưởng bắt chuyển tiền 'phí nhận thưởng / phí hồ sơ / thuế' trước đều là lừa đảo.",
    },
    {
        "code": "electricity_cut",
        "title": "Giả danh Điện lực dọa cắt điện để thu tiền",
        "weight": 52,
        "patterns": [
            r"(điện\s*lực|evn|tiền\s*điện|hóa\s*đơn\s*điện).{0,90}(cắt\s*điện|ngừng\s*cấp\s*điện|tạm\s*ngưng\s*cấp\s*điện|quá\s*hạn|nợ\s*cước|chưa\s*thanh\s*toán)"
            r".{0,90}(chuyển\s*khoản|thanh\s*toán\s*(ngay|gấp|qua)|liên\s*hệ\s*(số|sđt|zalo|ngay)|bấm\s*vào|truy\s*cập|tải\s*(app|ứng\s*dụng)|http|kết\s*bạn)",
        ],
        "advice": "Điện lực không gọi điện hay nhắn tin bắt chuyển khoản gấp để khỏi bị cắt điện. Hãy tra hóa đơn trong ứng dụng EVN chính thức hoặc gọi tổng đài 19001006 / 19009000.",
    },
    {
        "code": "delivery_fee",
        "title": "Giả danh shipper / bưu cục đòi phí giao hàng qua link",
        "weight": 46,
        "patterns": [
            r"(đơn\s*hàng|bưu\s*kiện|kiện\s*hàng|shipper|giao\s*hàng|bưu\s*cục).{0,80}"
            r"(phí\s*(ship|giao|lưu\s*kho|vận\s*chuyển|hải\s*quan)|thanh\s*toán\s*(trước|thêm)|cập\s*nhật\s*(lại\s*)?địa\s*chỉ|giao\s*(hàng\s*)?không\s*thành\s*công)"
            r".{0,80}(link|bấm|truy\s*cập|chuyển\s*khoản|http|\.(com|vn|top|xyz|cc|info))",
        ],
        "advice": "Chỉ thanh toán đơn hàng trong ứng dụng mua sắm hoặc khi nhận hàng. Shipper thật không gửi link bắt cập nhật địa chỉ hay trả 'phí lưu kho'.",
    },
    {
        "code": "investment_crypto",
        "title": "Mời đầu tư / tiền ảo cam kết lợi nhuận cao",
        "weight": 50,
        "patterns": [
            r"(đầu\s*tư|chứng\s*khoán|tiền\s*ảo|tiền\s*số|crypto|usdt|forex|sàn\s*giao\s*dịch|nhóm\s*kín|mã\s*cổ\s*phiếu).{0,90}"
            r"(lợi\s*nhuận|lãi\s*suất\s*cao|cam\s*kết|x2|x3|nhân\s*đôi|hoa\s*hồng|chuyên\s*gia|thầy\s*dạy|hoàn\s*vốn|không\s*rủi\s*ro)",
        ],
        "advice": "Không ai cam kết lợi nhuận chắc chắn. Nhóm kín 'chuyên gia' và sàn lạ thường cho rút lãi nhỏ rồi chiếm toàn bộ tiền nạp.",
    },
    {
        "code": "loan_fee",
        "title": "Cho vay online bắt đóng phí trước khi giải ngân",
        "weight": 54,
        "patterns": [
            r"(vay\s*(tiền|online|nhanh|tín\s*chấp|tiêu\s*dùng|\d)|hồ\s*sơ\s*vay|giải\s*ngân|hỗ\s*trợ\s*vốn|khoản\s*vay).{0,90}"
            r"(phí\s*(bảo\s*hiểm|hồ\s*sơ|giải\s*ngân|xác\s*minh|duyệt)|đóng\s*trước|nộp\s*trước|chuyển\s*trước|chứng\s*minh\s*thu\s*nhập|"
            r"sai\s*số\s*tài\s*khoản|đóng\s*băng|mở\s*khóa\s*khoản\s*vay)",
            r"(đóng|nộp|chuyển)\s*(trước\s*)?(phí|tiền)\s*(bảo\s*hiểm|hồ\s*sơ|xác\s*minh|duyệt|giải\s*ngân)?.{0,60}(khoản\s*vay|giải\s*ngân|hồ\s*sơ\s*vay)",
        ],
        "advice": "Công ty tài chính hợp pháp không thu phí trước khi giải ngân. Yêu cầu 'đóng phí bảo hiểm / mở băng khoản vay' là lừa đảo.",
    },
    {
        "code": "sim_lock",
        "title": "Giả danh nhà mạng dọa khóa SIM / đòi chuẩn hóa thông tin",
        "weight": 44,
        "patterns": [
            r"(sim|thuê\s*bao|nhà\s*mạng|viettel|vinaphone|mobifone|vietnamobile).{0,80}"
            r"(khóa\s*(2|hai)\s*chiều|bị\s*khóa|chuẩn\s*hóa\s*thông\s*tin|thu\s*hồi\s*(số|sim)|nâng\s*cấp\s*(lên\s*)?(4g|5g|esim)|đổi\s*sim)",
        ],
        "advice": "Nhà mạng không yêu cầu đọc mã OTP hay cài ứng dụng lạ qua cuộc gọi. Hãy tự ra cửa hàng hoặc dùng ứng dụng chính thức của nhà mạng.",
    },
    {
        "code": "account_takeover_code",
        "title": "Xin mã xác nhận để chiếm tài khoản Zalo / Facebook",
        "weight": 64,
        "patterns": [
            r"(gửi|đọc|cho|chụp|nhắn)\s*(lại\s*)?(giúp\s*)?(mình|em|anh|chị|tôi|cháu|con)?\s*(cái\s*)?"
            r"(mã|code)\s*(\d\s*số|xác\s*nhận|vừa\s*(gửi|nhắn|nhận|về)|kích\s*hoạt|zalo|facebook|đăng\s*nhập)",
        ],
        "advice": "Không bao giờ đọc hoặc chụp gửi mã xác nhận cho người khác, kể cả bạn bè: kẻ gian dùng mã này chiếm tài khoản rồi lừa người thân của bạn.",
    },
    {
        "code": "tax_insurance_refund",
        "title": "Giả danh cơ quan Thuế / BHXH hoàn tiền qua ứng dụng lạ",
        "weight": 52,
        "patterns": [
            r"(hoàn\s*thuế|quyết\s*toán\s*thuế|hoàn\s*tiền\s*bảo\s*hiểm|trợ\s*cấp|bhxh\s*một\s*lần|chi\s*trả\s*bảo\s*hiểm).{0,90}"
            r"(cài\s*đặt|tải\s*(app|ứng\s*dụng)|bấm\s*vào|truy\s*cập|link|kết\s*bạn\s*zalo|cung\s*cấp|đăng\s*nhập)",
        ],
        "advice": "Cơ quan Thuế và BHXH không gửi link hay yêu cầu cài ứng dụng qua Zalo/SMS để hoàn tiền. Chỉ dùng ứng dụng eTax Mobile / VssID tải từ kho chính thức.",
    },
]

# "KHÔNG cung cấp mã OTP cho bất kỳ ai" is the bank's own warning, not a request. A match is
# ignored when one of these words sits just before it (accented or not).
_NEGATION_BEFORE = re.compile(
    r"\b(không|khong|đừng|dung|chớ|ko|k|never|not|don't|dont)(\s+(bao\s*giờ|bao\s*gio|được|duoc|nên|nen|hề|he))?\s*$",
    re.IGNORECASE,
)


def _is_negated(text: str, start: int) -> bool:
    return bool(_NEGATION_BEFORE.search(text[max(0, start - 24) : start]))


URGENCY_CUES_RAW = (
    r"(ngay\s*lập\s*tức|ngay\s*hôm\s*nay|trong\s*(vòng\s*)?\d+\s*(phút|giờ|tiếng)|khẩn\s*cấp|thông\s*báo\s*khẩn|gấp\s*lắm|"
    r"không\s*được\s*nói\s*với\s*ai|giữ\s*bí\s*mật|hết\s*hạn\s*hôm\s*nay)"
)
URGENCY_CUES = re.compile(URGENCY_CUES_RAW, re.IGNORECASE)
URGENCY_CUES_ASCII = re.compile(_strip_vn_accents(URGENCY_CUES_RAW), re.IGNORECASE)

# Suffixes accepted for an address written without http:// (same list as the app's
# url_input.dart), so "TP.HCM" or "v.v" are not taken for links.
BARE_SUFFIXES = (
    "vn|com|net|org|info|biz|top|xyz|cc|icu|vip|click|online|site|live|shop|store|co|me|io|app|"
    "link|asia|pro|club|fun|buzz|sbs|cyou|bond|win|mobi|tk|ml|ga|cf|gq|tv|ly|gl|gd|to|us|page|dev|"
    "website|space|tech|rest|lol|cfd|work|today|life|world|group|cloud|email|support|help|news|"
    "games|best|bet|cam|loan|monster|quest|beauty|homes|mom|pics|uno|bar|lat|pw|su|kim|vin|city|"
    "zone|global|network|center|company|agency|digital|plus|run|ink|cn|ru|ws|ai|one|at|id"
)
URL_REGEX = re.compile(
    r"(?:https?://[^\s<>\"'()]+|(?<![@\w.\-/])(?:[a-z0-9-]+\.)+(?:"
    + BARE_SUFFIXES
    + r")\b(?![.\-]\w)(?::\d{2,5})?(?:/[^\s<>\"'()]*)?)",
    re.IGNORECASE,
)
# "hotro@vietcombank-hotro.com": the domain of an e-mail that is not a free mail provider.
EMAIL_REGEX = re.compile(r"(?<![\w.%+\-])[\w.%+\-]+@((?:[a-z0-9-]+\.)+[a-z]{2,24})\b", re.I)
MAIL_PROVIDERS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.com.vn",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "zoho.com",
        "aol.com",
        "gmx.com",
        "mail.com",
        "yandex.com",
        "qq.com",
        "163.com",
    }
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
    # Read links the way a phone opens them: drop invisible characters, map full-width dots,
    # undo "hxxps://abc[.]top" so a disguised link is still found.
    readable = refang(strip_invisible(text or "").translate(ODD_DOTS))
    for m in URL_REGEX.finditer(readable):
        raw_u = m.group(0).rstrip(".,;:!?)]}")
        full_u = raw_u if "://" in raw_u else f"https://{raw_u}"
        if full_u not in urls:
            urls.append(full_u)
    for m in EMAIL_REGEX.finditer(readable):
        domain = m.group(1).lower()
        full_u = f"https://{domain}/"
        if domain not in MAIL_PROVIDERS and full_u not in urls:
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


def assess_message_urls(urls: list[str], model=None) -> list[dict]:
    """Offline check of links found in a message: look-alike host, brand lure, free hosting, ML.

    Uses only the URL text (no network), so it is safe to run on every message.
    """
    results: list[dict] = []
    for raw in urls:
        try:
            # "https://evil.top\\@bank.vn" must be judged as evil.top, not dropped as unreadable.
            readable, notes = browser_view(raw)
            parsed = parse_url(readable)
        except (UrlError, NotAWebLink):
            continue
        trick = next((n for n in notes if n.level == "danger"), None)
        host = parsed.hostname
        brand = match_brand(host)
        strong = [s.title for s in inspect_url(parsed).signals if s.severity == "strong"]
        lure = lure_token_in_host(host)
        free_host = free_hosting_suffix(host)
        lookalike = url_findings(parsed.original)
        lookalike_danger = [f for f in lookalike if f.level == "danger"]
        lookalike_warning = [f for f in lookalike if f.level == "warning" and f.points >= 16]
        ml_alert = False
        if model is not None and not is_trusted_host(host):
            try:
                prediction = model.predict(parsed.original)
                ml_alert = bool(
                    prediction.get("alert") and not prediction.get("low_support")
                    if isinstance(prediction, dict)
                    else getattr(prediction, "alert", False)
                )
            except Exception:
                ml_alert = False
        if lure or strong or lookalike_danger or trick:
            level = "danger"
        elif free_host or ml_alert or lookalike_warning:
            level = "warning"
        else:
            level = "info"
        results.append(
            {
                "url": parsed.original,
                "hostname": host,
                "official_brand": brand.name if (brand and not brand.user_content) else None,
                "user_content_platform": brand.name if (brand and brand.user_content) else None,
                "lure_token": lure,
                "strong_signals": strong[:3],
                "free_hosting": free_host,
                "ml_alert": ml_alert,
                "lookalike": trick.title
                if trick
                else next((f.title for f in (*lookalike_danger, *lookalike_warning)), None),
                "level": level,
            }
        )
    return results


def analyze_scam_message(text: str, community_engine, model=None) -> dict:
    """Analyze a Vietnamese SMS/Zalo/chat message for psychological manipulation & scam entities."""
    cleaned = unicodedata.normalize("NFC", (text or "").strip())
    if not cleaned:
        raise ValueError("Hãy dán nội dung tin nhắn cần kiểm tra.")
    cleaned_ascii = _strip_vn_accents(cleaned)

    score = 8
    tactics: list[dict] = []
    primary_advice = "Luôn gọi điện thoại trực tiếp qua số đã lưu sẵn để xác minh trước khi chuyển tiền hoặc gửi mã OTP."

    for arch in SCAM_ARCHETYPES:
        matched_patterns = 0
        for pat in arch["patterns"]:
            match = re.search(pat, cleaned, flags=re.IGNORECASE | re.DOTALL)
            if match and _is_negated(cleaned, match.start()):
                match = None
            if not match:
                match = re.search(
                    _strip_vn_accents(pat),
                    cleaned_ascii,
                    flags=re.IGNORECASE | re.DOTALL,
                )
                if match and _is_negated(cleaned_ascii, match.start()):
                    match = None
            if not match:
                continue
            matched_patterns += 1
            if matched_patterns > 1:
                score += 14  # a second cue of the same story (e.g. "broken phone" + "send money")
                continue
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

    url_checks = assess_message_urls(entities["urls"], model)
    danger_links = [c for c in url_checks if c["level"] == "danger"]
    warning_links = [c for c in url_checks if c["level"] == "warning"]
    if danger_links:
        link = danger_links[0]
        score = max(score + 34, 72)
        why = link["lookalike"] or (
            f"chứa từ '{link['lure_token']}' nhưng không thuộc tổ chức chính thức"
            if link["lure_token"]
            else "; ".join(link["strong_signals"])
        )
        tactics.append(
            {
                "code": "lookalike_link",
                "title": "Đường link trong tin nhắn giả mạo tên miền tổ chức",
                "evidence": f"{link['hostname']}: {why}"[:140],
                "advice": "Không bấm link. Tự mở ứng dụng hoặc gõ địa chỉ chính thức của tổ chức để kiểm tra.",
            }
        )
    elif warning_links:
        link = warning_links[0]
        score += 14
        tactics.append(
            {
                "code": "risky_link",
                "title": "Đường link trong tin nhắn cần kiểm tra kỹ",
                "evidence": (
                    f"{link['hostname']}: {link['lookalike']}"
                    if link["lookalike"]
                    else f"{link['hostname']}: trang dựng trên dịch vụ web miễn phí ({link['free_hosting']})"
                    if link["free_hosting"]
                    else f"{link['hostname']}: mô hình học máy cảnh báo cấu trúc URL"
                )[:140],
                "advice": "Hãy kiểm tra link bằng chức năng Kiểm tra link của Lynveris trước khi mở.",
            }
        )
    if entities["urls"] and tactics:
        score += 12

    score = max(5, min(99, score))
    verdict = verdict_for_score(score)[0]
    if verdict == "high":
        verdict_title = "Cảnh báo: Tin nhắn có dấu hiệu lừa đảo cao!"
        voice_text = (
            f"Cảnh báo nguy hiểm! Tin nhắn này có dấu hiệu {tactics[0]['title'] if tactics else 'lừa đảo'}. "
            "Tuyệt đối không chuyển tiền, không bấm đường link và hãy gọi hỏi người thân ngay!"
        )
    elif verdict == "caution":
        verdict_title = "Cần thận trọng xác minh người gửi"
        voice_text = "Hãy thận trọng! Tin nhắn có nội dung nhạy cảm cần gọi điện xác minh trực tiếp với người gửi trước khi làm theo."
    else:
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
        "url_checks": url_checks,
        "advice": primary_advice,
        "voice_warning": voice_text,
    }
