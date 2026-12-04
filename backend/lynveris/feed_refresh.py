"""Refresh the verified PhishTank export atomically. No user URL is sent."""

import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .phishtank import _MAX_BYTES, _read_snapshot

ENDPOINT = "https://data.phishtank.com/data/online-valid.csv"
CDN_HOST = "cdn.phishtank.com"
CDN_PATH = "/datadumps/verified_online.csv"


def download(destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as temp:
        temporary = Path(temp.name)
    headers = {"User-Agent": "Lynveris academic URL checker/1.0"}
    try:
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False) as client:
            with client.stream("GET", ENDPOINT, headers=headers) as response:
                if response.is_redirect:
                    url = httpx.URL(response.headers["location"])
                    if (
                        url.scheme != "https"
                        or url.host != CDN_HOST
                        or url.path != CDN_PATH
                        or url.port not in (None, 443)
                        or url.userinfo
                    ):
                        raise ValueError("Unexpected PhishTank CDN redirect")
                else:
                    _save(response, temporary)
                    url = None
            if url is not None:
                with client.stream("GET", url, headers=headers) as response:
                    _save(response, temporary)
        now = datetime.now(timezone.utc)
        records, expiry = _read_snapshot(temporary, now)
        if expiry <= now:
            raise ValueError("The PhishTank export has expired")
        temporary.replace(destination)
        return records, expiry
    finally:
        temporary.unlink(missing_ok=True)


def _save(response: httpx.Response, target: Path):
    if response.status_code != 200:
        raise ValueError(f"PhishTank returned HTTP {response.status_code}")
    size = 0
    with target.open("wb") as stream:
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > _MAX_BYTES:
                raise ValueError("PhishTank export exceeds size limit")
            stream.write(chunk)
