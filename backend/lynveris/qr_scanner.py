"""QR Code / EMVCo NAPAS VietQR decoder and privacy-safe image preprocessing."""

import base64
import io
import json
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

DATA_V2 = json.loads(
    (Path(__file__).with_name("data") / "vn_brands_v2.json").read_text(encoding="utf-8")
)
BANK_BINS: dict[str, str] = DATA_V2["bank_bins"]


def sanitize_and_compress_image(
    raw_bytes: bytes, max_side: int = 1080, quality: int = 74
) -> tuple[str, tuple[int, int]]:
    """Strip EXIF metadata (GPS/device info), resize safely, and return base64 JPEG data URI."""
    if not raw_bytes or len(raw_bytes) > 10 * 1024 * 1024:
        raise ValueError("Ảnh tải lên không hợp lệ hoặc vượt quá 10 MB.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            rgb = img.convert("RGB")
            rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}", rgb.size
    except Exception as exc:
        raise ValueError("Tệp tải lên không phải hình ảnh hợp lệ (hỗ trợ PNG/JPG/WEBP).") from exc


def _parse_emv_tlv(payload: str) -> dict[str, str]:
    """Parse EMVCo Merchant-Presented QR Tag-Length-Value string."""
    idx = 0
    total = len(payload)
    tags: dict[str, str] = {}
    while idx + 4 <= total:
        tag = payload[idx : idx + 2]
        length_str = payload[idx + 2 : idx + 4]
        if not length_str.isdigit():
            break
        length = int(length_str)
        val_start = idx + 4
        val_end = val_start + length
        if val_end > total:
            break
        tags[tag] = payload[val_start:val_end]
        idx = val_end
    return tags


def _crc16_ccitt(data: bytes) -> str:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def parse_vietqr_emv(qr_text: str) -> dict | None:
    """Decode NAPAS 247 VietQR EMVCo string into bank BIN, bank name, account number, amount."""
    text = qr_text.strip()
    if not text.startswith("000201"):
        return None

    top = _parse_emv_tlv(text)
    if "38" not in top:
        return None

    crc_valid = False
    if "6304" in text and len(text) >= 8:
        declared_crc = text[-4:].upper()
        computed_crc = _crc16_ccitt(text[:-4].encode("utf-8"))
        crc_valid = declared_crc == computed_crc

    merchant_38 = _parse_emv_tlv(top["38"])
    aid = merchant_38.get("00", "")
    beneficiary_raw = merchant_38.get("01", "")
    beneficiary = _parse_emv_tlv(beneficiary_raw)
    bank_bin = beneficiary.get("00", "")
    account_number = beneficiary.get("01", "")
    service_code = merchant_38.get("02", "")

    if not bank_bin or not account_number:
        return None

    additional = _parse_emv_tlv(top.get("62", ""))
    transfer_note = additional.get("08") or additional.get("01")
    amount_raw = top.get("54")
    amount_vnd = None
    if amount_raw:
        try:
            amount_vnd = int(float(amount_raw))
        except ValueError:
            amount_vnd = None

    return {
        "type": "vietqr",
        "aid": aid,
        "bank_bin": bank_bin,
        "bank_name": BANK_BINS.get(bank_bin, f"Ngân hàng NAPAS ({bank_bin})"),
        "account_number": account_number,
        "account_holder": top.get("59"),
        "amount_vnd": amount_vnd,
        "currency": "VND" if top.get("53") == "704" else top.get("53"),
        "transfer_note": transfer_note,
        "service_code": service_code,
        "crc_valid": crc_valid,
    }


def decode_qr_codes_from_bytes(raw_bytes: bytes) -> list[dict]:
    """Detect and decode QR codes from an image (URL QR, VietQR transfer QR, or plain text)."""
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return []

    detector = cv2.QRCodeDetector()
    found_texts: list[str] = []

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    candidates = [
        img,
        gray,
        cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1],
    ]
    # Also try upscaling small QR screenshots and downscaling huge screenshots
    h, w = gray.shape[:2]
    if max(h, w) > 1400:
        scale = 1100.0 / max(h, w)
        candidates.append(cv2.resize(gray, (int(w * scale), int(h * scale))))
    elif max(h, w) < 420:
        candidates.append(cv2.resize(gray, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC))

    for frame in candidates:
        try:
            ok, decoded_info, _, _ = detector.detectAndDecodeMulti(frame)
            if ok and decoded_info:
                for item in decoded_info:
                    cleaned = (item or "").strip()
                    if cleaned and cleaned not in found_texts:
                        found_texts.append(cleaned)
            single, _, _ = detector.detectAndDecode(frame)
            if single and single.strip() and single.strip() not in found_texts:
                found_texts.append(single.strip())
        except cv2.error:
            continue
        if found_texts:
            break

    results: list[dict] = []
    for raw in found_texts:
        vietqr = parse_vietqr_emv(raw)
        if vietqr:
            results.append({"kind": "vietqr", "raw": raw, "vietqr": vietqr})
        elif re.match(r"^https?://", raw, flags=re.IGNORECASE):
            results.append({"kind": "url", "raw": raw, "url": raw})
        else:
            url_match = re.search(r"https?://[^\s<>\"']+", raw, flags=re.IGNORECASE)
            if url_match:
                results.append({"kind": "url", "raw": raw, "url": url_match.group(0)})
            else:
                results.append({"kind": "text", "raw": raw})
    return results
