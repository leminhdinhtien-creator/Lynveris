"""Live end-to-end check of the v2 verdict engine against a running backend.

Runs real Vietnamese official sites, look-alike patterns and scam messages through
/v2/analyze-url and /v2/analyze-message and prints a pass/fail table. Nothing is written to
the research database (v2 endpoints only); it is safe to run before a demo.

    .venv\\Scripts\\python.exe -X utf8 scripts\\eval_v2_live.py
    .venv\\Scripts\\python.exe -X utf8 scripts\\eval_v2_live.py --sandbox --base http://127.0.0.1:8000

Add a case by appending to URL_CASES / MESSAGE_CASES. Expectations:
    "no_signs"      verdict must be no_signs (official / ordinary sites and messages)
    "not_high"      anything but high (pages we cannot judge offline)
    "caution+"      caution or high
    "high"          verdict must be high
    "not_verified"  must not be presented as an official organisation (user-content hosts)
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

URL_CASES: list[tuple[str, str]] = [
    # Official banks, government, utilities: must never be flagged.
    ("https://vietcombank.com.vn/", "no_signs"),
    ("https://www.bidv.com.vn/", "no_signs"),
    ("https://www.mbbank.com.vn/", "no_signs"),
    ("https://techcombank.com/", "no_signs"),
    ("https://www.agribank.com.vn/", "no_signs"),
    ("https://www.vietinbank.vn/", "no_signs"),
    ("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html", "no_signs"),
    ("https://chinhphu.vn/", "no_signs"),
    ("https://www.evn.com.vn/", "no_signs"),
    ("https://www.hutech.edu.vn/", "no_signs"),
    # Large everyday sites.
    ("https://www.google.com/", "no_signs"),
    ("https://vnexpress.net/", "no_signs"),
    ("https://shopee.vn/", "no_signs"),
    ("https://tiki.vn/", "no_signs"),
    # User-content platforms: real domains, but anyone can publish there.
    ("https://docs.google.com/forms/d/e/1FAIpQLSf-example/viewform", "not_verified"),
    ("https://sites.google.com/view/example-page", "not_verified"),
    # Look-alike and lure hosts (may not resolve; the address alone must be enough).
    ("https://vietcombank-xacthuc.top/login", "high"),
    ("http://vcb-otp-xacminh.xyz/", "high"),
    ("https://mbbank-khoataikhoan.com/", "high"),
    ("https://vneid-capnhat.online/", "high"),
    # Google Safe Browsing test page (needs threat lookups enabled on the server).
    ("https://testsafebrowsing.appspot.com/s/phishing.html", "caution+"),
]

MESSAGE_CASES: list[tuple[str, str]] = [
    (
        "Mẹ ơi điện thoại con rớt nước hư rồi, mẹ chuyển gấp 5 triệu vào STK 109876543210 nha!",
        "high",
    ),
    (
        "Tai khoan cua quy khach da bi khoa, vui long cung cap ma OTP de mo khoa trong 30 phut",
        "high",
    ),
    ("Chuc mung ban da trung thuong xe SH, nop phi 2 trieu de nhan giai qua so 0912345678", "high"),
    (
        "EVN: hóa đơn tiền điện quá hạn, sẽ cắt điện trong 2 giờ. Chuyển khoản ngay vào STK 0123456789",
        "high",
    ),
    (
        "Bạn ơi gửi giúp mình cái mã 6 số vừa nhắn về máy bạn với, mình đăng nhập Zalo bị lỗi",
        "high",
    ),
    (
        "Hồ sơ vay 50 triệu đã duyệt, vui lòng đóng phí bảo hiểm khoản vay 1,5 triệu để giải ngân",
        "caution+",
    ),
    (
        "VCB: Ma OTP cua Quy khach la 123456. Tuyet doi KHONG cung cap ma nay cho bat ky ai.",
        "no_signs",
    ),
    ("Shopee: Đơn hàng 2412ABC đã được giao thành công. Cảm ơn bạn đã mua sắm!", "no_signs"),
    ("Tối nay con về ăn cơm nhé mẹ, con mua bánh mì rồi.", "no_signs"),
]

_ORDER = {"insufficient": 0, "no_signs": 0, "caution": 1, "high": 2}


def _passes(expected: str, body: dict) -> bool:
    verdict = body.get("verdict", "")
    if expected == "no_signs":
        return verdict == "no_signs"
    if expected == "not_high":
        return verdict != "high"
    if expected == "caution+":
        return _ORDER.get(verdict, 0) >= 1
    if expected == "high":
        return verdict == "high"
    if expected == "not_verified":
        return not body.get("verified_brand") and verdict != "high"
    raise ValueError(expected)


def _post(client: httpx.Client, path: str, payload: dict) -> dict:
    for _ in range(4):
        response = client.post(path, json=payload)
        if response.status_code == 429:
            time.sleep(int(response.headers.get("Retry-After", "20")))
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"{path}: still rate limited")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--sandbox", action="store_true", help="also open pages in the sandbox")
    parser.add_argument("--no-intel", action="store_true", help="skip third-party lookups")
    parser.add_argument("--report", type=Path, help="write a JSON report to this path")
    args = parser.parse_args()

    rows: list[dict] = []
    timeout = 120 if args.sandbox else 45
    with httpx.Client(base_url=args.base, timeout=timeout) as client:
        for url, expected in URL_CASES:
            started = time.monotonic()
            try:
                body = _post(
                    client,
                    "/v2/analyze-url",
                    {
                        "url": url,
                        "enable_sandbox": args.sandbox,
                        "use_threat_intelligence": not args.no_intel,
                    },
                )
            except Exception as exc:  # report and keep going
                body = {"verdict": "error", "verdict_title": str(exc)[:80]}
            rows.append(
                {
                    "kind": "url",
                    "input": url,
                    "expected": expected,
                    "verdict": body.get("verdict"),
                    "score": body.get("risk_score"),
                    "title": body.get("verdict_title"),
                    "passed": body.get("verdict") != "error" and _passes(expected, body),
                    "seconds": round(time.monotonic() - started, 1),
                }
            )
        for text, expected in MESSAGE_CASES:
            body = _post(client, "/v2/analyze-message", {"message": text})
            rows.append(
                {
                    "kind": "message",
                    "input": text,
                    "expected": expected,
                    "verdict": body.get("verdict"),
                    "score": body.get("risk_score"),
                    "title": body.get("verdict_title"),
                    "passed": _passes(expected, body),
                    "seconds": 0,
                }
            )

    failed = [r for r in rows if not r["passed"]]
    for r in rows:
        mark = "OK  " if r["passed"] else "FAIL"
        print(
            f"{mark} {r['kind']:<7} {str(r['verdict']):<12} {str(r['score']):>3}  "
            f"exp={r['expected']:<12} {r['input'][:64]}"
        )
    print(f"\n{len(rows) - len(failed)}/{len(rows)} passed")
    if args.report:
        args.report.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
