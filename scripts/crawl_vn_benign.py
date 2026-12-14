"""Collect real same-site links from the home pages of the Vietnamese domains in a Tranco list.

    python -I -X utf8 scripts/crawl_vn_benign.py data/tranco-5635N/top-1m.csv.zip \
        data/tranco-5635N/vn-crawl.jsonl

Why: the Tranco list only has domain names. Training on home pages alone would teach the model
"short link = safe", so for each .vn domain the home page is fetched ONCE and the links it
already shows to every visitor are kept (only links on the same registered domain).

The fetched HTML is untrusted data: it is parsed for <a href> only, never executed or stored.
One GET per domain (plus redirects), 1.5 MB cap, 10 s timeout, 24 domains at a time.
"""

import argparse
import asyncio
import csv
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from lynveris.urls import UrlError, parse_url  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; LynverisResearch/2.1; +dataset collection, home page only)"
MAX_BYTES = 1_500_000
MAX_LINKS = 80


class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and len(self.hrefs) < 2000:
            for k, v in attrs:
                if k == "href" and v:
                    self.hrefs.append(v.strip())


def registered(url: str) -> str | None:
    try:
        return parse_url(url).registered_domain
    except UrlError:
        return None


def same_site_links(base: str, html: str, domain: str) -> list[str]:
    parser = _Anchors()
    try:
        parser.feed(html)
    except Exception:  # malformed markup: keep what was parsed
        pass
    out, seen = [], set()
    for href in parser.hrefs:
        if href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        url = urljoin(base, href).split("#", 1)[0]
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or len(url) > 300 or url in seen:
            continue
        if registered(url) != domain:
            continue
        seen.add(url)
        out.append(url)
        if len(out) >= MAX_LINKS:
            break
    return out


async def fetch(client: httpx.AsyncClient, domain: str, rank: int) -> dict:
    row = {"domain": domain, "rank": rank, "final_url": None, "status": None, "links": []}
    for start in (f"https://{domain}/", f"http://{domain}/"):
        try:
            async with client.stream("GET", start) as r:
                row["status"] = r.status_code
                row["final_url"] = str(r.url)
                ctype = r.headers.get("content-type", "")
                if r.status_code >= 400 or "html" not in ctype:
                    row["error"] = f"status {r.status_code} {ctype[:40]}"
                    return row
                body = b""
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) >= MAX_BYTES:
                        break
                html = body.decode(r.encoding or "utf-8", errors="replace")
            final_domain = registered(row["final_url"])
            row["redirected_off_site"] = final_domain != domain
            if final_domain == domain:
                row["links"] = same_site_links(row["final_url"], html, domain)
            row.pop("error", None)
            return row
        except (httpx.HTTPError, UnicodeError, LookupError, ValueError) as exc:
            row["error"] = type(exc).__name__
    return row


async def crawl(domains: list[tuple[str, int]], out: Path, concurrency: int) -> None:
    done = set()
    if out.exists():
        done = {json.loads(x)["domain"] for x in out.read_text(encoding="utf8").splitlines() if x}
    todo = [(d, r) for d, r in domains if d not in done]
    print(f"{len(domains)} domains, {len(done)} already done, {len(todo)} to fetch", flush=True)
    sem = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=0)
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT, "Accept-Language": "vi,en;q=0.5"},
        timeout=httpx.Timeout(10.0),
        follow_redirects=True,
        max_redirects=5,
        verify=False,  # many small .vn sites have broken chains; nothing is sent, only read
        limits=limits,
    ) as client:
        fh = out.open("a", encoding="utf8")

        async def one(d, r):
            async with sem:
                try:
                    row = await asyncio.wait_for(fetch(client, d, r), timeout=25)
                except asyncio.TimeoutError:
                    row = {"domain": d, "rank": r, "error": "timeout", "links": []}
            row["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()

        tasks = [asyncio.create_task(one(d, r)) for d, r in todo]
        try:
            for i, t in enumerate(asyncio.as_completed(tasks), 1):
                await t
                if i % 200 == 0:
                    print(f"{i}/{len(todo)}", flush=True)
        finally:
            fh.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tranco_zip", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--concurrency", type=int, default=24)
    args = ap.parse_args()
    with zipfile.ZipFile(args.tranco_zip) as z:
        rows = list(csv.reader(io.TextIOWrapper(z.open("top-1m.csv"), encoding="utf-8")))
    domains = [(d.lower(), int(r)) for r, d in rows if d.lower().endswith(".vn")]
    asyncio.run(crawl(domains, args.out, args.concurrency))
    lines = [json.loads(x) for x in args.out.read_text(encoding="utf8").splitlines() if x]
    ok = sum(1 for x in lines if x.get("links"))
    print(f"finished: {len(lines)} rows, {ok} with same-site links")


if __name__ == "__main__":
    main()
