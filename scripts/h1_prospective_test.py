"""One-time prospective H1 test, following artifacts/h1-prospective-20261218/protocol.md.

    python -X utf8 scripts/h1_prospective_test.py \
        --feed data/h1-prospective-20261218-v1/openphish/feed.txt \
        --tranco-zip data/h1-prospective-20261218-v1/tranco/top-1m.csv.zip \
        --tranco-id <list id> --out artifacts/h1-prospective-20261218

Phishing links: today's OpenPhish public feed. Benign links: home pages of domains that are in
today's Tranco list but not in list 5635N (never seen by model v2.1 or by the rules).
Baseline: Google Safe Browsing looked up right after the feed was received.
Lynveris: Google Safe Browsing OR model v2.1 at its frozen "caution" threshold.
Runs once: refuses if a report already exists or if the protocol file was changed.
"""

import argparse
import asyncio
import csv
import hashlib
import io
import json
import math
import random
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from build_tranco_benign import shared_or_hosting  # noqa: E402
from lynveris.config import Settings  # noqa: E402
from lynveris.model_v2 import UrlModelV2  # noqa: E402
from lynveris.threats import GoogleSafeBrowsing  # noqa: E402
from lynveris.urls import UrlError, parse_url  # noqa: E402

MODEL_SHA = "8531b563e19ed85589301ebd7873c02fabb0abd1e6cc36d2846fa67a7ad6c6a4"
SEED = "lynveris-h1-20261218"
N_BENIGN = 2000
MIN_POSITIVES = 200
OLD_FEED = ROOT / "data/prospective-openphish-google-20261029-v1/feed.txt"
OLD_TRANCO = ROOT / "data/tranco-5635N/top-1m.csv.zip"
SPLITS = ROOT / "data/phreshphish-splits-20261029-v1"
BAD = {"quota", "error", "timeout", "not_configured"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def tranco_domains(path: Path) -> list:
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        rows = csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8"))
        return [(int(r[0]), r[1].strip().lower()) for r in rows if len(r) >= 2]


def registered(url: str):
    try:
        return parse_url(url).registered_domain
    except UrlError:
        return None


def build_inputs(feed: Path, tranco_zip: Path, dropped: Counter):
    old_feed = set(OLD_FEED.read_text(encoding="utf8").split())
    seen_urls, val_domains, phish_domains = set(), set(), set()
    for name in ("train", "validation"):  # the PhreshPhish test split is never opened
        for line in (SPLITS / f"{name}.jsonl").open(encoding="utf8"):
            row = json.loads(line)
            seen_urls.add(row["url"])
            d = registered(row["url"])
            if not d:
                continue
            if name == "validation":
                val_domains.add(d)
            elif row["label"] == 1:
                phish_domains.add(d)

    positives = []
    for url in dict.fromkeys(x.strip() for x in feed.read_text(encoding="utf8").splitlines()):
        if not url:
            continue
        if url in old_feed:
            dropped["phish_in_feed_20261029"] += 1
            continue
        if url in seen_urls:
            dropped["phish_in_phreshphish_train_or_validation"] += 1
            continue
        try:
            p = parse_url(url)
        except UrlError:
            dropped["phish_unsupported"] += 1
            continue
        positives.append({"url": url, "fetch_url": p.fetch_url, "label": 1})

    old = {d for _, d in tranco_domains(OLD_TRANCO)}
    eligible = []
    for rank, domain in tranco_domains(tranco_zip):
        if domain in old:
            continue
        try:
            p = parse_url(f"https://{domain}/")
        except UrlError:
            p = None
        if not p or p.registered_domain != domain:
            dropped["benign_not_registered_domain"] += 1
        elif domain in val_domains or domain in phish_domains:
            dropped["benign_in_phreshphish"] += 1
        elif shared_or_hosting(domain):
            dropped["benign_shared_hosting_or_shortener"] += 1
        else:
            eligible.append((rank, domain))
    eligible.sort()
    benign_pool = len(eligible)
    sample = random.Random(SEED).sample(eligible, min(N_BENIGN, len(eligible)))
    benign = []
    for rank, domain in sorted(sample):
        www = random.Random(f"{SEED}:www:{domain}").random() < 0.5
        url = f"https://{'www.' if www else ''}{domain}/"
        benign.append(
            {"url": url, "fetch_url": parse_url(url).fetch_url, "label": 0, "rank": rank}
        )
    return positives, benign, benign_pool


async def lookup_all(gsb: GoogleSafeBrowsing, rows: list) -> bool:
    """Fills row['gsb'] / row['gsb_checked_at']; returns False if quota was hit."""

    async def one(row):
        for attempt in range(2):
            res = await gsb.check(row["fetch_url"])
            if res.status == "quota":
                row["gsb"] = "quota"
                return
            if res.status not in BAD:
                break
            await asyncio.sleep(2)
        row["gsb"] = res.status
        row["gsb_checked_at"] = res.checked_at.isoformat() if res.checked_at else now()

    for i in range(0, len(rows), 16):
        await asyncio.gather(*(one(r) for r in rows[i : i + 16]))
        if any(r.get("gsb") == "quota" for r in rows[i : i + 16]):
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", type=Path, required=True)
    ap.add_argument("--feed-received-at", required=True)
    ap.add_argument("--tranco-zip", type=Path, required=True)
    ap.add_argument("--tranco-id", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    report_path = args.out / "report.json"
    if report_path.exists():
        sys.exit(f"{report_path} exists; this test runs once.")
    protocol = args.out / "protocol.md"
    expected = (args.out / "protocol.sha256").read_text().split()[0]
    if sha(protocol) != expected:
        sys.exit("protocol.md changed after it was frozen; refusing to run.")

    model = UrlModelV2(ROOT / "artifacts/model-url-v2")
    if not model.ready or model.manifest["sha256"] != MODEL_SHA:
        sys.exit("model v2.1 not ready or not the frozen one")
    settings = Settings()
    if not settings.google_api_key:
        sys.exit("Google Safe Browsing key not configured")

    dropped = Counter()
    positives, benign, benign_pool = build_inputs(args.feed, args.tranco_zip, dropped)
    rows = positives + benign
    started = now()
    gsb = GoogleSafeBrowsing(settings.google_api_key)
    ok = asyncio.run(lookup_all(gsb, rows))  # phishing first, closest to feed receipt
    finished = now()
    for r in rows:
        pred = model.predict(r["url"])
        r["model_score"] = pred.get("score")
        r["model_level"] = pred.get("level", "none")
        r["model_status"] = pred.get("status")

    with (args.out / "observations.jsonl").open("x", encoding="utf8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    errors = [r for r in rows if r.get("gsb") in BAD or r["model_status"] != "ready"]
    valid = [r for r in rows if r not in errors]
    P = [r for r in valid if r["label"] == 1]
    N = [r for r in valid if r["label"] == 0]
    gsb_hit = lambda r: r["gsb"] == "detected"  # noqa: E731
    model_hit = lambda r: r["model_level"] != "none"  # noqa: E731
    base_tp = sum(map(gsb_hit, P))
    lyn_tp = sum(gsb_hit(r) or model_hit(r) for r in P)
    gain_k = lyn_tp - base_tp
    fp = sum(gsb_hit(r) or model_hit(r) for r in N)
    unknown_to_gsb = [r for r in P if not gsb_hit(r)]
    error_share = len(errors) / len(rows) if rows else 1.0
    run_valid = ok and len(P) >= MIN_POSITIVES and error_share <= 0.05

    gain = gain_k / len(P) if P else None
    fpr = fp / len(N) if N else None
    report = {
        "protocol_sha256": expected,
        "model_sha256": MODEL_SHA,
        "model_caution_threshold": model.manifest["thresholds"]["caution"],
        "feed_received_at": args.feed_received_at,
        "feed_sha256": sha(args.feed),
        "tranco_list_id": args.tranco_id,
        "tranco_zip_sha256": sha(args.tranco_zip),
        "lookups_started_at": started,
        "lookups_finished_at": finished,
        "observations_sha256": sha(args.out / "observations.jsonl"),
        "dropped_before_test": dict(dropped),
        "benign_pool_new_domains": benign_pool,
        "excluded_lookup_or_model_errors": len(errors),
        "quota_hit": not ok,
        "run_valid": run_valid,
        "phishing": {
            "n": len(P),
            "gsb_detected": base_tp,
            "recall_gsb_only": base_tp / len(P) if P else None,
            "recall_gsb_ci95": wilson(base_tp, len(P)),
            "lynveris_detected": lyn_tp,
            "recall_lynveris": lyn_tp / len(P) if P else None,
            "recall_lynveris_ci95": wilson(lyn_tp, len(P)),
            "gain_points": gain * 100 if gain is not None else None,
            "gain_ci95_points": [x * 100 for x in wilson(gain_k, len(P))] if P else None,
            "model_alone_detected": sum(map(model_hit, P)),
            "not_in_gsb_at_lookup": len(unknown_to_gsb),
            "model_detected_among_not_in_gsb": sum(map(model_hit, unknown_to_gsb)),
        },
        "benign": {
            "n": len(N),
            "false_alarms_lynveris": fp,
            "fpr_lynveris": fpr,
            "fpr_ci95": wilson(fp, len(N)),
            "gsb_flagged": sum(map(gsb_hit, N)),
            "model_flagged": sum(map(model_hit, N)),
        },
        "h1_gain_met": gain is not None and gain >= 0.30,
        "h1_fpr_met": fpr is not None and fpr <= 0.05,
    }
    report["h1_confirmed_this_run"] = (
        run_valid and report["h1_gain_met"] and report["h1_fpr_met"]
    )
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
