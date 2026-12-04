"""Optional exact-URL lookup against a local PhishTank verified-online CSV export."""

import csv
import hashlib
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .schemas import ThreatResult
from .urls import UrlError, parse_url

_MAX_BYTES = 16 * 1024 * 1024
_MAX_AGE = timedelta(hours=24)
_FIELDS = {"url", "verified", "verification_time", "online"}


def _url_digest(url: str) -> bytes:
    p = parse_url(url)
    authority = urlsplit(url).netloc
    if not p.has_userinfo:
        authority = authority.lower()
        default_port = 443 if p.scheme == "https" else 80
        if p.port == default_port:
            authority = authority.rsplit(":", 1)[0]
    # HTTP's empty path and default port are equivalent. Preserve credentials,
    # path case, escape sequences and the full query, including an empty query.
    query = f"?{p.query}" if "?" in url.partition("#")[0] else ""
    key = f"{p.scheme}://{authority}{p.path or '/'}{query}"
    return hashlib.sha256(key.encode()).digest()


def _read_snapshot(path: Path, now: datetime) -> tuple[set[bytes], datetime]:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise ValueError("PhishTank snapshot exceeds size limit")
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if not _FIELDS.issubset(rows.fieldnames or ()):
        raise ValueError("Unexpected PhishTank CSV fields")
    hashes = set()
    latest = None
    for row in rows:
        if row["verified"] != "yes" or row["online"] != "yes":
            continue
        verified_at = datetime.fromisoformat(
            (row["verification_time"] or "").replace("Z", "+00:00")
        )
        if verified_at.tzinfo is None or verified_at > now + timedelta(minutes=5):
            raise ValueError("Invalid PhishTank verification time")
        try:
            digest = _url_digest(row["url"] or "")
        except UrlError:
            continue
        hashes.add(digest)
        latest = verified_at if latest is None else max(latest, verified_at)
    if latest is None:
        raise ValueError("PhishTank snapshot contains no supported verified URLs")
    return hashes, min(latest, now) + _MAX_AGE


class PhishTankSnapshot:
    SOURCE = "PhishTank"
    ADVISORY = "https://www.phishtank.org/faq.php"

    def __init__(self, path: str):
        self._hashes: set[bytes] = set()
        self._expires_at: datetime | None = None
        try:
            self._hashes, self._expires_at = _read_snapshot(Path(path), datetime.now(timezone.utc))
        except (OSError, csv.Error, ValueError, OverflowError):
            # A broken export is an unavailable source. Never log any CSV content.
            pass

    def refresh(self, path):
        from .feed_refresh import download

        self._hashes, self._expires_at = download(Path(path))

    def clear_cache(self):
        # This immutable snapshot contains only public source records, no user queries.
        pass

    async def check(self, url: str) -> ThreatResult:
        now = datetime.now(timezone.utc)
        if self._expires_at is None or self._expires_at <= now:
            return ThreatResult(source=self.SOURCE, status="error", checked_at=now)
        match = _url_digest(url) in self._hashes
        return ThreatResult(
            source=self.SOURCE,
            status="detected" if match else "not_found",
            checked_at=now,
            expires_at=self._expires_at,
            categories=["PHISHING"] if match else [],
            attribution="PhishTank (CSV đã xác minh)" if match else None,
            advisory_url=self.ADVISORY if match else None,
        )
