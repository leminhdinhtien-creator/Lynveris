"""Tests for Lynveris 2.0: DOM Brand Impersonation, Redirect Verification, VietQR, Community & Admin."""

import io
import secrets

from fastapi.testclient import TestClient
from PIL import Image

from lynveris.ai_analyzer import synthesize_deep_url_verdict
from lynveris.api import create_app
from lynveris.config import Settings
from lynveris.infra_inspector import (
    SsrfBlockedError,
    is_public_ip,
    resolve_public_ips,
)
from lynveris.qr_scanner import _crc16_ccitt, parse_vietqr_emv
from lynveris.sandbox import (
    analyze_dom_and_brands,
    detect_mobile_cloaking,
    evaluate_canary_reaction,
    read_only_browser_route,
)


def make_v2_app(tmp_path):
    return create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path}/v2.db",
            community_database_url=f"sqlite:///{tmp_path}/v2_comm.db",
            model_directory="",
            google_api_key="",
            admin_passcode="test-admin-pass",
            sandbox_enabled=False,
            seed_demo_reports=True,
        )
    )


def _build_sample_vietqr(bank_bin: str, account_no: str, amount: str = "500000") -> str:
    def tlv(tag: str, val: str) -> str:
        return f"{tag}{len(val):02d}{val}"

    ben = tlv("00", bank_bin) + tlv("01", account_no)
    tag38 = tlv("00", "A000000727") + tlv("01", ben) + tlv("02", "QRIBFTTA")
    body = (
        tlv("00", "01")
        + tlv("01", "12")
        + tlv("38", tag38)
        + tlv("53", "704")
        + tlv("54", amount)
        + tlv("58", "VN")
        + tlv("59", "NGUYEN VAN BAO")
        + tlv("62", tlv("08", "Coc phong tro"))
        + "6304"
    )
    return body + _crc16_ccitt(body.encode("utf-8"))


def test_vietqr_emv_parser_extracts_vietinbank_and_crc():
    raw_qr = _build_sample_vietqr("970415", "109876543210", "14800000")
    parsed = parse_vietqr_emv(raw_qr)
    assert parsed is not None
    assert parsed["bank_bin"] == "970415"
    assert parsed["bank_name"] == "VietinBank"
    assert parsed["account_number"] == "109876543210"
    assert parsed["amount_vnd"] == 14800000
    assert parsed["transfer_note"] == "Coc phong tro"
    assert parsed["crc_valid"] is True


async def test_ssrf_guard_blocks_loopback_and_private_ranges():
    assert is_public_ip("8.8.8.8") is True
    assert is_public_ip("127.0.0.1") is False
    assert is_public_ip("192.168.1.10") is False
    assert is_public_ip("169.254.169.254") is False

    for blocked in ("127.0.0.1", "10.0.0.5", "localhost", "printer.local"):
        try:
            await resolve_public_ips(blocked)
            raise AssertionError(f"Expected SSRF block for {blocked}")
        except SsrfBlockedError:
            pass


async def test_hutech_redirect_verified_vs_impersonation_caught():
    # Case 1: Redirect from an arbitrary URL to official https://www.hutech.edu.vn/
    official_html = """
    <html>
      <head><title>HUTECH - Đại học Công nghệ TP.HCM</title></head>
      <body><h1>Cổng thông tin tuyển sinh Sinh viên HUTECH</h1></body>
    </html>
    """
    dom_ok = analyze_dom_and_brands(official_html, "https://www.hutech.edu.vn/tuyen-sinh")
    assert dom_ok["verified_official_brand"] is not None
    assert "HUTECH" in dom_ok["verified_official_brand"]["name"]
    assert dom_ok["impersonated_brands"] == []

    verdict_ok = await synthesize_deep_url_verdict(
        initial_url_info={"original": "https://bit.ly/tuyensinh-2026", "hostname": "bit.ly"},
        final_url_info={
            "original": "https://www.hutech.edu.vn/tuyen-sinh",
            "hostname": "www.hutech.edu.vn",
        },
        url_signals=[],
        sandbox={
            "status": "captured",
            "redirect_count": 2,
            "domain_changed": True,
            "initial_domain": "bit.ly",
            "final_domain": "hutech.edu.vn",
            "dom": dom_ok,
        },
        tls_info={"status": "valid", "valid": True, "detail": "Hợp lệ"},
        domain_info={
            "status": "vn_verified_namespace",
            "is_vn_gov_or_edu": True,
            "suffix": "edu.vn",
            "age_days": 3650,
        },
        threat_initial={"status": "not_found"},
        threat_final={"status": "not_found"},
        model_initial={"status": "unavailable", "alert": False},
        model_final={"status": "unavailable", "alert": False},
        community_initial={"approved_reports_count": 0, "pending_reports_count": 0},
        community_final={"approved_reports_count": 0, "pending_reports_count": 0},
    )
    assert verdict_ok["verdict"] == "no_signs"
    assert verdict_ok["risk_score"] <= 15
    assert "HUTECH" in verdict_ok["verdict_title"]

    # Case 2: Zero-day phishing page impersonating HUTECH on a newly registered .top domain with password + OTP
    phish_html = """
    <html>
      <head><title>Cổng thông tin đào tạo HUTECH - Xác minh học bổng</title></head>
      <body>
        <h1>Sinh viên HUTECH đăng nhập nhận học bổng trong 24 giờ</h1>
        <form action="https://api.telegram.org/bot12345/sendMessage" method="post">
          <input type="text" name="mssv" />
          <input type="password" name="password" />
          <input type="text" name="otp" placeholder="Nhập mã xác thực OTP" />
        </form>
      </body>
    </html>
    """
    dom_bad = analyze_dom_and_brands(phish_html, "https://hutech-daotao-sv.top/login")
    assert dom_bad["verified_official_brand"] is None
    assert len(dom_bad["impersonated_brands"]) >= 1
    assert dom_bad["has_password_field"] is True
    assert dom_bad["has_otp_field"] is True
    assert dom_bad["telegram_bot_exfiltration"] is True

    verdict_bad = await synthesize_deep_url_verdict(
        initial_url_info={
            "original": "https://hutech-daotao-sv.top/login",
            "hostname": "hutech-daotao-sv.top",
        },
        final_url_info={
            "original": "https://hutech-daotao-sv.top/login",
            "hostname": "hutech-daotao-sv.top",
        },
        url_signals=[],
        sandbox={
            "status": "captured",
            "redirect_count": 0,
            "domain_changed": False,
            "initial_domain": "hutech-daotao-sv.top",
            "final_domain": "hutech-daotao-sv.top",
            "dom": dom_bad,
        },
        tls_info={"status": "valid", "valid": True, "detail": "DV Let's Encrypt"},
        domain_info={
            "status": "ok",
            "is_vn_gov_or_edu": False,
            "is_high_risk_tld": True,
            "suffix": "top",
            "age_days": 3,
        },
        threat_initial={"status": "not_found"},
        threat_final=None,
        model_initial={"status": "unavailable", "alert": False},
        model_final=None,
        community_initial={"approved_reports_count": 0, "pending_reports_count": 0},
        community_final=None,
    )
    assert verdict_bad["verdict"] == "high"
    assert verdict_bad["risk_score"] >= 90


def test_community_report_submission_moderation_and_lookup_flow(tmp_path):
    token = secrets.token_hex(24)
    img_buf = io.BytesIO()
    Image.new("RGB", (320, 240), color=(25, 60, 120)).save(img_buf, format="PNG")
    img_bytes = img_buf.getvalue()

    with TestClient(make_v2_app(tmp_path)) as client:
        assert client.get("/admin").status_code == 200
        caps = client.get("/v2/capabilities")
        assert caps.status_code == 200
        assert caps.json()["supported_banks"] >= 35

        # Submit a new scam bank account report from Flutter mobile user
        submit = client.post(
            "/v2/reports",
            data={
                "target_type": "bank",
                "target_value": "999888777666",
                "bank_bin": "970422",
                "account_holder": "LE VAN LUA",
                "scam_category": "Lừa chuyển khoản / Sai nội dung CK",
                "loss_amount_vnd": "5500000",
                "title": "Lừa chuyển tiền mua laptop cũ sinh viên trên chợ đồ cũ",
                "description": (
                    "Đối tượng yêu cầu chuyển khoản cọc 5.500.000đ vào tài khoản MB Bank 999888777666 "
                    "kèm số CCCD 079204001234 và email victim@gmail.com rồi khóa máy."
                ),
                "reporter_alias": "Minh Tiến",
                "deletion_token": token,
            },
            files={"evidence": ("bill.png", img_bytes, "image/png")},
        )
        assert submit.status_code == 200
        created = submit.json()["report"]
        report_id = created["id"]
        assert created["status"] == "pending"
        # Verify automatic PII masking of accidental reporter CCCD & email!
        assert "079204001234" not in created["description"]
        assert "victim@gmail.com" not in created["description"]
        assert "[CCCD-ẩn]" in created["description"]

        # Before approval: lookup shows caution ("pending report")
        pre_lk = client.post("/v2/lookup", json={"target_type": "bank", "query": "9998-8877-7666"})
        assert pre_lk.status_code == 200
        assert pre_lk.json()["risk_level"] == "caution"
        assert pre_lk.json()["pending_reports_count"] == 1

        # Reporter can track their own submitted report
        mine = client.get("/v2/reports/mine", headers={"X-Deletion-Token": token})
        assert mine.status_code == 200
        assert mine.json()["items"][0]["id"] == report_id

        # Wrong admin passcode rejected
        bad_mod = client.post(
            f"/admin/api/reports/{report_id}/moderate",
            headers={"X-Admin-Passcode": "wrong"},
            json={"action": "approved"},
        )
        assert bad_mod.status_code == 401

        # Admin approves report
        ok_mod = client.post(
            f"/admin/api/reports/{report_id}/moderate",
            headers={"X-Admin-Passcode": "test-admin-pass"},
            json={"action": "approved", "reviewer_note": "Đã đối chiếu bill chuyển khoản."},
        )
        assert ok_mod.status_code == 200
        assert ok_mod.json()["status"] == "approved"

        # After approval: lookup immediately triggers RED ALERT (high risk)!
        post_lk = client.post("/v2/lookup", json={"target_type": "bank", "query": "999888777666"})
        assert post_lk.status_code == 200
        assert post_lk.json()["risk_level"] == "high"
        assert post_lk.json()["approved_reports_count"] == 1
        assert post_lk.json()["reports"][0]["bank_name"] == "MB Bank"


def test_canary_credential_probe_and_mobile_anti_cloaking():
    # 1. Phishing site accepts fake canary password and transitions to OTP screen
    otp_step_html = "<html><body><h2>Xác thực giao dịch</h2><input name='otp' placeholder='Nhập mã Smart OTP' /></body></html>"
    canary_otp = evaluate_canary_reaction(
        after_html=otp_step_html,
        after_url="https://vcb-check.top/otp",
        exfil_hosts=[],
        telegram_caught=False,
    )
    assert canary_otp["suspicious"] is True
    assert canary_otp["status"] == "fake_login_accepted"

    # 2. Phishing site exfiltrates canary password to Telegram Bot API
    canary_tg = evaluate_canary_reaction(
        after_html="<html><body>Sai mật khẩu</body></html>",
        after_url="https://vcb-check.top/login",
        exfil_hosts=[],
        telegram_caught=True,
    )
    assert canary_tg["suspicious"] is True
    assert canary_tg["status"] == "exfiltration_caught"

    # 3. Legitimate login rejects wrong password normally
    legit_reject = evaluate_canary_reaction(
        after_html="<html><body><p>Tài khoản hoặc mật khẩu không đúng</p><input type='password'/></body></html>",
        after_url="https://portal-test.com/login",
        exfil_hosts=[],
        telegram_caught=False,
    )
    assert legit_reject["suspicious"] is False

    # 4. Mobile-only cloaking: Desktop receives benign blog, Mobile Android receives APK/OTP lure
    benign_desktop = (
        "<html><body><h1>Blog ẩm thực cuối tuần</h1><p>"
        + ("Món ngon gia đình. " * 45)
        + "</p></body></html>"
    )
    mobile_phish_dom = analyze_dom_and_brands(
        "<html><body><h1>Cập nhật VNeID mức 2</h1><a href='https://evil.top/vneid.apk'>Tải APK</a></body></html>",
        "https://evil-cloak.top/vneid",
    )
    cloak = detect_mobile_cloaking(
        desktop_html=benign_desktop,
        desktop_final_url="https://evil-cloak.top/vneid",
        mobile_dom=mobile_phish_dom,
        mobile_final_url="https://evil-cloak.top/vneid",
    )
    assert cloak["detected"] is True


def test_scam_message_psychology_and_family_guardian_sos_flow(tmp_path):
    with TestClient(make_v2_app(tmp_path)) as client:
        # 1. Mother & Son join the same Family Room GD-2026
        j_mom = client.post(
            "/v2/family/join",
            json={
                "family_code": "gd-7kq2m-x9tpa",
                "member_name": "Mẹ Lan",
                "member_role": "protected",
                "deletion_token": "mom-device-token-1234567890",
            },
        )
        assert j_mom.status_code == 200
        assert j_mom.json()["family_code"] == "GD-7KQ2M-X9TPA"

        j_son = client.post(
            "/v2/family/join",
            json={
                "family_code": "GD-7KQ2M-X9TPA",
                "member_name": "Minh Tiến (Con)",
                "member_role": "guardian",
                "deletion_token": "son-device-token-0987654321",
            },
        )
        assert j_son.status_code == 200
        assert len(j_son.json()["members"]) == 2

        # 2. Mother checks a linkless scam SMS impersonating her child + seeded scam VietinBank STK!
        msg_res = client.post(
            "/v2/analyze-message",
            json={
                "message": (
                    "Mẹ ơi điện thoại con rớt nước hư rồi không gọi được, mẹ chuyển gấp 5 triệu "
                    "vào STK VietinBank 109876543210 giúp con trong vòng 15 phút nha!"
                ),
                "family_code": "GD-7KQ2M-X9TPA",
                "member_name": "Mẹ Lan",
            },
        )
        assert msg_res.status_code == 200
        m_data = msg_res.json()
        assert m_data["verdict"] == "high"
        assert m_data["risk_score"] >= 90
        assert m_data["family_alert_sent"] is True
        assert "109876543210" in m_data["extracted_entities"]["bank_accounts"]
        assert "Cảnh báo nguy hiểm" in m_data["voice_warning"]

        # 3. Son's phone immediately sees the unread SOS alert in Family Dashboard!
        dash = client.get("/v2/family/GD-7KQ2M-X9TPA/dashboard")
        assert dash.status_code == 200
        d_json = dash.json()
        assert d_json["unread_alerts"] == 1
        alert_id = d_json["alerts"][0]["id"]
        assert d_json["alerts"][0]["member_name"] == "Mẹ Lan"

        # 4. Son calls Mother and acknowledges the SOS alert
        ack = client.post(f"/v2/family/GD-7KQ2M-X9TPA/ack/{alert_id}")
        assert ack.status_code == 200
        dash2 = client.get("/v2/family/GD-7KQ2M-X9TPA/dashboard").json()
        assert dash2["unread_alerts"] == 0

        # 5. Unaccented GSM-7 carrier SMS ("khong dau") is also detected accurately
        sms_ascii = client.post(
            "/v2/analyze-message",
            json={
                "message": (
                    "Thong bao khan tu Cong an phuong: Yeu cau cap nhat VNeID muc 2 ngay hom nay "
                    "hoac lien he 0912345678, so tai khoan 19038889999"
                )
            },
        )
        assert sms_ascii.status_code == 200
        ascii_data = sms_ascii.json()
        assert ascii_data["verdict"] == "high"
        assert ascii_data["risk_score"] >= 75
        assert "19038889999" in ascii_data["extracted_entities"]["bank_accounts"]
        assert "0912345678" in ascii_data["extracted_entities"]["phones"]


def test_natural_voice_script_and_dom_business_contacts():
    from lynveris.voice_tts import build_natural_url_voice_warning, sanitize_spoken_vietnamese

    # Raw URLs and English tech acronyms are stripped/translated into natural spoken Vietnamese
    cleaned = sanitize_spoken_vietnamese(
        "Cảnh báo https://testsafebrowsing.appspot.com/s/phishing.html đòi mã OTP và tải file APK!"
    )
    assert "appspot.com" not in cleaned
    assert "https://" not in cleaned
    assert "mã xác nhận" in cleaned
    assert "tệp cài đặt" in cleaned

    voice_high = build_natural_url_voice_warning(
        verdict="high",
        risk_score=99,
        sandbox={"dom": {"has_otp_field": True}},
        community={"approved_reports_count": 3},
        multi_intel={"malicious_count": 2},
    )
    assert "99 trên 100" in voice_high
    assert "mã xác nhận ngân hàng" in voice_high

    # DOM extracts Vietnamese Enterprise Tax ID (MST), same-domain contact email, hotline, and policy
    dom = analyze_dom_and_brands(
        """<html><head><title>Công ty An Ninh Mạng</title></head><body>
        <p>Mã số thuế: 0317045919 · Địa chỉ TP.HCM</p>
        <p>Liên hệ: info@example.vn · Hotline: 028 5445 7777</p>
        <a href="/privacy">Chính sách bảo mật</a>
        </body></html>""",
        "https://example.vn/",
    )
    contacts = dom["contacts"]
    assert contacts["tax_id"] == "0317045919"
    assert "info@example.vn" in contacts["emails"]
    assert contacts["has_same_domain_email"] is True
    assert contacts["has_privacy_or_terms"] is True


class _FakeRoute:
    def __init__(self, url, method="GET"):
        self.request = type("Req", (), {"url": url, "method": method})()
        self.outcome = None

    def abort(self):
        self.outcome = "abort"

    def continue_(self):
        self.outcome = "continue"


def is_safe_browser_url(url: str) -> bool:
    route = _FakeRoute(url)
    read_only_browser_route()(route)
    return route.outcome == "continue"


def test_browser_guard_blocks_internal_targets_for_every_sandbox_request():
    for blocked in (
        "http://127.0.0.1:8000/admin/api/reports",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://2130706433/",
        "http://localhost:8000/",
        "http://printer.local/",
        "file:///C:/Windows/win.ini",
    ):
        assert is_safe_browser_url(blocked) is False, blocked
    assert is_safe_browser_url("https://8.8.8.8/") is True
    assert is_safe_browser_url("data:text/html,hi") is True


def test_admin_portal_is_disabled_without_configured_passcode(tmp_path):
    app = create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path}/v2.db",
            community_database_url=f"sqlite:///{tmp_path}/v2_comm.db",
            sandbox_enabled=False,
        )
    )
    with TestClient(app) as client:
        res = client.get("/admin/api/reports", headers={"X-Admin-Passcode": "lynveris2026"})
        assert res.status_code == 503
        # Demo reports are opt-in, so a default install shows no fabricated reports.
        assert client.get("/v2/reports").json()["items"] == []


def test_family_room_rejects_short_guessable_codes(tmp_path):
    with TestClient(make_v2_app(tmp_path)) as client:
        weak = client.post(
            "/v2/family/join",
            json={"family_code": "GD-8899", "member_name": "Mẹ Lan", "member_role": "protected"},
        )
        assert weak.status_code == 422
        assert client.get("/v2/family/GD-8899/dashboard").status_code == 422
