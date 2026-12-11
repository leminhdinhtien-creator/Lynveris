"""Natural Vietnamese Spoken Warning Script Builder & Google Neural Vietnamese MP3 Synthesizer."""

import io
import re
from collections import OrderedDict

_TTS_AUDIO_CACHE: OrderedDict[str, bytes] = OrderedDict()
_MAX_CACHE_ITEMS = 64

_ACRONYM_REPLACEMENTS = [
    (r"https?://[^\s,;!]+", "đường dẫn này"),
    (r"\b(?:[a-z0-9-]+\.)+[a-z]{2,10}(?:/[^\s,;!]+)?\b", "trang web này"),
    (r"\bTP\.?\s*HCM\b", "Thành phố Hồ Chí Minh"),
    (r"\bĐH\b", "Đại học"),
    (r"\bMXH\b", "mạng xã hội"),
    (r"\bSTK\b", "số tài khoản"),
    (r"\bSĐT\b", "số điện thoại"),
    (r"\bCCCD\b", "căn cước công dân"),
    (r"\bCMND\b", "chứng minh nhân dân"),
    (r"\bVNeID\b", "ứng dụng định danh điện tử"),
    (r"\bSmart\s*OTP\b", "mã xác thực ngân hàng"),
    (r"\bOTP\b", "mã xác nhận một lần"),
    (r"\.apk\b", " tệp cài đặt lạ"),
    (r"\bAPK\b", "tệp cài đặt ứng dụng lạ"),
    (r"\bSandbox\b", "môi trường cô lập an toàn"),
    (r"\bPhishing\b", "lừa đảo giả mạo"),
    (r"\bMalware\b", "mã độc"),
    (r"\bSSL/TLS\b", "chứng chỉ bảo mật"),
    (r"\bHTTPS\b", "kết nối mã hóa"),
    (r"(\d{1,3})\s*/\s*100\b", r"\1 trên 100"),
    (r"(\d{1,2})\s*/\s*10\b", r"\1 trên 10"),
]


def sanitize_spoken_vietnamese(raw_text: str) -> str:
    """Strip raw URLs, domain spellings, and English tech acronyms so Vietnamese speech sounds 100% human."""
    text = (raw_text or "").strip()
    if not text:
        return "Chưa có nội dung cảnh báo."
    for pattern, repl in _ACRONYM_REPLACEMENTS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    # Remove noisy symbols/brackets that make TTS pause awkwardly
    text = re.sub(r"[()\[\]{}<>|•·#*_`~]+", ", ", text)
    text = re.sub(r"\s*,\s*,+", ", ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;-")
    return text[:420]


def build_natural_url_voice_warning(
    *,
    verdict: str,
    risk_score: int,
    sandbox: dict,
    community: dict,
    multi_intel: dict | None,
    verified_brand: dict | None = None,
    hosted_platform: str | None = None,
) -> str:
    """Create a warm, crystal-clear spoken Vietnamese message without reading ugly URL strings."""
    dom = (sandbox or {}).get("dom") or {}
    verified = verified_brand or dom.get("verified_official_brand")
    impersonated = dom.get("impersonated_brands") or []
    canary = (sandbox or {}).get("canary_probe") or {}
    cloaking = (sandbox or {}).get("cloaking") or {}
    mal_count = int(((multi_intel or {}).get("malicious_count")) or 0)
    comm_count = int((community or {}).get("approved_reports_count") or 0)

    if verdict == "high":
        specific_reasons: list[str] = []
        if impersonated:
            brand_clean = sanitize_spoken_vietnamese(impersonated[0].get("name", "tổ chức uy tín"))
            specific_reasons.append(f"đang giả mạo giao diện của {brand_clean}")
        if canary.get("suspicious"):
            specific_reasons.append("chấp nhận mật khẩu giả để đánh cắp thông tin đăng nhập")
        elif cloaking.get("detected"):
            specific_reasons.append("đánh tráo nội dung ẩn mình trên điện thoại")
        elif dom.get("has_apk_download"):
            specific_reasons.append("dụ tải phần mềm độc hại chiếm quyền điều khiển điện thoại")
        elif dom.get("has_otp_field") or dom.get("has_password_field"):
            specific_reasons.append("thu thập mật khẩu hoặc mã xác nhận ngân hàng")
        if comm_count > 0:
            specific_reasons.append(f"đã bị {comm_count} người dùng tố cáo lừa đảo")
        elif mal_count > 0:
            specific_reasons.append(f"đã bị {mal_count} hệ thống an ninh cảnh báo độc hại")

        reason_clause = (
            "Trang web này " + ", và ".join(specific_reasons[:2]) + ". "
            if specific_reasons
            else "Trang web này có nhiều dấu hiệu lừa đảo rất nguy hiểm. "
        )
        return (
            f"Cảnh báo khẩn cấp! Điểm rủi ro là {risk_score} trên 100. "
            f"{reason_clause}"
            "Cô chú và anh chị tuyệt đối không bấm tiếp, không nhập mật khẩu, không cung cấp mã xác nhận ngân hàng và không chuyển tiền!"
        )

    if verdict == "caution":
        return (
            f"Xin hãy thận trọng! Trang web này có điểm rủi ro {risk_score} trên 100 và chưa được xác thực chính chủ. "
            "Bạn không vội nhập mật khẩu hay chuyển khoản, hãy gọi điện hỏi người thân trước."
        )

    if verified:
        brand_spoken = sanitize_spoken_vietnamese(verified.get("name", "tổ chức chính thức"))
        return (
            f"Tên miền này thuộc danh mục chính thức của {brand_spoken}. "
            "Khi đăng nhập, bạn vẫn nhìn kỹ địa chỉ trên trình duyệt cho đúng."
        )

    if hosted_platform:
        platform_spoken = sanitize_spoken_vietnamese(hosted_platform)
        return (
            f"Trang này do người dùng tự tạo trên {platform_spoken}, không phải trang chính thức của tổ chức nào. "
            "Bạn không nhập mật khẩu hay mã xác nhận vào đây."
        )

    return (
        "Kết quả kiểm tra chưa phát hiện dấu hiệu lừa đảo. "
        "Tuy nhiên, bạn vẫn nên kiểm tra kỹ trước khi nhập thông tin cá nhân hoặc chuyển tiền."
    )


def synthesize_vietnamese_mp3(text: str) -> bytes:
    """Generate clear Vietnamese female speech MP3 via Google TTS with fast LRU caching."""
    from gtts import gTTS

    clean_text = sanitize_spoken_vietnamese(text)
    cached = _TTS_AUDIO_CACHE.get(clean_text)
    if cached is not None:
        _TTS_AUDIO_CACHE.move_to_end(clean_text)
        return cached

    buf = io.BytesIO()
    gTTS(text=clean_text, lang="vi", slow=False).write_to_fp(buf)
    mp3_bytes = buf.getvalue()
    if mp3_bytes:
        _TTS_AUDIO_CACHE[clean_text] = mp3_bytes
        if len(_TTS_AUDIO_CACHE) > _MAX_CACHE_ITEMS:
            _TTS_AUDIO_CACHE.popitem(last=False)
    return mp3_bytes
