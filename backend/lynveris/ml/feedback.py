"""Export admin-approved labels for training the v2 URL model.

    python -m lynveris.ml.feedback export --out data/feedback/labels.jsonl

Reads the community database named by ``LYNVERIS_COMMUNITY_DATABASE_URL`` (same as the API).
Only rows an admin approved are exported: "this result is wrong" corrections from the app
and real (non-demo) URL scam reports. The file then goes to
``python -m lynveris.ml.train_v2 --feedback data/feedback/labels.jsonl --promote``.
"""

import argparse
import json
from pathlib import Path

from ..community_db import community_engine, export_training_labels, init_community_db
from ..config import Settings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--out", type=Path, default=Path("data/feedback/labels.jsonl"))
    ex.add_argument("--database-url", default=None)
    args = ap.parse_args()

    url = args.database_url or Settings().community_database_url
    engine = community_engine(url)
    init_community_db(engine, seed_demo=False)
    rows = export_training_labels(engine)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    scams = sum(r["label"] for r in rows)
    print(f"Exported {len(rows)} labels ({scams} scam, {len(rows) - scams} safe) to {args.out}")


if __name__ == "__main__":
    main()
