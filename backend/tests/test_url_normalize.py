"""How a pasted link is read before it is judged: the browser's reading, not Python's."""

import socket
import ssl

import pytest
from fastapi.testclient import TestClient

from lynveris import infra_inspector, v2_router
from lynveris.api import create_app
from lynveris.community_db import normalize_target
from lynveris.config import Settings
from lynveris.lookalike import url_findings
from lynveris.message_analyzer import extract_message_entities
from lynveris.url_normalize import NotAWebLink, browser_view, is_internal_host, whatwg_ipv4


def _codes(text):
    url, notes = browser_view(text)
    return url, {(n.code, n.level) for n in notes}


@pytest.mark.parametrize(
    ("text", "url", "notes"),
    [
        ("https://shopee.vn/", "https://shopee.vn/", set()),
        ("shopee.vn", "https://shopee.vn", set()),
        ("vietcombank.com.vn:443/x", "https://vietcombank.com.vn:443/x", set()),
        ("https:example.com", "https://example.com", set()),
        ("HTTPS:\\\\example.com/a", "https://example.com/a", set()),
        # A browser turns "\" into "/": the part after it is only a path.
        (
            "https://evil.top\\@vietcombank.com.vn/",
            "https://evil.top/@vietcombank.com.vn/",
            {("backslash_host", "danger")},
        ),
        ("https://example.com\\a\\b", "https://example.com/a/b", {("backslash_host", "info")}),
        (
            "https://shopee.vn\\@evil.top",
            "https://shopee.vn/@evil.top",
            {("backslash_host", "info")},
        ),
        (
            "https://vietcombank%2Ecom%2Evn.evil.top/",
            "https://vietcombank.com.vn.evil.top/",
            {("encoded_host", "danger")},
        ),
        ("http://2130706433/", "http://127.0.0.1/", {("encoded_ip", "danger")}),
        ("http://0x7f000001/", "http://127.0.0.1/", {("encoded_ip", "danger")}),
        ("http://0177.0.0.1/", "http://127.0.0.1/", {("encoded_ip", "danger")}),
        (
            "hxxps://vcb-xacminh[.]top/login",
            "https://vcb-xacminh.top/login",
            {("defanged_link", "info")},
        ),
        ("HXXPS://ABC[.]TOP", "https://ABC.TOP", {("defanged_link", "info")}),
        ("vietcombank-vn(.)com", "https://vietcombank-vn.com", {("defanged_link", "info")}),
        (
            "https://vietcom​bank-vn.com/",
            "https://vietcombank-vn.com/",
            {("invisible_characters", "warning")},
        ),
        ("https://tiki.vn/a​b", "https://tiki.vn/ab", {("invisible_characters", "info")}),
        ("https://a。b.com", "https://a.b.com", {("invisible_characters", "warning")}),
        (
            "https://vietcombank-\nvn.com/",
            "https://vietcombank-vn.com/",
            {("line_break_in_link", "info")},
        ),
        ("https://moc.knab‮/", "https://moc.knab/", {("bidi_override", "danger")}),
        ("localhost:8000/x", "https://localhost:8000/x", {("internal_host", "warning")}),
        (
            "mailto:hotro@vietcombank.com.vn",
            "https://vietcombank.com.vn/",
            {("email_address", "info")},
        ),
        (
            "cskh@vietcombank-hotro.com",
            "https://vietcombank-hotro.com/",
            {("email_address", "info")},
        ),
        # A domain before "@" is a disguised link, not an e-mail.
        ("vietcombank.com.vn@evil.top", "https://vietcombank.com.vn@evil.top", set()),
        (
            "mailto:hotro@vietcombank.com.vn?subject=a/b",
            "https://vietcombank.com.vn/",
            {("email_address", "info")},
        ),
        # A host that decodes to "/", "@", "?" or "\" never opens: it must never read as the
        # official site written in front of (or behind) the trick.
        (
            "https://vietcombank.com.vn%2F.evil.top/login",
            "https://vietcombank.com.vn-evil.top/login",
            {("encoded_host", "danger")},
        ),
        (
            "https://evil.top%40vietcombank.com.vn/",
            "https://evil.top-vietcombank.com.vn/",
            {("encoded_host", "danger")},
        ),
        (
            "https://evil.top%5Cvietcombank.com.vn",
            "https://evil.top-vietcombank.com.vn",
            {("encoded_host", "danger")},
        ),
        (
            "https://%76ietcombank.com.vn/",
            "https://vietcombank.com.vn/",
            {("encoded_host", "info")},
        ),
    ],
)
def test_browser_view_reads_like_a_browser(text, url, notes):
    assert _codes(text) == (url, notes)


@pytest.mark.parametrize(
    "text",
    [
        "tel:19001234",
        "sms:0901234567",
        "javascript:alert(1)",
        "data:text/html;base64,AAAA",
        "file:///etc/passwd",
        "intent://scan/#Intent;end",
        "zalo://conversation?phone=1",
        "market://details?id=x",
        "shopee",
    ],
)
def test_non_web_inputs_are_refused_with_a_reason(text):
    with pytest.raises(NotAWebLink):
        browser_view(text)


def test_numeric_ipv4_forms_and_internal_names():
    assert whatwg_ipv4("2130706433") == "127.0.0.1"
    assert whatwg_ipv4("127.1") == "127.0.0.1"
    assert whatwg_ipv4("0x7f.0.0.1") == "127.0.0.1"
    assert whatwg_ipv4("999.1.1.1") is None
    assert whatwg_ipv4("shopee.vn") is None
    assert is_internal_host("localhost") and is_internal_host("router.lan")
    assert not is_internal_host("shopee.vn") and not is_internal_host("[2001:db8::1]")


def test_at_sign_before_an_official_site_is_only_unusual():
    assert {(f.code, f.level) for f in url_findings("https://x.vn@vietcombank.com.vn/")} == {
        ("userinfo", "warning")
    }
    assert ("userinfo_disguise", "danger") in {
        (f.code, f.level) for f in url_findings("https://vietcombank.com.vn@evil.top/")
    }


@pytest.mark.parametrize(
    "url",
    [
        "https://ghn-phigiaohang.com/",
        "https://csgt-phatnguoi.com/",
        "https://shopee-tuyendung.com/",
        "https://tiktok-shop-ctv.com/",
        "https://ocb-online.com/",
        "https://facebook-baomat.com/",
        "https://meta-khieunai.com/",
        "https://momo-nhantien.com/",
    ],
)
def test_brand_with_delivery_job_or_fine_word_is_danger(url):
    assert any(f.code == "vn_brand_combo" and f.level == "danger" for f in url_findings(url))


@pytest.mark.parametrize(
    "url",
    [
        "https://www.csgt.vn/",
        "https://giaohangtietkiem.vn/",
        "https://phatnguoi.com.vn/",
        "https://vieclam24h.vn/",
        "https://ghn.vn/",
    ],
)
def test_real_delivery_job_and_fine_sites_stay_clean(url):
    assert url_findings(url) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://giaingan-nhanh.com/dang-ky",
        "https://vay-tien-online-tai-nha.xyz/",
        "https://viec-lam-online-tai-nha.com/",
        "https://lamthem-tainha-hoahong.com/",
        "https://kiemtien-online-nhiemvu.top/",
        "https://dautu-loinhuan-cao.vip/",
        "https://nhan-tien-hoan-thue.site/",
        "https://vaytiennhanh.blogspot.com/",
    ],
)
def test_scam_without_a_brand_is_named_by_its_lure(url):
    assert any(f.code == "scam_theme_host" and f.level == "warning" for f in url_findings(url))


@pytest.mark.parametrize(
    "url",
    [
        "https://vaynhanh.ai/",
        "https://baodautu.vn/",
        "https://nhadautu.vn/",
        "https://topcv.vn/",
        "https://kiemtiencongdong3mien.com/",
    ],
)
def test_real_sites_with_money_words_are_not_called_lures(url):
    assert not any(f.code == "scam_theme_host" for f in url_findings(url))


def test_message_extraction_reads_disguised_links_and_email_domains():
    def urls(text):
        return extract_message_entities(text)["urls"]

    assert urls("Vào hxxps://vcb-xacminh[.]top/login ngay") == ["https://vcb-xacminh.top/login"]
    assert urls("vietcom​bank-vn.com nhận quà") == ["https://vietcombank-vn.com"]
    assert urls("Liên hệ hotro@vietcombank-hotro.com hoặc abc@gmail.com") == [
        "https://vietcombank-hotro.com/"
    ]
    assert urls("Ở TP.HCM giá 1.500.000 đồng, v.v. file baocao.pdf") == []
    assert urls("xem thêm tai-app.cyou") == ["https://tai-app.cyou"]


def test_community_keys_ignore_how_the_link_was_written():
    plain = normalize_target("url", "https://abc.top/x")
    assert normalize_target("url", "hxxps://abc[.]top/x") == plain
    assert normalize_target("url", "https://ab​c.top/x") == plain
    with pytest.raises(ValueError):
        normalize_target("url", "javascript:alert(1)")


async def test_tls_check_never_raises_for_private_addresses():
    for host in ("localhost", "192.168.1.1", "127.0.0.1"):
        res = await infra_inspector.inspect_tls_certificate(host, "https", None)
        assert res["status"] == "private_address" and res["valid"] is None


def test_missing_intermediate_certificate_is_not_a_bad_certificate(monkeypatch):
    class _Sock:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class _Ctx:
        def wrap_socket(self, sock, server_hostname=None):
            err = ssl.SSLCertVerificationError("unable to get local issuer certificate")
            err.verify_code = 20
            raise err

    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: _Sock())
    monkeypatch.setattr(ssl, "create_default_context", lambda: _Ctx())
    res = infra_inspector._sync_fetch_tls("bit.ly")
    assert res["status"] == "chain_incomplete" and res["valid"] is None


@pytest.fixture
def offline_client(tmp_path, monkeypatch):
    async def tls(hostname, scheme, port):
        return {"status": "skipped", "valid": None}

    async def rdap(registered_domain, suffix):
        return {"status": "skipped"}

    monkeypatch.setattr(v2_router, "inspect_tls_certificate", tls)
    monkeypatch.setattr(v2_router, "inspect_domain_registration", rdap)
    app = create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path}/v2.db",
            community_database_url=f"sqlite:///{tmp_path}/v2_comm.db",
            model_directory="",
            google_api_key="",
            sandbox_enabled=False,
            seed_demo_reports=False,
        )
    )
    with TestClient(app) as client:
        yield client


def _check(client, url):
    return client.post(
        "/v2/analyze-url",
        json={"url": url, "enable_sandbox": False, "use_threat_intelligence": False},
    )


@pytest.mark.parametrize(
    ("url", "verdict", "reason"),
    [
        ("hxxps://vcb-xacminh[.]top/login", "high", "vô hiệu hoá"),
        ("https://evil.top\\@vietcombank.com.vn/", "high", "dấu \\"),
        ("http://2130706433/", "high", "IP được viết"),
        ("https://vietcombank%2Ecom%2Evn.evil.top/", "high", "mã hoá %"),
        ("cskh@vietcombank-hotro.com", "high", "địa chỉ email"),
        ("https://moc.knab‮/", "high", "đảo chiều"),
        ("(https://vnexpress.net/).", "no_signs", None),
        ("xem https://tiki.vn nhé", "no_signs", None),
    ],
)
def test_route_reads_tricky_links(offline_client, url, verdict, reason):
    res = _check(offline_client, url)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verdict"] == verdict, body["reasons"]
    if reason:
        assert any(reason in r["title"] for r in body["reasons"]), body["reasons"]


@pytest.mark.parametrize(
    ("url", "words"),
    [
        ("tel:19001234", "số điện thoại"),
        ("javascript:alert(1)", "đoạn mã"),
        ("zalo://abc", "ứng dụng"),
        ("shopee", "tên miền đầy đủ"),
    ],
)
def test_route_explains_why_a_text_is_not_a_link(offline_client, url, words):
    res = _check(offline_client, url)
    assert res.status_code == 422
    assert words in res.json()["detail"]


def _qr_png(text: str) -> bytes:
    import cv2
    import numpy as np

    img = cv2.QRCodeEncoder.create().encode(text)
    img = cv2.resize(img, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    img = np.pad(img, 40, constant_values=255)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


@pytest.mark.parametrize(
    ("link", "low", "high"),
    [
        ("https://vietcombank-xacminh.top/login", 70, 100),
        ("https://evil.top\\@vietcombank.com.vn/", 70, 100),
        ("https://vietcombank.com.vn/", 0, 37),
        ("https://example.org/menu", 38, 69),
    ],
)
async def test_qr_code_links_get_the_offline_link_rules(tmp_path, link, low, high):
    from lynveris.ai_analyzer import analyze_screenshot_and_qr
    from lynveris.community_db import community_engine, init_community_db

    engine = community_engine(f"sqlite:///{tmp_path}/qr.db")
    init_community_db(engine, False)
    res = await analyze_screenshot_and_qr(
        raw_bytes=_qr_png(link), user_note="", community_engine=engine
    )
    assert any(c.get("url") == link for c in res["entity_checks"]), res["entity_checks"]
    assert low <= res["risk_score"] <= high, res


def test_message_link_hidden_with_backslash_is_judged_on_the_real_site():
    from lynveris.message_analyzer import assess_message_urls

    [check] = assess_message_urls(["https://evil.top\\@vietcombank.com.vn/"])
    assert check["hostname"] == "evil.top"
    assert check["level"] == "danger" and "dấu \\" in check["lookalike"]
    assert assess_message_urls(["https://vietcombank.com.vn/"])[0]["level"] == "info"


@pytest.mark.parametrize(
    ("host", "brand"),
    [
        ("shope.ee", "Shopee"),
        ("lzd.co", "Lazada"),
        ("fb.me", "Facebook"),
        ("wa.me", "WhatsApp"),
        ("maps.app.goo.gl", "Google"),
    ],
)
def test_official_short_link_hosts_belong_to_their_platform(host, brand):
    from lynveris.brand_registry import match_brand

    owner = match_brand(host)
    assert owner is not None and brand in owner.name
    assert url_findings(f"https://{host}/error_page") == []
