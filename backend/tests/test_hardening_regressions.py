"""Regression tests for the verdict engine hardening (offline, no network).

Each test pins a bug that was seen on real links or messages:
- official bank / government sites rated "high risk" when the sandbox is off;
- user-content platforms (docs.google.com, forms.gle) shown as a verified organisation;
- DNS blocklist errors and refusals counted as "clean";
- genuine bank OTP SMS flagged, prize "nộp phí" scams missed;
- a scam message around a link raising the score without changing the verdict.
"""

import pytest
from fastapi.testclient import TestClient

from lynveris.ai_analyzer import synthesize_deep_url_verdict
from lynveris.api import create_app
from lynveris.brand_registry import (
    free_hosting_suffix,
    is_trusted_host,
    lure_token_in_host,
    match_brand,
    official_brand_for_host,
)
from lynveris.community_db import community_engine, init_community_db
from lynveris.config import Settings
from lynveris.message_analyzer import analyze_scam_message
from lynveris.multi_intel import _check_domain_dnsbl, _dnsbl_status, run_multi_source_intel
from lynveris.scoring import verdict_for_score
from lynveris.urls import inspect_url, parse_url
from lynveris.v2_router import _url_info_dict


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
            seed_demo_reports=False,
        )
    )


# --------------------------------------------------------------------------- brand registry


@pytest.mark.parametrize(
    ("host", "brand"),
    [
        ("vietcombank.com.vn", "Vietcombank"),
        ("portal.vietcombank.com.vn", "Vietcombank"),
        ("online.mbbank.com.vn", "MB Bank"),
        ("dichvucong.gov.vn", None),  # public sector: trusted, but not a named brand entry
        ("evnhcmc.vn", "EVN"),
        ("www.google.com", "Google"),
    ],
)
def test_official_hosts_are_recognised_without_the_sandbox(host, brand):
    assert is_trusted_host(host)
    if brand:
        found = official_brand_for_host(host)
        assert found is not None and brand.lower() in found["name"].lower()


@pytest.mark.parametrize(
    "host",
    [
        "vietcombank.com.vn.secure-login.top",
        "vietcombank-xacthuc.top",
        "vietcornbank.com.vn",
        "mbbank-khoataikhoan.com",
    ],
)
def test_lookalike_hosts_are_not_official(host):
    assert official_brand_for_host(host) is None
    assert not is_trusted_host(host)


@pytest.mark.parametrize("host", ["docs.google.com", "forms.gle", "sites.google.com", "t.me"])
def test_user_content_platforms_are_never_verified(host):
    platform = match_brand(host)
    assert platform is not None and platform.user_content
    assert official_brand_for_host(host) is None


def test_lure_tokens_only_count_on_untrusted_hosts():
    assert lure_token_in_host("vietcombank-xacthuc.top") == "vietcombank"
    assert lure_token_in_host("otp-nhanqua.xyz") == "otp"
    assert lure_token_in_host("vietcombank.com.vn") is None
    assert lure_token_in_host("evn.com.vn") is None
    # substrings inside ordinary words must not match
    assert lure_token_in_host("development.example.com") is None
    assert free_hosting_suffix("vcb-hotro.web.app") == "web.app"
    assert free_hosting_suffix("vietcombank.com.vn") is None


def test_verdict_thresholds_are_shared():
    assert verdict_for_score(70)[0] == "high"
    assert verdict_for_score(69)[0] == "caution"
    assert verdict_for_score(38)[0] == "caution"
    assert verdict_for_score(37)[0] == "no_signs"


# --------------------------------------------------------------------------- verdict engine


def _url_info(url: str) -> dict:
    return _url_info_dict(parse_url(url))


async def _verdict_without_sandbox(url: str, *, ml_alert: bool = False, multi_intel=None) -> dict:
    """Run the engine the way /v2/analyze-url does when the sandbox is switched off."""
    parsed = parse_url(url)
    signals = [s.model_dump() for s in inspect_url(parsed).signals]
    model = {"status": "ready", "alert": ml_alert, "score": 0.9 if ml_alert else 0.1}
    return await synthesize_deep_url_verdict(
        initial_url_info=_url_info(url),
        final_url_info=_url_info(url),  # the router passes the same URL when nothing redirected
        url_signals=signals,
        sandbox={"status": "disabled", "redirect_count": 0, "dom": {}},
        tls_info={"status": "skipped"},
        domain_info={"status": "skipped"},
        threat_initial={"status": "not_found"},
        threat_final=None,
        model_initial=model,
        model_final=None,
        community_initial={"approved_reports_count": 0, "pending_reports_count": 0},
        community_final=None,
        multi_intel=multi_intel,
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://vietcombank.com.vn/",
        "https://www.mbbank.com.vn/",
        "https://techcombank.com/",
        "https://www.agribank.com.vn/vn/ngan-hang-so",
        "https://dichvucong.gov.vn/p/home/dvc-trang-chu.html",
        "https://www.evnhcmc.vn/",
    ],
)
async def test_official_sites_are_not_flagged_when_the_sandbox_is_off(url):
    # The ML model is lexical and can fire on long official URLs; identity must win.
    result = await _verdict_without_sandbox(url, ml_alert=True)
    assert result["verdict"] == "no_signs", result["reasons"]
    assert result["risk_score"] <= 15
    assert not [r for r in result["reasons"] if r["level"] == "danger"]


@pytest.mark.parametrize(
    "url",
    [
        "https://vietcombank-xacthuc.top/login",
        "http://vcb-otp-xacminh.xyz/",
        "https://mbbank-khoataikhoan.com/",
    ],
)
async def test_lookalike_bank_hosts_are_high_risk_without_the_sandbox(url):
    result = await _verdict_without_sandbox(url)
    assert result["verdict"] == "high", result["reasons"]


async def test_brand_word_only_in_path_is_a_warning_not_a_verdict():
    result = await _verdict_without_sandbox("https://blog.example.org/huong-dan-dung-vietcombank")
    assert result["verdict"] == "no_signs" or result["risk_score"] < 70
    assert not [r for r in result["reasons"] if r["level"] == "danger"]


async def test_google_forms_page_is_not_presented_as_google():
    result = await _verdict_without_sandbox("https://docs.google.com/forms/d/e/abc/viewform")
    assert result["verified_brand"] is None
    assert result["hosted_platform"] == "Google"
    assert "chính thức" not in result["verdict_title"]
    assert any("người dùng tự tạo" in r["title"] for r in result["reasons"])


async def test_open_redirect_on_official_domain_is_not_verified_without_sandbox():
    result = await _verdict_without_sandbox(
        "https://www.google.com/url?q=https://vietcombank-xacthuc.top/login"
    )
    assert result["verified_brand"] is None


async def test_explanation_does_not_claim_a_sandbox_visit_that_did_not_happen():
    result = await _verdict_without_sandbox("https://example.org/")
    text = " ".join([result["ai_explanation"], *result["ai_bullets"]])
    assert "Sandbox đã truy cập" not in text
    assert "nguồn sạch" not in text


async def test_score_cap_ignores_internal_and_unavailable_sources():
    intel = {
        "malicious_count": 0,
        "external_checked_count": 2,
        "external_clean_count": 2,
        "unavailable_count": 8,
        "sources": [],
    }
    result = await _verdict_without_sandbox("https://vcb-otp-xacminh.xyz/", multi_intel=intel)
    assert result["verdict"] == "high"


# --------------------------------------------------------------------------- multi-source intel


class _RaisingResolver:
    async def resolve(self, *_args, **_kwargs):
        raise TimeoutError("dns timeout")


class _FixedResolver:
    def __init__(self, codes):
        self.codes = codes

    async def resolve(self, *_args, **_kwargs):
        return self.codes


async def test_dnsbl_error_is_unavailable_not_clean():
    res = await _check_domain_dnsbl(_RaisingResolver(), "example.org", "Spamhaus DBL", "z", "c")
    assert res["status"] == "unavailable"


async def test_dnsbl_refusal_code_is_unavailable_not_clean():
    res = await _check_domain_dnsbl(
        _FixedResolver(["127.255.255.254"]), "example.org", "Spamhaus DBL", "z", "c"
    )
    assert res["status"] == "unavailable"


async def test_dnsbl_phishing_listing_is_malicious():
    res = await _check_domain_dnsbl(
        _FixedResolver(["127.0.1.4"]), "bad.example", "Spamhaus DBL", "dbl.spamhaus.org", "c"
    )
    assert res["status"] == "malicious"


@pytest.mark.parametrize(
    ("zone", "codes", "expected"),
    [
        ("dbl.spamhaus.org", ["127.0.1.2"], "suspicious"),  # spam domain, not phishing
        ("dbl.spamhaus.org", ["127.0.1.104"], "suspicious"),  # abused legitimate site
        ("dbl.spamhaus.org", ["127.0.1.5"], "malicious"),
        ("multi.surbl.org", ["127.0.0.8"], "malicious"),  # PH bit
        ("multi.surbl.org", ["127.0.0.24"], "malicious"),  # PH + MW
        ("multi.surbl.org", ["127.0.0.64"], "suspicious"),  # ABUSE
        ("multi.uribl.com", ["127.0.0.2"], "suspicious"),  # black = spam
        ("multi.uribl.com", ["127.0.0.8"], "info"),  # red: hcmus.edu.vn false alarm
        ("multi.uribl.com", ["127.0.0.4"], "info"),  # grey
        ("multi.uribl.com", ["127.0.0.1"], "unavailable"),  # refused
        ("multi.uribl.com", [], "clean"),
    ],
)
def test_dnsbl_codes_follow_list_documentation(zone, codes, expected):
    assert _dnsbl_status(zone, codes)[0] == expected


async def test_offline_intel_counts_no_external_sources():
    result = await run_multi_source_intel(
        final_url="https://example.org/",
        hostname="example.org",
        registered_domain="example.org",
        threat_result={"status": "skipped"},
        model_result={"status": "ready", "alert": False, "score": 0.1},
        community_result={"approved_reports_count": 0},
        network_enabled=False,
    )
    assert result["external_checked_count"] == 0
    assert result["external_clean_count"] == 0
    kinds = {s["name"]: s["kind"] for s in result["sources"]}
    assert kinds.get("Lynveris ML (Boosting)") == "internal"


# --------------------------------------------------------------------------- messages

MESSAGE_CASES = [
    (
        "Mẹ ơi điện thoại con rớt nước hư rồi, mẹ chuyển gấp 5 triệu vào STK 109876543210 giúp con nha!",
        "high",
    ),
    (
        "Tai khoan cua quy khach da bi khoa, vui long cung cap ma OTP de mo khoa trong 30 phut",
        "high",
    ),
    ("Chuc mung ban da trung thuong xe SH, nop phi 2 trieu de nhan giai qua so 0912345678", "high"),
    (
        "EVN thông báo: hóa đơn tiền điện quá hạn, sẽ cắt điện trong 2 giờ. Vui lòng chuyển khoản ngay vào STK 0123456789",
        "high",
    ),
    (
        "Đơn hàng của bạn giao không thành công, vui lòng cập nhật lại địa chỉ tại link ghn-capnhat.top",
        "high",
    ),
    (
        "Bạn ơi gửi giúp mình cái mã 6 số vừa nhắn về máy bạn với, mình đăng nhập Zalo bị lỗi",
        "high",
    ),
    (
        "[Vietcombank] Tai khoan dang nhap tren thiet bi la. Truy cap vietcombank-xacthuc.top de xac minh",
        "high",
    ),
    ("Tham gia nhóm kín đầu tư chứng khoán, chuyên gia cam kết lợi nhuận 30%/tháng", "caution"),
    (
        "Hồ sơ vay tín chấp 50 triệu đã duyệt, vui lòng đóng phí bảo hiểm khoản vay 1,5 triệu để giải ngân",
        "caution",
    ),
    (
        "Hồ sơ vay 50 triệu đã duyệt, vui lòng đóng phí bảo hiểm khoản vay 1,5 triệu để giải ngân",
        "caution",
    ),
    (
        "Thuê bao của quý khách sẽ bị khóa 2 chiều do chưa chuẩn hóa thông tin, gọi 0987654321",
        "caution",
    ),
    ("Cục Thuế thông báo hoàn thuế TNCN, anh chị tải ứng dụng tại link để nhận tiền", "caution"),
    # genuine messages must stay quiet
    (
        "VCB: Ma OTP cua Quy khach la 123456. Tuyet doi KHONG cung cap ma nay cho bat ky ai.",
        "no_signs",
    ),
    (
        "Vietcombank: Mã OTP của Quý khách là 482913. Tuyệt đối không cung cấp mã OTP cho bất kỳ ai.",
        "no_signs",
    ),
    ("Zalo: Ma xac thuc cua ban la 5521. Khong chia se ma nay cho bat ky ai.", "no_signs"),
    (
        "EVNHCMC thông báo lịch ngừng cấp điện ngày 15/12 từ 8h đến 12h để bảo trì lưới điện.",
        "no_signs",
    ),
    ("Shopee: Đơn hàng 2412ABC đã được giao thành công. Cảm ơn bạn đã mua sắm!", "no_signs"),
    ("Tối nay con về ăn cơm nhé mẹ, con mua bánh mì rồi.", "no_signs"),
    (
        "Cảm ơn quý khách đã dùng dịch vụ Viettel. Chi tiết tại https://viettel.vn/khuyen-mai",
        "no_signs",
    ),
]
_ORDER = {"no_signs": 0, "caution": 1, "high": 2}


@pytest.fixture(scope="module")
def message_engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("msg")
    eng = community_engine(f"sqlite:///{path}/c.db")
    init_community_db(eng, False)
    return eng


@pytest.mark.parametrize(("text", "expected"), MESSAGE_CASES)
def test_message_cases(message_engine, text, expected):
    result = analyze_scam_message(text, message_engine)
    if expected == "no_signs":
        assert result["verdict"] == "no_signs", result["tactics"]
    else:
        assert _ORDER[result["verdict"]] >= _ORDER[expected], (
            result["risk_score"],
            result["tactics"],
        )


# --------------------------------------------------------------------------- API flow


def test_message_context_updates_verdict_with_the_score(tmp_path):
    with TestClient(make_v2_app(tmp_path)) as client:
        res = client.post(
            "/v2/analyze-url",
            json={
                "url": "https://example.org/",
                "enable_sandbox": False,
                "use_threat_intelligence": False,
                "message_context": (
                    "Me oi dien thoai con rot nuoc hu roi, me chuyen gap 5 trieu vao STK "
                    "109876543210 giup con nha"
                ),
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["verdict"] == verdict_for_score(body["risk_score"])[0]
        msg_reasons = [r for r in body["reasons"] if r["layer"] == "sms_nlp"]
        assert msg_reasons and all(r["detail"] for r in msg_reasons)


def test_official_bank_link_api_without_sandbox(tmp_path):
    with TestClient(make_v2_app(tmp_path)) as client:
        res = client.post(
            "/v2/analyze-url",
            json={
                "url": "https://vietcombank.com.vn/",
                "enable_sandbox": False,
                "use_threat_intelligence": False,
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["verdict"] == "no_signs"
        assert body["verified_brand"]["name"]
