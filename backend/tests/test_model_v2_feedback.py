"""v2 model loader safety, verdict weighting and the result-feedback learning loop."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lynveris.ai_analyzer import synthesize_deep_url_verdict
from lynveris.community_db import (
    community_engine,
    create_scam_report,
    create_url_feedback,
    export_training_labels,
    init_community_db,
    list_url_feedback,
    moderate_report,
    moderate_url_feedback,
)
from lynveris.features_v2 import engineered, extra_features, host_text, rest_text, url_text
from lynveris.ml.train_v2 import (
    benign_threshold,
    protocol_thresholds,
    read_extra,
    suffix_support,
)
from lynveris.model_v2 import UrlModelV2, is_low_support
from lynveris.urls import parse_url
from lynveris.v2_router import _url_info_dict


def test_features_v2_are_stable_and_text_views_split_the_address():
    feats = engineered("https://login.secure-bank.example.top/wp-admin/x.php?a=1")
    assert feats["php"] == 1 and feats["wp"] == 1 and feats["words_host"] >= 2
    assert host_text("https://A.Example.com/x") == "a.example.com"
    assert rest_text("https://a.vn/Xac-Minh?otp=1") == "/xac-minh?otp=1"
    assert url_text("HTTPS://a.vn/x") == "a.vn/x"
    assert extra_features("not a url")["parse_error"] == 1


def test_missing_or_tampered_artifact_is_unavailable(tmp_path):
    assert UrlModelV2("").predict("https://a.vn")["status"] == "unavailable"
    (tmp_path / "model.joblib").write_bytes(b"x")
    (tmp_path / "manifest.json").write_text(json.dumps({"feature_version": "url-v2"}))
    model = UrlModelV2(tmp_path)
    assert not model.ready
    assert model.predict("https://a.vn")["status"] == "error"


def test_suffix_support_counts_both_labels():
    table = suffix_support(
        ["https://a.vn/", "https://b.vn/", "https://c.com/"], np.array([0, 1, 1])
    )
    assert table["vn"] == {"benign": 1, "phishing": 1}
    assert table["com"] == {"benign": 0, "phishing": 1}


def _no_comm():
    return {"approved_reports_count": 0, "pending_reports_count": 0, "summary": ""}


async def _verdict(url, model):
    info = _url_info_dict(parse_url(url))
    return await synthesize_deep_url_verdict(
        initial_url_info=info,
        final_url_info=info,
        url_signals=[],
        sandbox={"status": "disabled"},
        tls_info={"status": "skipped"},
        domain_info={},
        threat_initial={"status": "skipped"},
        threat_final=None,
        model_initial=model,
        model_final=None,
        community_initial=_no_comm(),
        community_final=None,
    )


def _v2(level, low_support=False):
    return {
        "status": "ready",
        "feature_version": "url-v2",
        "alert": level != "none",
        "level": level,
        "score": 0.95,
        "low_support": low_support,
    }


async def test_v2_high_confidence_alone_is_caution_not_high():
    res = await _verdict("https://plain-unknown-site.com/a/b", _v2("high"))
    assert res["verdict"] == "caution"


async def test_v2_low_threshold_alone_stays_below_caution():
    res = await _verdict("https://plain-unknown-site.com/a/b", _v2("caution"))
    assert res["verdict"] == "no_signs"


async def test_v2_score_on_unseen_suffix_is_only_a_hint():
    # The training data had one normal .vn site: the score there must not raise an alarm.
    res = await _verdict("https://kenh14.vn/abc.chn", _v2("high", low_support=True))
    assert res["verdict"] == "no_signs"
    assert any(r["layer"] == "ml_model" and r["level"] == "info" for r in res["reasons"])


# --------------------------------------------------------------------------- feedback loop


@pytest.fixture
def engine():
    eng = community_engine("sqlite://")
    init_community_db(eng, seed_demo=False)
    return eng


def test_only_approved_feedback_and_real_reports_become_training_labels(engine):
    fb_safe = create_url_feedback(
        engine,
        url="https://kenh14.vn/a",
        user_label="safe",
        shown_verdict="caution",
        shown_score=44,
    )
    create_url_feedback(
        engine, url="https://scam.top/x", user_label="scam", shown_verdict="no_signs", shown_score=9
    )
    assert export_training_labels(engine) == []  # nothing approved yet
    moderate_url_feedback(engine, fb_safe["id"], "approved")

    report = create_scam_report(
        engine,
        target_type="url",
        target_value="https://vcb-otp.top/login",
        scam_category="Giả mạo ngân hàng",
        title="Link giả Vietcombank",
        description="Tin nhắn giả ngân hàng yêu cầu đăng nhập và nhập OTP.",
    )
    moderate_report(engine, report["id"], "approved")

    labels = {r["url"]: r["label"] for r in export_training_labels(engine)}
    assert labels == {"https://kenh14.vn/a": 0, "https://vcb-otp.top/login": 1}
    assert list_url_feedback(engine)["stats"]["pending"] == 1


def test_feedback_rejects_unknown_label(engine):
    with pytest.raises(ValueError):
        create_url_feedback(
            engine, url="https://a.vn", user_label="maybe", shown_verdict="high", shown_score=80
        )


def test_feedback_endpoint_and_admin_moderation(tmp_path):
    from lynveris.api import create_app
    from lynveris.config import Settings

    app = create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path}/v2.db",
            community_database_url=f"sqlite:///{tmp_path}/v2_comm.db",
            model_directory="",
            model_v2_directory="",
            google_api_key="",
            admin_passcode="test-passcode-1234567",
            sandbox_enabled=False,
            seed_demo_reports=False,
        )
    )
    with TestClient(app) as client:
        res = client.post(
            "/v2/feedback",
            json={
                "url": "https://kenh14.vn/a",
                "user_label": "safe",
                "shown_verdict": "caution",
                "shown_score": 44,
            },
        )
        assert res.status_code == 200, res.text
        fid = res.json()["id"]
        assert client.get("/admin/api/feedback").status_code in {401, 403}
        headers = {"X-Admin-Passcode": "test-passcode-1234567"}
        listed = client.get("/admin/api/feedback", headers=headers).json()
        assert [i["id"] for i in listed["items"]] == [fid]
        done = client.post(
            f"/admin/api/feedback/{fid}/moderate", json={"action": "approved"}, headers=headers
        )
        assert done.json()["status"] == "approved"


def test_benign_threshold_keeps_alert_rate_under_the_limit():
    scores = np.linspace(0.0, 0.99, 100)
    t = benign_threshold(scores, 0.03)
    assert np.mean(scores >= t) <= 0.03
    assert np.mean(scores >= np.nextafter(t, 0)) > 0.03 or t == 0.0
    assert benign_threshold(np.array([0.2, 0.4]), 1.0) == 0.0


def test_thresholds_take_the_strictest_validation_constraint():
    yv = np.array([0] * 100 + [1] * 100)
    sv = np.concatenate([np.linspace(0, 0.5, 100), np.linspace(0.4, 1.0, 100)])
    popular = np.linspace(0.0, 0.9, 200)  # popular sites that score higher than validation
    thresholds, binding = protocol_thresholds(yv, sv, {"popular_vn": popular})
    assert binding["caution"]["decided_by"] == "popular_vn"
    assert np.mean(popular >= thresholds["caution"]) <= 0.03
    assert np.mean(popular >= thresholds["high"]) <= 0.01
    assert thresholds["caution"] <= thresholds["high"]


def test_extra_test_split_is_never_read_by_training(tmp_path):
    (tmp_path / "test.jsonl").write_text('{"url": "https://a.vn/", "label": 0}\n', "utf8")
    with pytest.raises(ValueError):
        read_extra(tmp_path, "test")


@pytest.mark.parametrize(
    ("benign", "phishing", "low"),
    [
        (1, 5, True),  # first v2 on .vn: never saw ordinary Vietnamese sites
        (0, 0, True),  # suffix never seen
        (43, 52, False),  # .online after the popular-sites data
        (2, 600, False),  # phishing-heavy suffix (web.app): well covered
        (4173, 4, False),  # .vn now
        (20, 40, True),
    ],
)
def test_low_support_needs_both_few_links_and_few_normal_sites(benign, phishing, low):
    assert is_low_support(benign, phishing) is low
