"""Opt-in, header-only navigation to publicly routable HTTP(S) origins."""

import ipaddress
import socket
import ssl
from urllib.parse import quote, urljoin

import anyio
import h11

from .schemas import RedirectReport, RedirectStep
from .urls import ParsedUrl, UrlError, inspect_url, parse_url

_REDIRECTS = {301, 302, 303, 307, 308}
_MAX_STEPS = 6
_MAX_HEADER_BYTES = 24 * 1024
_SSL = ssl.create_default_context()
_PUBLIC_V6 = ipaddress.ip_network("2000::/3")


class BlockedDestination(ValueError):
    pass


def _is_public(value: str) -> bool:
    address = ipaddress.ip_address(value)
    if not address.is_global or address.is_multicast or address.is_reserved:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        return (
            address in _PUBLIC_V6
            and address.sixtofour is None
            and address.teredo is None
            and address.scope_id is None
        )
    return True


async def _public_addresses(target: ParsedUrl, port: int) -> list[str]:
    if target.has_userinfo or target.port not in {None, port}:
        raise BlockedDestination
    if target.is_ip:
        addresses = [target.hostname]
    else:
        if not target.suffix or "." not in target.hostname:
            raise BlockedDestination
        records = await anyio.getaddrinfo(
            target.hostname + ".", port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
        addresses = list(dict.fromkeys(record[4][0] for record in records))
    if not addresses or not all(_is_public(address) for address in addresses):
        raise BlockedDestination
    return addresses


async def _head(target: ParsedUrl) -> tuple[int, str | None]:
    tls = target.scheme == "https"
    port = 443 if tls else 80
    addresses = await _public_addresses(target, port)
    host = f"[{target.hostname}]" if ":" in target.hostname else target.hostname
    path = quote(target.path or "/", safe="/:@!$&'()*+,;=-._~%")
    if "?" in target.original.partition("#")[0]:
        path += "?" + quote(target.query, safe="/?:@!$&'()*+,;=-._~%")
    protocol = h11.Connection(h11.CLIENT, max_incomplete_event_size=_MAX_HEADER_BYTES)
    request = protocol.send(
        h11.Request(
            method="HEAD",
            target=path,
            headers=[
                ("Host", host),
                ("Connection", "close"),
                ("User-Agent", "Lynveris-Link-Preview/1.0"),
            ],
        )
    )
    # Connect to a checked numeric address. Keep the original host for TLS and HTTP.
    for address in addresses[:3]:
        try:
            with anyio.fail_after(1.8):
                stream = await anyio.connect_tcp(
                    address,
                    port,
                    tls=tls,
                    ssl_context=_SSL if tls else None,
                    tls_hostname=target.hostname if tls else None,
                )
        except (OSError, TimeoutError, anyio.BrokenResourceError):
            continue
        break
    else:
        raise OSError("Could not connect to a checked address")

    received = 0
    async with stream:
        await stream.send(request + protocol.send(h11.EndOfMessage()))
        while received < _MAX_HEADER_BYTES:
            chunk = await stream.receive(min(4096, _MAX_HEADER_BYTES - received))
            received += len(chunk)
            protocol.receive_data(chunk)
            while True:
                event = protocol.next_event()
                if isinstance(event, h11.Response):
                    locations = [value for name, value in event.headers if name == b"location"]
                    location = locations[0].decode("utf-8") if len(locations) == 1 else None
                    return event.status_code, location
                if event is h11.NEED_DATA:
                    break
                if not isinstance(event, h11.InformationalResponse):
                    raise h11.RemoteProtocolError("Expected response headers")
    raise h11.RemoteProtocolError("Response headers too large")


class RedirectTracer:
    def __init__(self):
        self._capacity = anyio.CapacityLimiter(8)

    async def trace(self, target: ParsedUrl) -> RedirectReport:
        steps: list[RedirectStep] = []
        seen: set[str] = set()
        try:
            with anyio.fail_after(7):
                async with self._capacity:
                    while len(steps) < _MAX_STEPS:
                        key = target.original.partition("#")[0]
                        if key in seen:
                            return RedirectReport(status="loop", steps=steps)
                        seen.add(key)
                        code, location = await _head(target)
                        steps.append(
                            RedirectStep(
                                hostname=target.hostname,
                                registered_domain=target.registered_domain,
                                scheme=target.scheme,
                                http_status=code,
                                warnings=[
                                    signal.title
                                    for signal in inspect_url(target).signals
                                    if signal.severity == "strong"
                                ],
                            )
                        )
                        if code not in _REDIRECTS:
                            status = "complete" if 200 <= code < 300 else "incomplete"
                            return RedirectReport(status=status, steps=steps)
                        if not location:
                            return RedirectReport(status="incomplete", steps=steps)
                        if (
                            len(location) > 4096
                            or any(char.isspace() or ord(char) < 32 for char in location)
                            or "\\" in location
                        ):
                            return RedirectReport(status="blocked", steps=steps)
                        target = parse_url(urljoin(target.original, location))
                    return RedirectReport(status="limit", steps=steps)
        except (BlockedDestination, UrlError):
            return RedirectReport(status="blocked", steps=steps)
        except TimeoutError:
            return RedirectReport(status="timeout", steps=steps)
        except (
            OSError,
            anyio.EndOfStream,
            anyio.BrokenResourceError,
            h11.ProtocolError,
            UnicodeError,
        ):
            return RedirectReport(status="incomplete", steps=steps)
