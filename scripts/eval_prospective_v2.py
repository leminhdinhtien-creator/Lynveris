"""One-time prospective check of the frozen v2 model on a later, independent phishing feed.

    python -X utf8 scripts/eval_prospective_v2.py \
        data/prospective-openphish-google-20261029-v1 artifacts/model-url-v2 [--v1 DIR]

The feed (OpenPhish, received 2026-10-29) was collected after the training data and was never
used to build, select or tune v2. It holds phishing links only, so it measures the detection
rate (recall) and nothing about false alarms. The report is written next to the model with
the model's sha256; if a report for that exact model exists, the script refuses to run again,
so the number cannot be "improved" by re-running.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from lynveris.model import UrlModel  # noqa: E402
from lynveris.model_v2 import UrlModelV2  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("feed_dir", type=Path)
    ap.add_argument("model_dir", type=Path)
    ap.add_argument("--v1", type=Path, default=Path("artifacts/model-phreshphish-v1"))
    args = ap.parse_args()

    model = UrlModelV2(args.model_dir)
    if not model.ready:
        sys.exit(f"v2 model not ready: {model.reason}")
    sha = model.manifest["sha256"]
    out = args.model_dir / "prospective-report.json"
    if out.exists() and json.loads(out.read_text(encoding="utf8")).get("model_sha256") == sha:
        sys.exit(f"Already evaluated this model ({out}); refusing to run again.")

    obs_path = args.feed_dir / "observations.jsonl"
    rows = [json.loads(x) for x in obs_path.read_text(encoding="utf8").splitlines() if x.strip()]
    rows = [r for r in rows if r.get("label") == 1]
    v1 = UrlModel(str(args.v1)) if args.v1.exists() else None

    counts = {"caution_or_high": 0, "high": 0, "low_support": 0, "v1_alert": 0, "v1_ready": 0}
    for r in rows:
        p = model.predict(r["url"])
        counts["caution_or_high"] += p["level"] != "none"
        counts["high"] += p["level"] == "high"
        counts["low_support"] += bool(p.get("low_support"))
        if v1 is not None:
            q = v1.predict(r["url"])
            if q.status == "ready":
                counts["v1_ready"] += 1
                counts["v1_alert"] += bool(q.alert)
    n = len(rows)
    report = {
        "model_sha256": sha,
        "model_version": model.manifest["version"],
        "feed": str(args.feed_dir),
        "feed_sha256": hashlib.sha256(obs_path.read_bytes()).hexdigest(),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "positives": n,
        "v2_detection_rate_caution_threshold": counts["caution_or_high"] / n if n else None,
        "v2_detection_rate_high_threshold": counts["high"] / n if n else None,
        "v2_low_support_links": counts["low_support"],
        "v1_detection_rate": counts["v1_alert"] / counts["v1_ready"]
        if counts["v1_ready"]
        else None,
        "v1_scored": counts["v1_ready"],
        "limits": "phishing-only feed: no false-positive rate; single snapshot; not a guarantee",
    }
    out.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
