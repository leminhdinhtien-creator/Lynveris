from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from lynveris.api import create_app
from lynveris.config import Settings
from lynveris.phishtank import PhishTankSnapshot
from lynveris.schemas import ThreatResult
from lynveris.threats import GoogleSafeBrowsing

_COLUMNS = "url,verified,verification_time,online\n"


def snapshot(tmp_path, *, age=timedelta()):
    verified_at = (datetime.now(timezone.utc) - age).isoformat()
    path = tmp_path / "verified.csv"
    path.write_text(
        _COLUMNS
        + f"https://example.org,yes,{verified_at},yes\n"
        + f"https://shared.example/Campaign?q=abc,yes,{verified_at},yes\n"
        + f"https://shared.example/exact?,yes,{verified_at},yes\n"
        + f"https://shared.example/expired,yes,{verified_at},no\n"
        + f"https://shared.example/unverified,no,{verified_at},yes\n",
        encoding="utf-8",
    )
    return str(path)


@pytest.mark.asyncio
async def test_matches_resource_without_flagging_unrelated_paths_on_shared_hosts(tmp_path):
    source = PhishTankSnapshot(snapshot(tmp_path))
    assert (await source.check("HTTPS://EXAMPLE.ORG:443/")).status == "detected"
    assert (await source.check("https://shared.example/Campaign?q=abc#top")).status == "detected"
    for url in (
        "http://example.org/",
        "https://example.org/?",
        "https://example.org:444/",
        "https://shared.example/Campaign",
        "https://shared.example/Campaign?q=xyz",
        "https://shared.example/campaign?q=abc",
        "https://shared.example/exact",
        "https://shared.example/expired",
        "https://shared.example/unverified",
    ):
        assert (await source.check(url)).status == "not_found"


@pytest.mark.asyncio
async def test_missing_malformed_or_old_snapshot_is_unavailable(tmp_path):
    expired = snapshot(tmp_path, age=timedelta(hours=25))
    malformed = tmp_path / "malformed.csv"
    malformed.write_text(_COLUMNS + "https://example.org,yes,invalid,yes\n", encoding="utf-8")
    for path in (expired, str(malformed), str(tmp_path / "missing.csv")):
        result = await PhishTankSnapshot(path).check("https://example.org/")
        assert result.status == "error" and result.expires_at is None


def test_real_api_entry_point_keeps_opt_in_and_phishtank_attribution(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/events.db",
        phishtank_snapshot_path=snapshot(tmp_path),
    )
    with TestClient(create_app(settings)) as client:
        url = "https://shared.example/exact?"
        plain = client.post("/v1/check", json={"url": url}).json()
        assert plain["threat"]["status"] == "skipped"
        body = client.post("/v1/check", json={"url": url, "use_threat_intelligence": True}).json()
        assert body["verdict"] == "high"
        assert body["threat"]["source"] == "PhishTank"
        assert body["threat"]["attribution"].startswith("PhishTank")
        assert body["threat"]["partial"]
        assert body["redirect"]["status"] == "not_requested"


def test_web_defaults_to_local_feeds_and_requires_separate_google_opt_in(tmp_path, monkeypatch):
    google_calls = []

    async def fake_google(self, url):
        google_calls.append(url)
        now = datetime.now(timezone.utc)
        return ThreatResult(
            source=self.SOURCE, status="not_found", expires_at=now + timedelta(minutes=1)
        )

    monkeypatch.setattr(GoogleSafeBrowsing, "check", fake_google)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/web-events.db",
        google_api_key="test-placeholder",
        phishtank_snapshot_path=snapshot(tmp_path),
        server_feeds_default=True,
    )
    url = "https://example.org/"
    with TestClient(create_app(settings)) as client:
        body = client.post("/v1/check", json={"url": url}).json()
        assert body["verdict"] == "high"
        assert {row["source"]: row["status"] for row in body["threat"]["checks"]} == {
            "PhishTank": "detected",
            "Google Safe Browsing": "skipped",
        }
        assert not body["threat"]["partial"]
        assert google_calls == []

        opted_in = client.post(
            "/v1/check", json={"url": url, "use_threat_intelligence": True}
        ).json()
        assert opted_in["verdict"] == "high"
        assert {row["source"]: row["status"] for row in opted_in["threat"]["checks"]} == {
            "PhishTank": "detected",
            "Google Safe Browsing": "not_found",
        }
        assert google_calls == [url]
