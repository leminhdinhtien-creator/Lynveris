import asyncio

import pytest
from sqlalchemy import update

from lynveris import dns_reputation, preview
from lynveris.community import Report, evidence, library, submit
from lynveris.database import engine_for
from lynveris.deep_api import inspection_guidance


@pytest.mark.asyncio
async def test_html_redirect_reassesses_final_url_and_masks_query(monkeypatch):
    visited = []
    final = []

    async def fetch(url):
        visited.append(url)
        if len(visited) == 1:
            return (
                200,
                {"content-type": "text/html"},
                b'<meta http-equiv=refresh content="0;url=https://www.iana.org/?private=1">',
                "93.184.216.34",
            )
        return 200, {"content-type": "text/plain"}, b"Official destination", "93.184.216.34"

    monkeypatch.setattr(preview, "fetch", fetch)
    result = await preview.inspect_page("https://example.org/", None, on_destination=final.append)
    assert final == visited[1:]
    assert result["steps"][0]["via"] == "meta_refresh"
    assert result["steps"][-1]["hostname"] == "www.iana.org"
    assert "private=1" not in str(result)


def test_visual_similarity_alone_never_raises_the_verdict():
    report = {"steps": [], "similar": {"distance": 2}, "preview": {"findings": []}}
    assert inspection_guidance(report) is None
    report["review"] = {"status": "phishing"}
    assert inspection_guidance(report)["level"] == "high"


@pytest.mark.parametrize(
    ("secure", "normal", "expected"),
    [
        ({"0.0.0.0"}, {"0.0.0.0"}, "indeterminate"),
        ({"0.0.0.0"}, {"93.184.216.34"}, "blocked"),
        (set(), set(), "indeterminate"),
        ({"93.184.216.34"}, set(), "not_blocked"),
    ],
)
def test_dns_filter_distinguishes_origin_sinkholes(monkeypatch, secure, normal, expected):
    async def answers(client, endpoint, host):
        return secure if endpoint == dns_reputation.SECURITY else normal

    monkeypatch.setattr(dns_reputation, "a_records", answers)
    assert asyncio.run(dns_reputation.lookup("www.iana.org")) == expected


def test_community_does_not_publish_private_or_pending_submissions(tmp_path):
    engine = engine_for("sqlite:///" + (tmp_path / "community.sqlite").as_posix())
    Report.__table__.create(engine)
    shot = {"jpeg": "opaque", "fingerprint": "fedcba9876543210"}
    private = submit(engine, "a" * 64, "private.invalid", "phishing", "private note", shot)
    public = submit(engine, "b" * 64, "public.invalid", "public_phishing", "another note", shot)
    assert library(engine) == []
    with engine.begin() as conn:
        conn.execute(
            update(Report)
            .where(Report.ticket == private["ticket"])
            .values(status="phishing", review_note="internal")
        )
    assert evidence(engine, "a" * 64, "other.invalid", shot["fingerprint"]) == {
        "review": {"status": "phishing"},
        "similar": None,
    }
    assert library(engine) == []
    with engine.begin() as conn:
        conn.execute(
            update(Report).where(Report.ticket == public["ticket"]).values(status="phishing")
        )
    visible = library(engine)
    assert len(visible) == 1 and visible[0]["hostname"] == "public.invalid"
    assert set(visible[0]) == {"hostname", "created", "status"}
    assert (
        evidence(engine, "c" * 64, "other.invalid", shot["fingerprint"])["similar"]["hostname"]
        == "public.invalid"
    )
    engine.dispose()
