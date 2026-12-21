"""Data loading, cleaning, feature engineering and the sklearn preprocessing pipeline.

LEAKAGE RULE: models predict end-semester results from information that exists
BEFORE the final exam. `final_marks` and `risk_label` (derived from final marks)
are targets only and must never appear in the input features.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

RANDOM_STATE = 42
RAW_NUMERIC = ["attendance_pct", "prev_sem_marks", "internal_marks", "assignment_score",
               "assignments_completed", "study_hours", "participation_score", "semester"]
CATEGORICAL = ["department"]
RAW_FEATURES = RAW_NUMERIC + CATEGORICAL
ENGINEERED = ["assignment_completion_rate", "internal_minus_prev",
              "low_attendance_flag", "engagement_index"]
TARGET_REG = "final_marks"
TARGET_CLS = "risk_label"
FORBIDDEN_FEATURES = {TARGET_REG, TARGET_CLS}
RISK_LABELS = ["Low", "Medium", "High"]
HIGH_RISK_BELOW, MEDIUM_RISK_BELOW = 40, 60       # final-marks thresholds for the risk label

VALID_RANGES = {"attendance_pct": (0, 100), "prev_sem_marks": (0, 100), "internal_marks": (0, 100),
                "assignment_score": (0, 100), "assignments_completed": (0, 10),
                "study_hours": (0, 24), "participation_score": (0, 10), "semester": (1, 8),
                TARGET_REG: (0, 100)}

PERFORMANCE_BANDS = [(75, "Excellent"), (60, "Good"), (40, "Average"), (0, "Needs Improvement")]


def performance_category(marks: float) -> str:
    for threshold, label in PERFORMANCE_BANDS:
        if marks >= threshold:
            return label
    return PERFORMANCE_BANDS[-1][1]


def risk_label_from_marks(marks: pd.Series) -> pd.Series:
    return pd.Series(np.where(marks < HIGH_RISK_BELOW, "High",
                              np.where(marks < MEDIUM_RISK_BELOW, "Medium", "Low")), index=marks.index)


def load_dataset(path) -> pd.DataFrame:
    return pd.read_csv(path)


def clean(df: pd.DataFrame):
    """Return (clean_df, report). Missing FEATURE values are kept and imputed inside the
    pipeline (so the same treatment applies at prediction time). Rows without a target are dropped."""
    report = {"rows_in": int(len(df))}
    df = df.copy()
    if "student_code" in df.columns:
        before = len(df)
        df = df.drop_duplicates(subset="student_code", keep="first")
        report["duplicates_removed"] = int(before - len(df))
    for col in RAW_NUMERIC + [TARGET_REG]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    clipped = 0
    for col, (lo, hi) in VALID_RANGES.items():
        bad = (df[col] < lo) | (df[col] > hi)
        clipped += int(bad.sum())
        df[col] = df[col].clip(lo, hi)
    report["values_clipped"] = clipped
    before = len(df)
    df = df.dropna(subset=[TARGET_REG]).copy()
    report["missing_target_dropped"] = int(before - len(df))
    df[TARGET_CLS] = risk_label_from_marks(df[TARGET_REG])
    report["missing_feature_values"] = {c: int(df[c].isna().sum()) for c in RAW_FEATURES if df[c].isna().any()}
    report["rows_out"] = int(len(df))
    return df.reset_index(drop=True), report


def add_features(X: pd.DataFrame) -> pd.DataFrame:
    """Feature engineering. Lives inside the pipeline so what-if edits to raw
    inputs also update the derived features."""
    X = X.copy()
    X["assignment_completion_rate"] = X["assignments_completed"] / 10.0
    X["internal_minus_prev"] = X["internal_marks"] - X["prev_sem_marks"]
    X["low_attendance_flag"] = (X["attendance_pct"] < 75).astype(float).where(X["attendance_pct"].notna())
    X["engagement_index"] = X["study_hours"] * X["participation_score"] / 10.0
    return X


def build_preprocessor() -> Pipeline:
    numeric = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    categorical = Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))])
    columns = ColumnTransformer([("num", numeric, RAW_NUMERIC + ENGINEERED),
                                 ("cat", categorical, CATEGORICAL)])
    return Pipeline([("features", FunctionTransformer(add_features, validate=False)),
                     ("columns", columns)])


def assert_no_leakage(feature_names):
    leaked = FORBIDDEN_FEATURES & set(feature_names)
    if leaked:
        raise ValueError(f"Target leakage: {sorted(leaked)} used as input features.")
