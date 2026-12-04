"""Download public lists at fixed URLs and compare hostnames locally."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import anyio
import httpx

from .schemas import ThreatResult
from .urls import parse_url

DOMAIN = re.compile(
    r"(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
)
MAX_BYTES = 12 * 1024 * 1024


@dataclass(frozen=True)
class Feed:
    name: str
    endpoint: str
    about: str
    interval: timedelta
    max_age: timedelta
    include_subdomains: bool


CERT = Feed(
    "CERT Polska",
    "https://hole.cert.pl/domains/v2/domains.txt",
    "https://cert.pl/en/warning-list/",
    timedelta(minutes=5),
    timedelta(days=1),
    True,
)
ARMY = Feed(
    "Phishing Army",
    "https://phishing.army/download/phishing-army-domains.txt",
    "https://phishing.army/sources/",
    timedelta(hours=1),
    timedelta(hours=12),
    False,
)


def read_domains(body):
    entries = set()
    invalid = 0
    for line in body.decode("utf-8-sig").splitlines():
        value = line.strip().lower()
        if not value or value.startswith(("#", "!")):
            continue
        if not value.isascii():
            try:
                value = value.encode("idna").decode("ascii")
            except UnicodeError:
                invalid += 1
                continue
        if DOMAIN.fullmatch(value):
            entries.add(value)
        else:
            invalid += 1
    if not entries or invalid > max(2, len(entries) // 100):
        raise ValueError("Invalid domain list")
    return entries


class DomainFeed:
    def __init__(self, spec, *, transport=None):
        self.spec = spec
        self.SOURCE = spec.name
        self.transport = transport
        self.domains = set()
        self.expires = self.received = self.modified = None
        self.etag = None
        self.failure = "error"
        self.first_attempt = asyncio.Event()

    def clear_cache(self):
        # Only publisher data is held. There is no user URL cache to clear.
        pass

    async def refresh(self):
        headers = {"User-Agent": "Lynveris academic domain checker/1.3"}
        if self.etag:
            headers["If-None-Match"] = self.etag
        try:
            with anyio.fail_after(48):
                async with httpx.AsyncClient(
                    transport=self.transport, timeout=12, trust_env=False
                ) as client:
                    async with client.stream(
                        "GET", self.spec.endpoint, headers=headers
                    ) as response:
                        now = datetime.now(timezone.utc)
                        if response.status_code == 429:
                            self.failure = "quota"
                            return
                        if response.status_code == 304 and self.domains:
                            changed = self.modified
                        else:
                            response.raise_for_status()
                            body = bytearray()
                            async for chunk in response.aiter_bytes(chunk_size=65536):
                                if len(body) + len(chunk) > MAX_BYTES:
                                    raise ValueError("Oversized list")
                                body.extend(chunk)
                            changed = (
                                parsedate_to_datetime(response.headers["last-modified"])
                                if "last-modified" in response.headers
                                else None
                            )
                            if changed is None and self.spec == ARMY:
                                stamp = re.search(rb"(?m)^# Generated:\s*([^\r\n]+)", body[:4096])
                                if stamp:
                                    changed = datetime.fromisoformat(
                                        stamp[1].decode().strip().replace("Z", "+00:00")
                                    )
                            entries = await asyncio.to_thread(read_domains, body)
                        now = datetime.now(timezone.utc)
                        if (
                            changed is None
                            or changed.tzinfo is None
                            or changed > now + timedelta(minutes=5)
                        ):
                            raise ValueError("Unverified publication time")
                        expires = min(now + self.spec.interval, changed + self.spec.max_age)
                        if expires <= now:
                            raise ValueError("Expired publication")
                        if response.status_code != 304:
                            self.domains, self.etag = entries, response.headers.get("etag")
                        self.received, self.modified, self.expires = now, changed, expires
                        self.failure = None
        except (httpx.TimeoutException, TimeoutError):
            self.failure = "timeout"
        except (httpx.HTTPError, ValueError, TypeError, OverflowError):
            self.failure = "error"
        finally:
            self.first_attempt.set()

    async def maintain(self):
        while True:
            await self.refresh()
            # Refresh ahead of expiry; on failure old results expire normally.
            await asyncio.sleep(60 if self.failure else self.spec.interval.total_seconds() * 0.85)

    async def check(self, url):
        if not self.first_attempt.is_set():
            try:
                await asyncio.wait_for(self.first_attempt.wait(), timeout=2)
            except asyncio.TimeoutError:
                return ThreatResult(
                    source=self.SOURCE, status="timeout", checked_at=datetime.now(timezone.utc)
                )
        now = datetime.now(timezone.utc)
        if not self.expires or self.expires <= now:
            return ThreatResult(source=self.SOURCE, status=self.failure or "error", checked_at=now)
        p = parse_url(url)
        host = p.hostname
        matched = host in self.domains and not p.is_ip and bool(p.registered_domain)
        if self.spec.include_subdomains and p.registered_domain:
            while not matched and host != p.registered_domain and "." in host:
                host = host.split(".", 1)[1]
                matched = host in self.domains
        return ThreatResult(
            source=self.SOURCE,
            status="detected" if matched else "not_found",
            categories=["PHISHING_DOMAIN"] if matched else [],
            checked_at=now,
            expires_at=self.expires,
            feed_received_at=self.received,
            cached=True,
            attribution=self.SOURCE if matched else None,
            advisory_url=self.spec.about if matched else None,
        )
