"""Inference with the trained models. Nothing here is random or hardcoded:
every number comes from the serialized scikit-learn pipelines in models/."""
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from ml.preprocessing import RAW_FEATURES, RISK_LABELS, VALID_RANGES, performance_category

MODELS = Path(__file__).resolve().parent.parent / "models"
EXPLAIN_FEATURES = ["attendance_pct", "prev_sem_marks", "internal_marks", "assignment_score",
                    "assignments_completed", "study_hours", "participation_score"]
FEATURE_LABELS = {"attendance_pct": "Attendance", "prev_sem_marks": "Previous semester marks",
                  "internal_marks": "Internal marks", "assignment_score": "Assignment score",
                  "assignments_completed": "Assignments completed", "study_hours": "Study hours",
                  "participation_score": "Class participation"}
DISCLAIMER = "Model estimates for decision support, not guaranteed outcomes."


@lru_cache(maxsize=2)
def load_bundle(name: str, models_dir: str = str(MODELS)) -> dict:
    bundle = joblib.load(Path(models_dir) / f"{name}_model.joblib")
    trained_with = bundle.get("sklearn_version")
    if trained_with and trained_with != sklearn.__version__:
        raise RuntimeError(
            f"Models were trained with scikit-learn {trained_with} but {sklearn.__version__} is installed. "
            f"Install scikit-learn=={trained_with} (see requirements.txt) or retrain with: python -m ml.train_model")
    return bundle


def models_available(models_dir=MODELS) -> bool:
    return all((Path(models_dir) / f"{n}_model.joblib").exists() for n in ("performance", "risk"))


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in RAW_FEATURES if c not in df.columns]
    if missing:
        raise ValueError(f"Missing input columns: {', '.join(missing)}")
    X = df[RAW_FEATURES].copy()
    for col in RAW_FEATURES:
        if col != "department":
            X[col] = pd.to_numeric(X[col], errors="coerce").clip(*VALID_RANGES[col])
    return X


def predict_performance(df: pd.DataFrame, models_dir=MODELS) -> pd.DataFrame:
    bundle = load_bundle("performance", str(models_dir))
    marks = np.clip(bundle["pipeline"].predict(_prepare(df)), 0, 100).round(1)
    return pd.DataFrame({"predicted_marks": marks,
                         "performance_category": [performance_category(m) for m in marks]}, index=df.index)


def _proba(bundle, X) -> pd.DataFrame:
    p = bundle["pipeline"].predict_proba(X)
    return pd.DataFrame(p, columns=bundle["classes"], index=X.index)[RISK_LABELS]


def _risk_index(p: pd.DataFrame) -> np.ndarray:
    return (p["Medium"] + 2 * p["High"]).to_numpy()          # 0 (surely Low) .. 2 (surely High)


def predict_risk(df: pd.DataFrame, models_dir=MODELS) -> pd.DataFrame:
    bundle = load_bundle("risk", str(models_dir))
    p = _proba(bundle, _prepare(df))
    category = p.idxmax(axis=1)
    return pd.DataFrame({"risk_category": category, "risk_confidence": p.max(axis=1).round(3),
                         "p_low": p["Low"].round(3), "p_medium": p["Medium"].round(3),
                         "p_high": p["High"].round(3)}, index=df.index)


def risk_contributions(df: pd.DataFrame, models_dir=MODELS) -> pd.DataFrame:
    """Local occlusion: how much does the model's risk index drop when one indicator is
    replaced by the typical (median) training student? Positive = that indicator raises risk.
    This explains the MODEL's output, it is not a causal claim."""
    bundle = load_bundle("risk", str(models_dir))
    X = _prepare(df)
    base = _risk_index(_proba(bundle, X))
    out = {}
    for feat in EXPLAIN_FEATURES:
        Xm = X.copy()
        Xm[feat] = bundle["reference"]["median"][feat]
        out[feat] = base - _risk_index(_proba(bundle, Xm))
    return pd.DataFrame(out, index=df.index)


def top_risk_factors(contrib_row: pd.Series, k: int = 3, min_effect: float = 0.02) -> list:
    pos = contrib_row[contrib_row > min_effect].sort_values(ascending=False).head(k)
    return [{"indicator": FEATURE_LABELS[f], "feature": f, "effect": round(float(v), 3)} for f, v in pos.items()]


def predict_all(df: pd.DataFrame, models_dir=MODELS) -> pd.DataFrame:
    """Performance + risk + top contributing indicators for each row."""
    out = pd.concat([predict_performance(df, models_dir), predict_risk(df, models_dir)], axis=1)
    contrib = risk_contributions(df, models_dir)
    out["risk_factors"] = [", ".join(f["indicator"] for f in top_risk_factors(contrib.loc[i]))
                           or "None above typical levels" for i in df.index]
    return out


def model_info(models_dir=MODELS) -> dict:
    perf, risk = load_bundle("performance", str(models_dir)), load_bundle("risk", str(models_dir))
    return {"performance_model": perf["model_name"], "risk_model": risk["model_name"],
            "version": risk["version"], "disclaimer": DISCLAIMER}


def build_prediction_frame(df: pd.DataFrame, models_dir=MODELS) -> pd.DataFrame:
    """Input rows + predictions, with a flag for rows that had missing inputs."""
    df = df.reset_index(drop=True)
    out = pd.concat([df, predict_all(df, models_dir)], axis=1)
    out["incomplete_data"] = df[RAW_FEATURES].isna().any(axis=1)
    return out
