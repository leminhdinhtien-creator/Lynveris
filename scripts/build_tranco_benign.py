"""Build the benign "popular sites" dataset (Tranco + Vietnamese pages) for the v2 URL model.

    python -I -X utf8 scripts/build_tranco_benign.py data/tranco-5635N/top-1m.csv.zip \
        --crawl data/tranco-5635N/vn-crawl.jsonl \
        --splits data/phreshphish-splits-20261029-v1 --out data/tranco-benign-5635N-v1

Why: in the PhreshPhish training data a bare home page is phishing 11,148 times and benign
only 1,627 times, and only one benign .vn link exists. The model therefore learned that
"https://kenh14.vn/" looks like phishing. Popular domains from Tranco fix both gaps.

Rules:
* a domain is dropped if it appears in PhreshPhish validation (so validation stays unseen),
  if it hosts phishing in PhreshPhish train (label conflict), or if anyone can publish on it
  (free hosting, user-content platforms, link shorteners, resold registries);
* non-.vn domains: the 10,000 best ranked plus up to 60 per public suffix, home page only;
* .vn domains: all of them, the home page as reached plus up to 4 same-site links that the
  home page itself shows (see scripts/crawl_vn_benign.py);
* split by registered domain with a salted hash: 70% train, 15% validation, 15% test.
  The test file is evaluated once per model (scripts/eval_popular_test_v2.py keeps a lock).
"""

import argparse
import collections
import csv
import hashlib
import io
import json
import random
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from lynveris import lookalike  # noqa: E402
from lynveris.brand_registry import free_hosting_suffix, is_user_content_host  # noqa: E402
from lynveris.urls import SHORTENERS, UrlError, parse_url  # noqa: E402

SALT = "lynveris-tranco-split-v1"
PAGES_PER_VN_DOMAIN = 4


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered(url: str) -> str | None:
    try:
        return parse_url(url).registered_domain
    except UrlError:
        return None


def bucket(domain: str) -> str:
    x = int(hashlib.sha256(f"{SALT}:{domain}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "train" if x < 0.70 else "validation" if x < 0.85 else "test"


def shared_or_hosting(domain: str) -> bool:
    return bool(
        is_user_content_host(domain)
        or free_hosting_suffix(domain)
        or domain in SHORTENERS
        or lookalike.is_shortener(domain)
        or lookalike.is_shared_registry(domain)
    )


def pick_pages(domain: str, home: str, links: list[str]) -> list[str]:
    """Up to N links with different first path segments, chosen reproducibly per domain."""
    rng = random.Random(f"{SALT}:{domain}")
    candidates = []
    for url in links:
        parts = urlsplit(url)
        if parts.path in ("", "/") and not parts.query:
            continue
        if url.rstrip("/") == home.rstrip("/"):
            continue
        candidates.append(url)
    rng.shuffle(candidates)
    chosen, firsts = [], set()
    for url in candidates:
        first = urlsplit(url).path.strip("/").split("/", 1)[0]
        if first in firsts:
            continue
        firsts.add(first)
        chosen.append(url)
        if len(chosen) == PAGES_PER_VN_DOMAIN:
            break
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tranco_zip", type=Path)
    ap.add_argument("--crawl", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--top", type=int, default=10000)
    ap.add_argument("--per-suffix", type=int, default=60)
    args = ap.parse_args()
    if args.out.exists():
        sys.exit(f"{args.out} exists; a built dataset is never rebuilt in place.")

    with zipfile.ZipFile(args.tranco_zip) as z:
        tranco = list(csv.reader(io.TextIOWrapper(z.open("top-1m.csv"), encoding="utf-8")))

    val_domains, phish_domains = set(), set()
    for name in ("train", "validation"):  # the PhreshPhish test split is never opened
        for line in (args.splits / f"{name}.jsonl").open(encoding="utf8"):
            row = json.loads(line)
            d = registered(row["url"])
            if not d:
                continue
            if name == "validation":
                val_domains.add(d)
            elif row["label"] == 1:
                phish_domains.add(d)

    dropped = collections.Counter()
    eligible = []
    for rank, domain in tranco:
        domain = domain.strip().lower()
        try:
            p = parse_url(f"https://{domain}/")
        except UrlError:
            p = None
        if not p or p.registered_domain != domain:
            dropped["not_a_registered_domain"] += 1
        elif domain in val_domains:
            dropped["in_phreshphish_validation"] += 1
        elif domain in phish_domains:
            dropped["hosts_phishing_in_training"] += 1
        elif shared_or_hosting(domain):
            dropped["shared_hosting_or_shortener"] += 1
        else:
            eligible.append((int(rank), domain, p.suffix))

    crawl = {}
    for line in args.crawl.read_text(encoding="utf8").splitlines():
        if line.strip():
            row = json.loads(line)
            crawl[row["domain"]] = row

    records = []
    per_suffix = collections.Counter()
    non_vn = [e for e in eligible if not e[1].endswith(".vn")]
    chosen = set()
    for rank, domain, suffix in non_vn[: args.top]:
        chosen.add(domain)
        per_suffix[suffix] += 1
    for rank, domain, suffix in non_vn[args.top :]:
        if per_suffix[suffix] < args.per_suffix:
            chosen.add(domain)
            per_suffix[suffix] += 1
    for rank, domain, suffix in non_vn:
        if domain not in chosen:
            continue
        www = int(hashlib.sha256(f"{SALT}:www:{domain}".encode()).hexdigest()[:2], 16) % 2
        url = f"https://{'www.' if www else ''}{domain}/"
        records.append(
            {"url": url, "label": 0, "domain": domain, "rank": rank, "segment": "global"}
            | {"kind": "home"}
        )

    vn_stats = collections.Counter()
    for rank, domain, suffix in eligible:
        if not domain.endswith(".vn"):
            continue
        row = crawl.get(domain) or {}
        final = row.get("final_url")
        on_site = final and registered(final) == domain and (row.get("status") or 0) < 400
        home = final if on_site else f"https://{domain}/"
        base = {"label": 0, "domain": domain, "rank": rank, "segment": "vn"}
        records.append({"url": home, **base, "kind": "home"})
        pages = pick_pages(domain, home, row.get("links") or []) if on_site else []
        vn_stats["domains"] += 1
        vn_stats["with_pages"] += bool(pages)
        for url in pages:
            records.append({"url": url, **base, "kind": "page"})

    splits = {"train": [], "validation": [], "test": []}
    for r in records:
        r["source"] = "tranco:5635N" + ("+homepage-crawl" if r["kind"] == "page" else "")
        splits[bucket(r["domain"])].append(r)

    args.out.mkdir(parents=True)
    counts = {}
    for name, rows in splits.items():
        path = args.out / f"{name}.jsonl"
        path.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf8"
        )
        counts[name] = {
            "rows": len(rows),
            "domains": len({r["domain"] for r in rows}),
            "by_segment": dict(collections.Counter(f"{r['segment']}/{r['kind']}" for r in rows)),
            "sha256": sha(path),
        }
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tranco_list_id": "5635N",
        "tranco_zip_sha256": sha(args.tranco_zip),
        "crawl_sha256": sha(args.crawl),
        "phreshphish_train_sha256": sha(args.splits / "train.jsonl"),
        "phreshphish_validation_sha256": sha(args.splits / "validation.jsonl"),
        "phreshphish_test_opened": False,
        "label": "benign (popular domains); Tranco is a popularity list, so a few malicious "
        "domains may remain; it is not a guarantee of safety",
        "selection": {"top_non_vn": args.top, "per_suffix_non_vn": args.per_suffix},
        "dropped": dict(dropped),
        "vn": dict(vn_stats),
        "split": {"salt": SALT, "train": 0.70, "validation": 0.15, "test": 0.15},
        "files": counts,
        "test_policy": "evaluated once per model by scripts/eval_popular_test_v2.py",
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()
