import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import update

from lynveris import preview
from lynveris.community import Report, evidence
from lynveris.database import engine_for
from lynveris.deep_api import create_router


def test_redirect_masks_private_query(monkeypatch):
    async def fetch(url):
        if "start" in url:
            return (
                302,
                {"location": "https://www.iana.org/next?token=private"},
                b"",
                "93.184.216.34",
            )
        return 200, {"content-type": "text/plain"}, b"public", "93.184.216.34"

    monkeypatch.setattr(preview, "fetch", fetch)
    result = asyncio.run(preview.inspect_page("https://example.org/start", None))
    assert result["status"] == "complete"
    assert [s["hostname"] for s in result["steps"]] == ["example.org", "www.iana.org"]
    assert "private" not in str(result)
    assert "jpeg" not in result["preview"]


def test_inspect_rejects_loopback():
    result = asyncio.run(preview.inspect_page("http://127.0.0.1/", None))
    assert result["status"] == "blocked"
    assert result["steps"] == []


def test_report_lifecycle(tmp_path):
    engine = engine_for("sqlite:///" + (tmp_path / "reports.sqlite").as_posix())
    Report.__table__.create(engine)
    app = FastAPI()
    app.include_router(create_router(engine, None))
    with TestClient(app) as client:
        payload = {"url": "https://example.org/a", "kind": "mistake", "note": "Please review"}
        assert client.post("/v1/reports", json={**payload, "note": "     "}).status_code == 422
        response = client.post("/v1/reports", json=payload)
        assert response.status_code == 201
        ticket = response.json()["ticket"]
        status = f"/v1/reports/{ticket}"
        assert client.get(status).json()["status"] == "pending"
        key = preview.url_key(payload["url"])
        assert evidence(engine, key, "example.org", None)["review"] is None
        with engine.begin() as conn:
            conn.execute(
                update(Report)
                .where(Report.ticket == ticket)
                .values(status="legitimate", review_note="Checked with the owner")
            )
        assert client.get(status).json()["status"] == "legitimate"
        assert evidence(engine, key, "example.org", None)["review"]["status"] == "legitimate"
    engine.dispose()
