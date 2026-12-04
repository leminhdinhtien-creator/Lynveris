from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from lynveris.domain_feeds import ARMY, CERT, DomainFeed


def response(body, *, status=200, **headers):
    return httpx.Response(
        status,
        headers={
            "Last-Modified": format_datetime(datetime.now(timezone.utc), usegmt=True),
            **headers,
        },
        content=body,
    )


@pytest.mark.parametrize("spec,child", [(CERT, "detected"), (ARMY, "not_found")])
@pytest.mark.asyncio
async def test_domain_matching_scope_and_local_lookup(spec, child):
    sent = []

    def send(req):
        sent.append(str(req.url))
        return response(b"# sample\nbad.example.com\nco.uk\n")

    feed = DomainFeed(spec, transport=httpx.MockTransport(send))
    await feed.refresh()
    assert (await feed.check("https://bad.example.com/p?q=private")).status == "detected"
    assert (await feed.check("https://sub.bad.example.com")).status == child
    assert (await feed.check("https://good.example.com")).status == "not_found"
    assert (await feed.check("https://example.co.uk")).status == "not_found"
    assert sent == [spec.endpoint]


@pytest.mark.asyncio
async def test_withdrawal_revalidation_and_error():
    results = iter(
        [
            response(b"bad.example.com", etag='"one"'),
            httpx.Response(304),
            response(b"other.example.com", etag='"two"'),
            httpx.Response(429),
        ]
    )
    requests = []

    def send(req):
        requests.append(req)
        return next(results)

    feed = DomainFeed(CERT, transport=httpx.MockTransport(send))
    await feed.refresh()
    await feed.refresh()
    assert requests[1].headers["if-none-match"] == '"one"'
    assert (await feed.check("https://bad.example.com")).status == "detected"
    await feed.refresh()
    assert (await feed.check("https://bad.example.com")).status == "not_found"
    feed.expires = datetime.now(timezone.utc) - timedelta(seconds=1)
    await feed.refresh()
    assert (await feed.check("https://bad.example.com")).status == "quota"


@pytest.mark.parametrize(
    "body,modified",
    [
        ("<html>Gateway error</html>", datetime.now(timezone.utc)),
        ("bad.example.com", datetime.now(timezone.utc) - timedelta(days=4)),
    ],
)
@pytest.mark.asyncio
async def test_unusable_list_never_becomes_a_clean_result(body, modified):
    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            200, content=body.encode(), headers={"Last-Modified": format_datetime(modified)}
        )
    )
    feed = DomainFeed(CERT, transport=transport)
    await feed.refresh()
    assert (await feed.check("https://example.org")).status == "error"
