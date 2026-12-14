"""Links the phone catches by itself in incoming message notifications (auto_detected)."""

import pytest
from fastapi.testclient import TestClient

from lynveris import v2_router
from lynveris.api import create_app
from lynveris.config import Settings

ROOM = "GD-4HW8N-Q2ZRC"


@pytest.fixture
def client(tmp_path, monkeypatch):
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
    with TestClient(app) as c:
        for name, role in (("Bà Năm", "protected"), ("Con Hai", "guardian")):
            joined = c.post(
                "/v2/family/join",
                json={
                    "family_code": ROOM,
                    "member_name": name,
                    "member_role": role,
                    "deletion_token": f"{role}-device-token-1234567890",
                },
            )
            assert joined.status_code == 200, joined.text
        yield c


def _auto_check(client, url):
    res = client.post(
        "/v2/analyze-url",
        json={
            "url": url,
            "enable_sandbox": False,
            "use_threat_intelligence": False,
            "auto_detected": True,
            "family_code": ROOM,
            "member_name": "Bà Năm",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def _alerts(client):
    return client.get(f"/v2/family/{ROOM}/dashboard").json()["alerts"]


def test_scam_link_caught_in_a_message_rings_the_family(client):
    body = _auto_check(client, "hxxps://vcb-xacminh[.]top/login")
    assert body["verdict"] == "high"
    assert body["family_alert_sent"] is True
    alerts = _alerts(client)
    assert len(alerts) == 1
    assert alerts[0]["alert_kind"] == "message_link"
    assert alerts[0]["member_name"] == "Bà Năm"
    assert alerts[0]["target_display"] == "vcb-xacminh.top"


def test_safe_link_caught_in_a_message_stays_on_the_phone(client):
    body = _auto_check(client, "https://vietcombank.com.vn/")
    assert body["verdict"] == "no_signs"
    assert body["family_alert_sent"] is False
    assert _alerts(client) == []


def test_only_clear_scams_ring_the_family_when_nobody_chose_to_check(client, monkeypatch):
    real = v2_router.synthesize_deep_url_verdict

    async def caution(**kwargs):
        verdict = await real(**kwargs)
        verdict.update(risk_score=60, risk_score_10=6, verdict="caution")
        return verdict

    monkeypatch.setattr(v2_router, "synthesize_deep_url_verdict", caution)
    url = "https://example.org/"
    assert _auto_check(client, url)["family_alert_sent"] is False
    assert _alerts(client) == []

    # The same score still alerts the family when the relative checks the link on purpose.
    manual = client.post(
        "/v2/analyze-url",
        json={
            "url": url,
            "enable_sandbox": False,
            "use_threat_intelligence": False,
            "family_code": ROOM,
            "member_name": "Bà Năm",
        },
    ).json()
    assert manual["family_alert_sent"] is True
    assert [a["alert_kind"] for a in _alerts(client)] == ["link_scan"]
