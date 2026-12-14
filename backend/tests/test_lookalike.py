"""Regression tests for the v2 look-alike, redirect and trust rules (lookalike.py + verdict)."""

import json
from collections import defaultdict
from pathlib import Path

import pytest

from lynveris.ai_analyzer import synthesize_deep_url_verdict
from lynveris.lookalike import (
    age_is_meaningful,
    embedded_destinations,
    fold,
    host_findings,
    url_findings,
)
from lynveris.urls import parse_url
from lynveris.v2_router import _url_info_dict, clean_pasted_url

REGISTRY = Path(__file__).resolve().parents[1] / "lynveris" / "data" / "vn_brands_v2.json"


def _danger(url: str) -> bool:
    return any(f.level == "danger" for f in url_findings(url))


def _flagged(url: str) -> bool:
    return any(f.level in {"danger", "warning"} for f in url_findings(url))


@pytest.mark.parametrize(
    "url",
    [
        "https://vletcombank.com.vn/",  # l instead of i
        "https://vietcornbank.com.vn/",  # rn instead of m
        "https://vietcombạnk.com/",  # Vietnamese diacritic homograph
        "https://vietcombank-vn.com/",
        "https://vcb-digibank.com/",
        "https://shopee-vn.com/",
        "https://tiki-vn.shop/",
        "https://momo-vn.top/",
        "https://zalopay-hoantien.xyz/",
        "https://vneid-gov.vn.com/",  # resold vn.com suffix
        "https://dichvucong-gov.com/",
        "https://evn-hcmc.top/",
        "https://momo-qua-tang.vercel.app/",
        "https://hotro-vietcombank.github.io/",
        "https://bidv-smartbanking.app/",
        "https://agribank-ebanking.net/",
        "https://secure-vietcombank.com/",
        "https://tpbank-vn.com/",
        "http://acb-online.info/",
        "https://vpbank-neo.click/",
        "https://techcombank.mobi/",
        "https://paypal.com.security-check.top/",
        "https://vietcombank.com.vn.secure-login.top/",
        "https://apple-id-verify.com/",
        "https://garena-nhanqua.com/",
        "https://freefire-quatang.vn/",
        "https://lienquan-sukien.net/",
        "https://www.google.com/url?q=https://vietcombank-xacthuc.top/login",
        "https://l.facebook.com/l.php?u=https%3A%2F%2Fvcb-otp.top%2F",
    ],
)
def test_scam_hosts_are_danger(url):
    assert _danger(url), [f.code for f in url_findings(url)]


@pytest.mark.parametrize(
    "url",
    [
        "https://shoppe.vn/",
        "https://nhan-qua-tet-2027.com/",
        "https://tinyurl.com/vcb-xacminh",
        "https://sites.google.com/view/vietcombank-xacminh",
        "https://docs.google.com/forms/d/e/x/viewform?usp=vcb-xac-minh",
    ],
)
def test_suspicious_hosts_are_at_least_warning(url):
    assert _flagged(url)


LEGIT = """vnexpress.net tuoitre.vn thanhnien.vn dantri.com.vn kenh14.vn cafef.vn 24h.com.vn baomoi.com
tuoitrethudo.vn shopee.vn lazada.vn tiki.vn sendo.vn thegioididong.com fptshop.com.vn
cellphones.com.vn hasaki.vn nhathuoclongchau.com.vn pharmacity.vn bachhoaxanh.com
vietcombank.com.vn bidv.com.vn techcombank.com mbbank.com.vn vietinbank.vn agribank.com.vn
acb.com.vn vpbank.com.vn tpb.vn hdbank.com.vn gpbank.com.vn vrbank.com.vn cbbank.vn
baovietbank.vn bvbank.net.vn vietabank.com.vn vietbank.com.vn pgbank.com.vn scb.com.vn
momo.vn zalopay.vn vnpay.vn shopeepay.vn shopeefood.vn viettelstore.vn viettelpost.com.vn
ghn.vn ghtk.vn grab.com evnhcmc.vn chinhphu.vn vneid.gov.vn hcmus.edu.vn uit.edu.vn
vietnamairlines.com vietjetair.com zalo.me youtube.com outlook.com garena.vn
tcbs.com.vn ssi.com.vn vndirect.com.vn highlandscoffee.com.vn""".split()


@pytest.mark.parametrize("host", LEGIT)
def test_real_vietnamese_sites_are_not_danger(host):
    assert not _danger(f"https://{host}/"), [f.code for f in url_findings(f"https://{host}/")]


@pytest.mark.parametrize(
    "host",
    [
        "gpbank.com.vn",  # one letter from tpbank/vpbank, a real bank
        "www.shacombank.com.hk",  # real Hong Kong bank, not a Sacombank typo
        "capecod.messenger.451.io",
        "zalo.hasaki.vn",  # partner sub-domain
        "telegra.ph",
        "shopee.sg",
    ],
)
def test_near_names_of_real_businesses_are_not_danger(host):
    assert not any(f.level == "danger" for f in host_findings(host))


def test_every_registry_domain_belongs_to_one_brand():
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    owners = defaultdict(list)
    for brand in data["brands"]:
        for domain in brand["domains"]:
            owners[domain].append(brand["name"])
    assert {d: n for d, n in owners.items() if len(n) > 1} == {}


def test_fold_removes_vietnamese_marks():
    assert fold("Vietcombạnk Đà Nẵng") == "vietcombank da nang"


def test_embedded_destination_is_decoded():
    assert embedded_destinations("https://l.facebook.com/l.php?u=https%3A%2F%2Fvcb-otp.top%2F") == [
        "https://vcb-otp.top/"
    ]


def test_age_is_not_meaningful_on_shared_hosts():
    assert not age_is_meaningful("vneid-gov.vn.com")
    assert not age_is_meaningful("tinyurl.com")
    assert not age_is_meaningful("sites.google.com")
    assert not age_is_meaningful("www.google.com", "/url")
    assert age_is_meaningful("vnexpress.net")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("https://shopee.vn,", "https://shopee.vn"),
        ("https://tiki.vn).", "https://tiki.vn"),
        ("https://vi.wikipedia.org/wiki/Foo_(bar)", "https://vi.wikipedia.org/wiki/Foo_(bar)"),
        ("“https://a.vn/x”.", "https://a.vn/x"),
    ],
)
def test_pasted_punctuation_is_trimmed(raw, clean):
    assert clean_pasted_url(raw) == clean


# --------------------------------------------------------------------------- verdicts


def _no_comm():
    return {"approved_reports_count": 0, "pending_reports_count": 0, "summary": ""}


async def _verdict(url, **overrides):
    info = _url_info_dict(parse_url(url))
    kwargs = dict(
        initial_url_info=info,
        final_url_info=info,
        url_signals=[],
        sandbox={"status": "disabled"},
        tls_info={"status": "skipped"},
        domain_info={},
        threat_initial={"status": "skipped"},
        threat_final=None,
        model_initial={"status": "ready", "alert": False, "score": 0.1},
        model_final=None,
        community_initial=_no_comm(),
        community_final=None,
        multi_intel=None,
    )
    kwargs.update(overrides)
    return await synthesize_deep_url_verdict(**kwargs)


async def test_old_resold_suffix_does_not_lower_a_lookalike():
    res = await _verdict("https://vneid-gov.vn.com/", domain_info={"age_days": 11000})
    assert res["verdict"] == "high"
    assert not any(r["title"].startswith("Tên miền lâu năm") for r in res["reasons"])


async def test_google_redirect_page_is_never_verified_even_after_sandbox():
    url = "https://www.google.com/url?q=https://vietcombank-xacthuc.top/login"
    res = await _verdict(
        url,
        sandbox={"status": "captured", "dom": {"title": "Redirect notice"}, "redirect_count": 0},
    )
    assert not res.get("verified_brand")
    assert res["verdict"] == "high"


async def test_user_content_page_is_not_verified_by_dom():
    url = "https://sites.google.com/view/vietcombank-xacminh"
    res = await _verdict(
        url,
        sandbox={
            "status": "captured",
            "dom": {"verified_official_brand": {"name": "Google", "matched_domain": "google.com"}},
            "redirect_count": 0,
        },
    )
    assert not res.get("verified_brand")
    assert res["verdict"] in {"caution", "high"}


async def test_url_model_alone_does_not_flag_a_platform_video():
    res = await _verdict(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        model_initial={"status": "ready", "alert": True, "score": 0.9},
    )
    assert res["verdict"] == "no_signs"


async def test_shortener_is_not_cleared_by_clean_lists():
    intel = {"sources": [], "external_clean_count": 9, "external_checked_count": 9}
    res = await _verdict(
        "https://tinyurl.com/vcb-xacminh",
        multi_intel=intel,
        tls_info={"status": "ok", "valid": True},
        domain_info={"age_days": 8000},
    )
    assert res["verdict"] == "caution"


def _report(norm_key):
    return {"normalized_key": norm_key, "status": "approved"}


async def test_one_report_on_another_page_of_an_old_domain_is_only_a_warning():
    comm = {
        "approved_reports_count": 1,
        "pending_reports_count": 0,
        "normalized_key": "vi.wikipedia.org/wiki/viet_nam",
        "domain_key": "wikipedia.org",
        "summary": "x",
        "reports": [_report("www.wikipedia.org/")],
    }
    res = await _verdict(
        "https://vi.wikipedia.org/wiki/Viet_Nam",
        community_initial=comm,
        domain_info={"age_days": 9000},
    )
    assert res["verdict"] != "high"


async def test_report_on_the_exact_page_still_decides():
    comm = {
        "approved_reports_count": 1,
        "pending_reports_count": 0,
        "normalized_key": "www.facebook.com/fake.page",
        "domain_key": "facebook.com",
        "summary": "x",
        "reports": [_report("www.facebook.com/fake.page")],
    }
    res = await _verdict("https://www.facebook.com/fake.page", community_initial=comm)
    assert res["verdict"] == "high"


async def test_report_on_a_young_unknown_domain_covers_the_whole_domain():
    comm = {
        "approved_reports_count": 1,
        "pending_reports_count": 0,
        "normalized_key": "scam-shop.vn/other",
        "domain_key": "scam-shop.vn",
        "summary": "x",
        "reports": [_report("scam-shop.vn/")],
    }
    res = await _verdict(
        "https://scam-shop.vn/other", community_initial=comm, domain_info={"age_days": 40}
    )
    assert res["verdict"] == "high"


async def test_spam_list_alone_does_not_condemn_an_official_domain():
    intel = {
        "sources": [{"name": "URIBL Blacklist", "status": "malicious", "kind": "external"}],
        "external_clean_count": 8,
        "external_checked_count": 9,
    }
    res = await _verdict("https://hcmus.edu.vn/", multi_intel=intel)
    assert res["verdict"] == "no_signs"


async def test_user_page_bounced_to_sign_in_is_not_verified():
    start = _url_info_dict(parse_url("https://sites.google.com/view/vietcombank-xacminh"))
    final = _url_info_dict(
        parse_url(
            "https://accounts.google.com/ServiceLogin?continue="
            "https://sites.google.com/view/vietcombank-xacminh"
        )
    )
    res = await _verdict(
        "https://sites.google.com/view/vietcombank-xacminh",
        initial_url_info=start,
        final_url_info=final,
        sandbox={"status": "captured", "dom": {"title": "Sign in"}, "redirect_count": 2},
    )
    assert not res.get("verified_brand")
    assert res["verdict"] in {"caution", "high"}


async def test_lookalike_that_redirects_to_the_real_bank_stays_high():
    start = _url_info_dict(parse_url("https://vietcombank-xacthuc.top/login"))
    final = _url_info_dict(parse_url("https://vietcombank.com.vn/"))
    res = await _verdict(
        "https://vietcombank-xacthuc.top/login",
        initial_url_info=start,
        final_url_info=final,
        sandbox={
            "status": "captured",
            "dom": {"title": "Vietcombank"},
            "redirect_count": 1,
            "domain_changed": True,
        },
    )
    assert not res.get("verified_brand")
    assert res["verdict"] == "high"


async def test_official_bank_page_with_a_return_link_stays_verified():
    res = await _verdict("https://vietcombank.com.vn/vi-VN/Login?returnUrl=https://zalo.me/x")
    assert res["verdict"] == "no_signs"


@pytest.mark.parametrize(
    "host",
    [
        "isacombank.com.vn",  # Sacombank internet banking
        "zalopay.com.vn",  # redirects to zalopay.vn
        "paypal.me",
        "amazon.work",
        "platformsh.site",  # "forms" (forms.gle) is a word, not the Google brand
    ],
)
def test_real_popular_domains_found_in_tranco_are_not_flagged(host):
    assert host_findings(host) == []


def test_brand_country_site_abroad_is_caution_but_vn_only_brand_abroad_is_danger():
    assert {f.level for f in host_findings("shopeepay.com.br")} == {"warning"}
    assert {f.level for f in host_findings("vietcombank.cn")} == {"danger"}
    assert any(f.level == "danger" for f in host_findings("forms-google-verify.top"))


@pytest.mark.parametrize(
    "host",
    ["msb.gov.tr", "www.mod.go.jp", "unsw.edu.au", "nasa.gov", "shb.se", "www.evn.at", "msb.se"],
)
def test_foreign_state_school_and_same_acronym_firms_are_not_bank_fakes(host):
    from lynveris.brand_registry import lure_token_in_host

    assert lure_token_in_host(host) is None
    assert not any(f.level == "danger" for f in host_findings(host))


@pytest.mark.parametrize(
    "host", ["vcb.tk", "acb.top", "vcb-xacminh.de", "login.vcb.de", "vcb.vn.com"]
)
def test_acronyms_on_cheap_or_compound_hosts_still_count(host):
    from lynveris.brand_registry import lure_token_in_host

    assert lure_token_in_host(host)


@pytest.mark.parametrize(
    "url",
    [
        "https://vietcombank.com.vn@evil.top/",
        "https://shopee@abc.xyz/x",
        "https://a%2Eb.com@c.top/",
    ],
)
def test_address_or_brand_before_at_sign_is_a_disguise(url):
    assert any(f.code == "userinfo_disguise" and f.level == "danger" for f in url_findings(url))


async def test_at_sign_disguise_is_high_without_the_model():
    res = await _verdict("https://vietcombank.com.vn@evil.top/")
    assert res["verdict"] == "high"


def test_plain_login_before_at_sign_is_only_unusual():
    assert {f.level for f in url_findings("https://user:pass@ftp.example.com/")} == {"warning"}
