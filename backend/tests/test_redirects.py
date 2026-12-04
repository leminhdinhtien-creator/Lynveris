import socket

from fastapi.testclient import TestClient

from lynveris import redirects
from lynveris.api import create_app
from lynveris.config import Settings
from lynveris.urls import parse_url


async def test_chain_redacts_path_query_fragment_and_keeps_intermediate_step(monkeypatch):
    async def head(target):
        responses = {
            "open.example": (301, "/next?secret=x"),
            "done.example": (200, None),
        }
        if target.path == "/next":
            return 302, "https://done.example/?token=y#hidden"
        return responses[target.hostname]

    monkeypatch.setattr(redirects, "_head", head)
    result = await redirects.RedirectTracer().trace(parse_url("https://open.example/"))
    assert result.status == "complete"
    assert [(step.hostname, step.http_status) for step in result.steps] == [
        ("open.example", 301),
        ("open.example", 302),
        ("done.example", 200),
    ]
    assert all(secret not in result.model_dump_json() for secret in ("secret=", "token=", "hidden"))


async def test_redirect_to_non_public_address_does_not_connect(monkeypatch):
    head = redirects._head

    async def first(target):
        if target.hostname == "open.example":
            return 302, "http://127.0.0.1/"
        return await head(target)

    async def no_socket(*args, **kwargs):
        raise AssertionError("Attempt to connect to a blocked address")

    monkeypatch.setattr(redirects, "_head", first)
    monkeypatch.setattr(redirects.anyio, "connect_tcp", no_socket)
    result = await redirects.RedirectTracer().trace(parse_url("https://open.example/"))
    assert result.status == "blocked"
    assert [step.hostname for step in result.steps] == ["open.example"]


async def test_rejects_mixed_dns_responses_before_connecting(monkeypatch):
    async def records(*args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 443)),
        ]

    async def no_socket(*args, **kwargs):
        raise AssertionError("Attempt to connect after private DNS response")

    monkeypatch.setattr(redirects.anyio, "getaddrinfo", records)
    monkeypatch.setattr(redirects.anyio, "connect_tcp", no_socket)
    result = await redirects.RedirectTracer().trace(parse_url("https://open.example/"))
    assert result.status == "blocked" and not result.steps


async def test_loop_and_failed_head_are_inconclusive(monkeypatch):
    async def head(target):
        return (302, "#same") if target.hostname == "loop.example" else (405, None)

    monkeypatch.setattr(redirects, "_head", head)
    tracer = redirects.RedirectTracer()
    loop = await tracer.trace(parse_url("https://loop.example/"))
    failed = await tracer.trace(parse_url("https://failed.example/"))
    assert loop.status == "loop" and len(loop.steps) == 1
    assert failed.status == "incomplete" and failed.steps[0].http_status == 405


def test_explicit_trace_and_capability(tmp_path):
    for enabled in [False, True]:
        settings = Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path}/trace.db",
            redirect_trace_enabled=enabled,
        )
        with TestClient(create_app(settings)) as client:
            body = {"url": "https://127.0.0.1/"}
            check = client.post("/v1/check", json=body).json()
            assert check["redirect"]["status"] == "not_requested"
            assert check["redirect_trace_available"] is enabled
            response = client.post("/v1/redirects", json=body)
            if enabled:
                assert response.status_code == 200
                assert response.json() == {"status": "blocked", "steps": []}
            else:
                assert response.status_code == 404
