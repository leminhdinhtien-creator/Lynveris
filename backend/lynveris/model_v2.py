"""URL model v2: stacked character n-gram readers + gradient boosting ("url-v2").

Kept apart from ``model.py`` (the locked research model url-v1, which stays untouched and is
still loaded for /v1). The API prefers v2 when its artifact validates and falls back to v1.

Two thresholds are chosen on the validation split, never on a test split:
``caution`` (validation false-positive rate <= 3%) and ``high`` (<= 1%). The model alone can
only raise a link to "caution" in the verdict layer; it never overrules an official domain.
"""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression

from .features_v2 import FEATURE_VERSION, TEXT_VIEWS, engineered
from .urls import UrlError, parse_url

POLICY_VERSION = "model-v2-two-thresholds"
# A link's public suffix is "low support" when the model saw too little of it to judge: fewer
# than MIN_SUFFIX_SUPPORT training links in total AND fewer than MIN_SUFFIX_BENIGN normal ones.
# e.g. the first v2 had 1 normal and 5 phishing .vn links. Suffixes full of phishing (.top,
# web.app) stay trusted by the total; cheap suffixes with ~40 normal sites from the popular-sites
# data (.online, .live, .app) stay trusted by the normal count. Chosen on validation only:
# offline recall 53.4% -> 61.6% versus "total only", same false alarms on popular sites.
MIN_SUFFIX_SUPPORT = 100
MIN_SUFFIX_BENIGN = 30


def is_low_support(benign: int, phishing: int) -> bool:
    return benign + phishing < MIN_SUFFIX_SUPPORT and benign < MIN_SUFFIX_BENIGN


# Files whose code defines the features; a change makes old artifacts refuse to load.
# (The n-gram settings are stored inside the artifact itself, so they travel with it.)
FEATURE_CODE = ("features_v2.py", "features.py", "urls.py")

VIEW_CONFIG = {
    "url_char": dict(analyzer="char", ngram_range=(3, 5), n_features=2**20),
    "host_char": dict(analyzer="char", ngram_range=(2, 5), n_features=2**19),
    "rest_word": dict(
        analyzer="word", token_pattern=r"[a-z0-9]{2,}", ngram_range=(1, 2), n_features=2**19
    ),
}


def feature_code_hashes() -> dict[str, str]:
    here = Path(__file__).parent
    return {name: hashlib.sha256((here / name).read_bytes()).hexdigest() for name in FEATURE_CODE}


class TextView:
    """One n-gram reader: hashing (no stored vocabulary) + TF-IDF + logistic regression."""

    def __init__(self, name: str, C: float = 4.0):
        self.name = name
        self.C = C
        self.hasher = HashingVectorizer(alternate_sign=False, norm=None, **VIEW_CONFIG[name])
        self.tfidf = TfidfTransformer(sublinear_tf=True)
        self.lr = LogisticRegression(C=C, max_iter=3000, solver="liblinear")

    def _texts(self, urls):
        fn = TEXT_VIEWS[self.name]
        return [fn(u) for u in urls]

    def fit(self, urls, y, sample_weight=None):
        x = self.tfidf.fit_transform(self.hasher.transform(self._texts(urls)))
        self.lr.fit(x, y, sample_weight=sample_weight)
        self.lr.coef_ = self.lr.coef_.astype(np.float32)
        return self

    def score(self, urls) -> np.ndarray:
        x = self.tfidf.transform(self.hasher.transform(self._texts(urls)))
        return self.lr.predict_proba(x)[:, 1]


class StackedUrlModel:
    """HistGradientBoosting over engineered features + out-of-fold n-gram view scores."""

    def __init__(self, views=tuple(VIEW_CONFIG), hgb_params=None):
        self.view_names = tuple(views)
        self.views: list[TextView] = []
        self.dv = DictVectorizer(sparse=False)
        self.hgb = HistGradientBoostingClassifier(
            **(
                hgb_params
                or dict(
                    max_iter=400,
                    max_leaf_nodes=31,
                    l2_regularization=2.0,
                    learning_rate=0.06,
                    random_state=42,
                )
            )
        )

    def _matrix(self, urls, view_scores):
        base = self.dv.transform([engineered(u) for u in urls])
        return np.column_stack([base, *view_scores]) if view_scores else base

    def fit(self, urls, y, oof_view_scores, sample_weight=None):
        """``oof_view_scores`` are out-of-fold scores of each view on ``urls`` (no leakage)."""
        y = np.asarray(y)
        self.dv.fit([engineered(u) for u in urls])
        self.views = [TextView(n).fit(urls, y, sample_weight) for n in self.view_names]
        self.hgb.fit(self._matrix(urls, oof_view_scores), y, sample_weight=sample_weight)
        return self

    def predict_proba(self, urls) -> np.ndarray:
        scores = [v.score(urls) for v in self.views]
        p = self.hgb.predict_proba(self._matrix(urls, scores))[:, 1]
        return np.column_stack([1 - p, p])


class UrlModelV2:
    """Loads a validated v2 artifact; ``predict`` never raises."""

    def __init__(self, directory: str | Path = ""):
        self.model: StackedUrlModel | None = None
        self.manifest: dict | None = None
        self.failed = False
        self.reason = "not configured"
        if not directory:
            return
        root = Path(directory)
        try:
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf8"))
            artifact = root / "model.joblib"
            th = manifest["thresholds"]
            checks = {
                "feature_version": manifest["feature_version"] == FEATURE_VERSION,
                "policy_version": manifest["policy_version"] == POLICY_VERSION,
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest() == manifest["sha256"],
                "sklearn": manifest["sklearn"] == sklearn.__version__,
                "feature_code": manifest["feature_code_sha256"] == feature_code_hashes(),
                "thresholds": 0 < th["caution"] <= th["high"] <= 1,
                "validation_fpr": manifest["validation"]["caution"]["fpr"] <= 0.035,
            }
            failed = [k for k, ok in checks.items() if not ok]
            if failed:
                raise ValueError("incompatible model: " + ", ".join(failed))
            # Trusted local artifacts only. Never accept uploads or download pickles in the API.
            self.model = joblib.load(artifact)
            self.manifest = manifest
            self.reason = "ready"
        except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError) as exc:
            self.failed = True
            self.reason = str(exc)[:200]

    def _suffix_support(self, url: str) -> tuple[int, int] | None:
        table = (self.manifest.get("data") or {}).get("suffix_support")
        if not table:
            return None
        try:
            suffix = parse_url(url).suffix or ""
        except UrlError:
            return None
        entry = table.get(suffix) or {}
        return int(entry.get("benign", 0)), int(entry.get("phishing", 0))

    @property
    def ready(self) -> bool:
        return self.model is not None

    def predict(self, url: str) -> dict:
        """Shape compatible with v1 ``ModelResult`` plus ``level`` (none/caution/high)."""
        if self.model is None:
            return {
                "status": "error" if self.failed else "unavailable",
                "feature_version": FEATURE_VERSION,
                "alert": False,
                "score": None,
                "level": "none",
            }
        try:
            score = float(self.model.predict_proba([url])[0, 1])
        except Exception:
            return {"status": "error", "feature_version": FEATURE_VERSION, "alert": False}
        th = self.manifest["thresholds"]
        level = "high" if score >= th["high"] else "caution" if score >= th["caution"] else "none"
        support = self._suffix_support(url)
        return {
            "suffix_support": sum(support) if support else None,
            "low_support": support is not None and is_low_support(*support),
            "status": "ready",
            "version": self.manifest["version"],
            "feature_version": FEATURE_VERSION,
            "policy_version": POLICY_VERSION,
            "score": score,
            "threshold": th["caution"],
            "threshold_high": th["high"],
            "alert": level != "none",
            "level": level,
            "release_stage": "research",
        }
