"""One-time false-alarm check on the held-out popular-sites test split (Tranco + VN pages).

    python -X utf8 scripts/eval_popular_test_v2.py data/tranco-benign-5635N-v1 \
        artifacts/model-url-v2 [--compare DIR ...] [--v1 DIR]

The test split holds domains that no model saw in training or threshold selection. All its
links are benign (popular sites), so the numbers are false-alarm rates only; recall is measured
separately (scripts/eval_prospective_v2.py). The report is written next to the model with the
model's sha256; for the same model the script refuses to run again.

Two levels are reported:
* the URL model alone (caution / high alert rate);
* the whole verdict with no network: URL rules + look-alike rules + model, no domain age,
  no blacklists, no sandbox. That is the hardest case for the rules (nothing can vouch for a
  domain), so it is an upper bound on the offline false-alarm rate.
"""

import argparse
import asyncio
import collections
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from lynveris.ai_analyzer import synthesize_deep_url_verdict  # noqa: E402
from lynveris.model import UrlModel  # noqa: E402
from lynveris.model_v2 import UrlModelV2  # noqa: E402
from lynveris.urls import UrlError, inspect_url, parse_url  # noqa: E402
from lynveris.v2_router import _url_info_dict  # noqa: E402

NO_COMMUNITY = {"approved_reports_count": 0, "pending_reports_count": 0, "summary": ""}


def model_rates(model: UrlModelV2, rows: list[dict]) -> dict:
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        p = model.predict(r["url"])
        for key in (r["segment"], f"{r['segment']}/{r['kind']}", "all"):
            c = out[key]
            c["n"] += 1
            c["caution_or_high"] += p["level"] != "none"
            c["high"] += p["level"] == "high"
            c["low_support"] += bool(p.get("low_support"))
    return {
        k: {
            "n": c["n"],
            "alert_rate_caution": c["caution_or_high"] / c["n"],
            "alert_rate_high": c["high"] / c["n"],
            "low_support": c["low_support"],
        }
        for k, c in sorted(out.items())
    }


async def verdicts(model: UrlModelV2, rows: list[dict]) -> tuple[dict, list]:
    out = collections.defaultdict(collections.Counter)
    flagged = []
    for r in rows:
        try:
            p = parse_url(r["url"])
        except UrlError:
            continue
        info = _url_info_dict(p)
        res = await synthesize_deep_url_verdict(
            initial_url_info=info,
            final_url_info=info,
            url_signals=[s.model_dump() for s in inspect_url(p).signals],
            sandbox={"status": "disabled"},
            tls_info={"status": "skipped"},
            domain_info={},
            threat_initial={"status": "skipped"},
            threat_final=None,
            model_initial=model.predict(r["url"]),
            model_final=None,
            community_initial=NO_COMMUNITY,
            community_final=None,
            multi_intel=None,
        )
        for key in (r["segment"], "all"):
            out[key]["n"] += 1
            out[key][res["verdict"]] += 1
        if res["verdict"] == "high":
            flagged.append([r["url"], res["risk_score"]])
    rates = {
        k: {"n": c["n"], **{v: c[v] / c["n"] for v in ("no_signs", "caution", "high")}}
        for k, c in sorted(out.items())
    }
    return rates, flagged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset_dir", type=Path)
    ap.add_argument("model_dir", type=Path)
    ap.add_argument("--compare", type=Path, action="append", default=[])
    ap.add_argument("--v1", type=Path, default=Path("artifacts/model-phreshphish-v1"))
    args = ap.parse_args()

    model = UrlModelV2(args.model_dir)
    if not model.ready:
        sys.exit(f"v2 model not ready: {model.reason}")
    sha = model.manifest["sha256"]
    out = args.model_dir / "popular-test-report.json"
    if out.exists() and json.loads(out.read_text(encoding="utf8")).get("model_sha256") == sha:
        sys.exit(f"Already evaluated this model ({out}); refusing to run again.")
    test_path = args.dataset_dir / "test.jsonl"
    rows = [json.loads(x) for x in test_path.read_text(encoding="utf8").splitlines() if x]

    report = {
        "model_sha256": sha,
        "model_version": model.manifest["version"],
        "dataset": str(args.dataset_dir),
        "test_sha256": hashlib.sha256(test_path.read_bytes()).hexdigest(),
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "links": len(rows),
        "model": model_rates(model, rows),
    }
    report["offline_verdict"], report["offline_high_examples"] = asyncio.run(verdicts(model, rows))
    report["offline_high_examples"] = report["offline_high_examples"][:40]
    for directory in args.compare:
        other = UrlModelV2(directory)
        if other.ready:
            report[f"compare:{directory.name}"] = model_rates(other, rows)
    if args.v1.exists():
        v1 = UrlModel(str(args.v1))
        c = collections.Counter()
        for r in rows:
            q = v1.predict(r["url"])
            if q.status == "ready":
                c[r["segment"]] += 1
                c[f"{r['segment']}:alert"] += bool(q.alert)
        report["compare:v1"] = {
            s: {"n": c[s], "alert_rate": c[f"{s}:alert"] / c[s]} for s in ("global", "vn") if c[s]
        }
    report["limits"] = (
        "benign-only popular domains: false-alarm rates, no recall; Tranco may contain a few "
        "malicious domains; three registry entries and two look-alike rule fixes were made after "
        "reviewing rule hits on the whole Tranco top list, so the offline verdict numbers are "
        "slightly optimistic, while the model numbers are not (no test domain was trained on)"
    )
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
