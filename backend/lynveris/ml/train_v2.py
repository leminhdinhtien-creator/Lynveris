"""Train, validate and (only if better) promote the v2 URL model.

    python -m lynveris.ml.train_v2 --splits data/phreshphish-splits-20261029-v1 \
        --extra data/tranco-benign-5635N-v1 --out artifacts/model-url-v2 \
        [--feedback data/feedback/labels.jsonl] [--promote]

Rules this script keeps:

* reads ``train.jsonl`` and ``validation.jsonl`` only; any test split is never opened;
* the n-gram views are stacked with out-of-fold scores grouped by registered domain, so the
  boosted model never sees a view score computed on the URL it is learning;
* both thresholds are picked on validation (false-positive rate <= 3% and <= 1%);
* ``--extra`` datasets (e.g. popular Tranco domains and Vietnamese pages, built by
  ``scripts/build_tranco_benign.py``) add their ``train.jsonl`` to training; their
  ``validation.jsonl`` adds a constraint: each segment (global / vn) must also stay under the
  same false-positive rate, so a threshold is the strictest of all constraints. Their
  ``test.jsonl`` is never read here;
* champion/challenger: the current model is re-scored under the SAME validation protocol and
  the new one replaces it only when its recall at the caution threshold is not lower, unless
  ``--force`` is given;
* labelled feedback (admin-approved reports and false-alarm corrections, see
  ``lynveris.ml.feedback``) is added to training with a higher weight; it never enters
  validation, so validation numbers stay comparable between versions.
"""

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import GroupKFold

from ..features_v2 import FEATURE_VERSION
from ..model_v2 import POLICY_VERSION, StackedUrlModel, TextView, feature_code_hashes
from ..urls import UrlError, parse_url
from .data import group_keys, read_records, sha
from .metrics import choose_threshold, metrics

FEEDBACK_WEIGHT = 3.0


def _recall_at(y, s, fpr_max):
    fpr, tpr, _ = roc_curve(y, s)
    ok = fpr <= fpr_max
    return float(tpr[ok].max()) if ok.any() else 0.0


def _group(record) -> str:
    keys = sorted(k for k in group_keys(record) if k.startswith("domain:"))
    return keys[0] if keys else record["url"]


def _summary(y, s, thresholds) -> dict:
    out = {
        "n": int(len(y)),
        "positives": int(np.sum(y)),
        "auc": float(roc_auc_score(y, s)),
        "recall_at_fpr_1pct": _recall_at(y, s, 0.01),
        "recall_at_fpr_3pct": _recall_at(y, s, 0.03),
        "recall_at_fpr_5pct": _recall_at(y, s, 0.05),
    }
    for name, t in thresholds.items():
        m = metrics(y, s >= t)
        out[name] = {k: m[k] for k in ("tp", "fp", "tn", "fn", "precision", "recall", "f1", "fpr")}
    return out


def suffix_support(urls, y) -> dict:
    """How many training examples of each label every public suffix had.

    The API uses it to notice when a link's suffix (e.g. .vn) was barely seen as benign in
    training, so the model's score there is extrapolation and must weigh less.
    """
    counts: dict[str, list[int]] = {}
    for url, label in zip(urls, y):
        try:
            suffix = parse_url(url).suffix or ""
        except UrlError:
            continue
        counts.setdefault(suffix, [0, 0])[int(label)] += 1
    return {s: {"benign": c[0], "phishing": c[1]} for s, c in sorted(counts.items())}


def read_feedback(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("label") in (0, 1) and row.get("url"):
                rows.append(row)
    return rows


def read_extra(directory: Path, split: str) -> list[dict]:
    """Rows of an extra dataset split (url, label, optional segment); the test split is refused."""
    if split == "test":
        raise ValueError("extra test splits are evaluated once by their own script, never here")
    path = directory / f"{split}.jsonl"
    rows = []
    for line in path.read_text(encoding="utf8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("label") in (0, 1) and row.get("url"):
                rows.append(row)
    return rows


def benign_threshold(scores: np.ndarray, max_fpr: float) -> float:
    """Lowest threshold that keeps the alert rate on a benign-only set at or under max_fpr."""
    ranked = np.sort(np.asarray(scores, dtype=float))[::-1]
    allowed = int(np.floor(max_fpr * len(ranked)))
    if allowed >= len(ranked):
        return 0.0
    return float(np.nextafter(ranked[allowed], np.inf))


def protocol_thresholds(yv, sv, extra_val: dict) -> tuple[dict, dict]:
    """Thresholds meeting every validation constraint, and which constraint decided each."""
    out, binding = {}, {}
    for name, fpr in (("caution", 0.03), ("high", 0.01)):
        options = {"phreshphish": choose_threshold(yv, sv, max_fpr=fpr, require_recall=True)}
        for segment, scores in extra_val.items():
            options[segment] = benign_threshold(scores, fpr)
        key = max(options, key=options.get)
        out[name], binding[name] = options[key], {"decided_by": key, "options": options}
    return out, binding


def segment_report(extra_val: dict, thresholds: dict) -> dict:
    return {
        segment: {
            "n": int(len(scores)),
            **{f"fpr_{k}": float(np.mean(scores >= t)) for k, t in thresholds.items()},
        }
        for segment, scores in extra_val.items()
    }


def extra_validation_scores(model, extra_val_rows: list[dict]) -> dict:
    by_segment: dict[str, list[str]] = {}
    for r in extra_val_rows:
        if r["label"] == 0:
            by_segment.setdefault(f"popular_{r.get('segment') or 'all'}", []).append(r["url"])
    return {seg: model.predict_proba(urls)[:, 1] for seg, urls in sorted(by_segment.items())}


def oof_view_scores(urls, y, groups, weights, folds=5) -> list[np.ndarray]:
    names = StackedUrlModel().view_names
    out = [np.zeros(len(urls)) for _ in names]
    for train_idx, held_idx in GroupKFold(n_splits=folds).split(urls, y, groups):
        tr = [urls[i] for i in train_idx]
        held = [urls[i] for i in held_idx]
        for k, name in enumerate(names):
            view = TextView(name).fit(tr, y[train_idx], weights[train_idx])
            out[k][held_idx] = view.score(held)
    return out


def train(
    splits: Path,
    feedback: Path | None,
    seed: int = 42,
    extras: list[Path] | None = None,
    extra_weight: float = 1.0,
):
    train_rows = read_records(splits / "train.jsonl")
    val_rows = read_records(splits / "validation.jsonl")
    fb_rows = read_feedback(feedback)
    val_urls = {r["url"] for r in val_rows}
    val_groups = {_group(r) for r in val_rows}
    fb_rows = [r for r in fb_rows if r["url"] not in val_urls]
    extra_train, extra_val, extra_info = [], [], []
    for directory in extras or []:
        rows = [r for r in read_extra(directory, "train") if _group(r) not in val_groups]
        vrows = read_extra(directory, "validation")
        extra_train += rows
        extra_val += vrows
        extra_info.append(
            {
                "path": str(directory),
                "train": len(rows),
                "validation": len(vrows),
                "train_sha256": sha(directory / "train.jsonl"),
                "validation_sha256": sha(directory / "validation.jsonl"),
                "test_opened": False,
            }
        )

    base = train_rows + extra_train
    urls = [r["url"] for r in base] + [r["url"] for r in fb_rows]
    y = np.array([r["label"] for r in base] + [r["label"] for r in fb_rows])
    weights = np.array(
        [1.0] * len(train_rows)
        + [extra_weight] * len(extra_train)
        + [FEEDBACK_WEIGHT] * len(fb_rows)
    )
    groups = [_group(r) for r in base] + [_group(r) for r in fb_rows]

    oof = oof_view_scores(urls, y, groups, weights)
    model = StackedUrlModel()
    model.hgb.set_params(random_state=seed)
    model.fit(urls, y, oof, sample_weight=weights)

    yv = np.array([r["label"] for r in val_rows])
    sv = model.predict_proba([r["url"] for r in val_rows])[:, 1]
    ev = extra_validation_scores(model, extra_val)
    thresholds, binding = protocol_thresholds(yv, sv, ev)
    report = _summary(yv, sv, thresholds)
    report["extra_validation"] = segment_report(ev, thresholds)
    report["threshold_constraints"] = binding
    view_auc = {
        v.name: float(roc_auc_score(yv, v.score([r["url"] for r in val_rows]))) for v in model.views
    }
    fb_check = None
    if fb_rows:
        yf = np.array([r["label"] for r in fb_rows])
        sf = model.predict_proba([r["url"] for r in fb_rows])[:, 1]
        fb_check = {
            "n": len(fb_rows),
            "agreement_at_caution": float(np.mean((sf >= thresholds["caution"]) == (yf == 1))),
            "note": "feedback rows are in training; this is a consistency check, not a metric",
        }
    data = {
        "train": len(train_rows),
        "validation": len(val_rows),
        "feedback": len(fb_rows),
        "split_manifest_sha256": sha(splits / "split-manifest.json")
        if (splits / "split-manifest.json").exists()
        else None,
        "train_sha256": sha(splits / "train.jsonl"),
        "validation_sha256": sha(splits / "validation.jsonl"),
        "feedback_sha256": sha(feedback) if feedback and feedback.exists() else None,
        "extra": extra_info,
        "extra_weight": extra_weight,
        "test_split_opened": False,
    }
    data["suffix_support"] = suffix_support(urls, y)
    return model, thresholds, report, view_auc, fb_check, data


def champion_under_protocol(current_dir: Path, splits: Path, extras: list[Path]) -> dict | None:
    """Re-score the current model on the same validation sets with the same threshold rules."""
    artifact = current_dir / "model.joblib"
    if not artifact.exists():
        return None
    old = joblib.load(artifact)
    val_rows = read_records(splits / "validation.jsonl")
    yv = np.array([r["label"] for r in val_rows])
    sv = old.predict_proba([r["url"] for r in val_rows])[:, 1]
    extra_val = [r for d in extras for r in read_extra(d, "validation")]
    ev = extra_validation_scores(old, extra_val)
    thresholds, binding = protocol_thresholds(yv, sv, ev)
    report = _summary(yv, sv, thresholds)
    report["extra_validation"] = segment_report(ev, thresholds)
    report["threshold_constraints"] = binding
    return report


def save(model, thresholds, report, view_auc, fb_check, data, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    artifact = out / "model.joblib"
    joblib.dump(model, artifact, compress=3)
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest = {
        "version": version,
        "feature_version": FEATURE_VERSION,
        "policy_version": POLICY_VERSION,
        "algorithm": "HistGradientBoosting stacked on hashed char/word n-gram logistic views",
        "sklearn": sklearn.__version__,
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "feature_code_sha256": feature_code_hashes(),
        "thresholds": thresholds,
        "validation": report,
        "validation_view_auc": view_auc,
        "feedback_consistency": fb_check,
        "data": data,
        "selection": "thresholds and promotion decided on validation only",
        "independent_test": None,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--splits", type=Path, default=Path("data/phreshphish-splits-20261029-v1"))
    ap.add_argument("--out", type=Path, default=Path("artifacts/model-url-v2"))
    ap.add_argument("--feedback", type=Path, default=None)
    ap.add_argument("--extra", type=Path, action="append", default=[])
    ap.add_argument("--extra-weight", type=float, default=1.0)
    ap.add_argument("--promote", action="store_true", help="replace --out if not worse")
    ap.add_argument("--force", action="store_true", help="promote even if worse on validation")
    args = ap.parse_args()

    candidate_dir = args.out.with_name(args.out.name + "-candidate")
    if candidate_dir.exists():
        shutil.rmtree(candidate_dir)
    result = train(args.splits, args.feedback, extras=args.extra, extra_weight=args.extra_weight)
    manifest = save(*result, candidate_dir)
    new = manifest["validation"]
    print(json.dumps({"candidate": str(candidate_dir), "thresholds": manifest["thresholds"]}))
    print(json.dumps({k: new[k] for k in new if k.startswith(("auc", "recall"))}, indent=1))
    print(json.dumps({"extra_validation": new.get("extra_validation")}, indent=1))

    current = args.out / "manifest.json"
    old = champion_under_protocol(args.out, args.splits, args.extra)
    if old is not None:
        comparison = {
            "champion_caution_recall": old["caution"]["recall"],
            "challenger_caution_recall": new["caution"]["recall"],
            "champion_extra_validation": old.get("extra_validation"),
            "champion_thresholds_same_protocol": {
                k: v["options"][v["decided_by"]] for k, v in old["threshold_constraints"].items()
            },
        }
        print(json.dumps({"champion_same_protocol": comparison}, indent=1))
        manifest["promotion_check"] = comparison
        (candidate_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), "utf8")
    if not args.promote:
        print("Candidate saved; not promoted (use --promote).")
        return
    if old is not None and not args.force:
        if new["caution"]["recall"] + 1e-9 < old["caution"]["recall"]:
            print(
                f"Not promoted: validation recall {new['caution']['recall']:.4f} "
                f"< current {old['caution']['recall']:.4f} (same protocol)"
            )
            return
    if args.out.exists():
        stamp = (
            json.loads(current.read_text(encoding="utf8"))["version"] if current.exists() else "old"
        )
        args.out.rename(args.out.with_name(f"{args.out.name}-prev-{stamp}"))
    candidate_dir.rename(args.out)
    print(f"Promoted to {args.out}")


if __name__ == "__main__":
    main()
