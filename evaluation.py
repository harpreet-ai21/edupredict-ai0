"""Metrics, EDA summaries and figures."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                             f1_score, mean_absolute_error, mean_squared_error, r2_score)

from ml.preprocessing import RAW_NUMERIC, RISK_LABELS, TARGET_REG


def regression_metrics(y_true, y_pred) -> dict:
    return {"mae": float(mean_absolute_error(y_true, y_pred)),
            "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
            "r2": float(r2_score(y_true, y_pred))}


def classification_metrics(y_true, y_pred) -> dict:
    return {"accuracy": float(accuracy_score(y_true, y_pred)),
            "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=RISK_LABELS)),
            "confusion_matrix": confusion_matrix(y_true, y_pred, labels=RISK_LABELS).tolist(),
            "labels": RISK_LABELS,
            "per_class": classification_report(y_true, y_pred, labels=RISK_LABELS,
                                               output_dict=True, zero_division=0)}


def multiclass_brier(y_true, proba, classes) -> float:
    onehot = np.array([[1.0 if y == c else 0.0 for c in classes] for y in y_true])
    return float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))


def reliability_table(y_true_binary, p, bins: int = 5) -> list:
    """Equal-count bins of predicted probability vs observed frequency."""
    df = pd.DataFrame({"p": p, "y": y_true_binary})
    df["bin"] = pd.qcut(df["p"].rank(method="first"), bins, labels=False)
    g = df.groupby("bin").agg(mean_predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size"))
    return g.round(4).reset_index(drop=True).to_dict(orient="records")


def eda_summary(df: pd.DataFrame) -> dict:
    corr = df[RAW_NUMERIC + [TARGET_REG]].corr()[TARGET_REG].drop(TARGET_REG).sort_values(ascending=False)
    return {"rows": int(len(df)),
            "target_describe": df[TARGET_REG].describe().round(2).to_dict(),
            "risk_distribution": df["risk_label"].value_counts().to_dict(),
            "correlation_with_final_marks": corr.round(3).to_dict(),
            "missing_values": int(df[RAW_NUMERIC + [TARGET_REG]].isna().sum().sum())}


# ---------- figures ----------
def _save(fig, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def fig_correlation(df, path):
    cols = RAW_NUMERIC + [TARGET_REG]
    corr = df[cols].corr()
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), cols, rotation=60, ha="right")
    ax.set_yticks(range(len(cols)), cols)
    fig.colorbar(im, ax=ax)
    ax.set_title("Correlation matrix")
    _save(fig, path)


def fig_actual_vs_predicted(y, pred, path, title):
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.scatter(y, pred, s=8, alpha=.5)
    ax.plot([0, 100], [0, 100], "r--", lw=1)
    ax.set_xlabel("Actual final marks")
    ax.set_ylabel("Predicted final marks")
    ax.set_title(title)
    _save(fig, path)


def fig_confusion(cm, labels, path, title):
    fig, ax = plt.subplots(figsize=(5, 4.5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels)), labels)
    ax.set_yticks(range(len(labels)), labels)
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(j, i, cm[i][j], ha="center", va="center",
                    color="white" if cm[i][j] > np.max(cm) / 2 else "black")
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title)
    _save(fig, path)


def fig_importance(imp: list, path, title):
    names = [d["feature"] for d in imp][::-1]
    vals = [d["importance"] for d in imp][::-1]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.barh(names, vals)
    ax.set_title(title)
    ax.set_xlabel("Permutation importance (test set)")
    _save(fig, path)


def save_json(obj, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2), encoding="utf-8")


def threshold_tradeoff(actual_risk, p_high, thresholds=(0.1, 0.2, 0.3, 0.4, 0.5)) -> pd.DataFrame:
    """Precision/recall for flagging students whose P(High risk) >= threshold.
    Lower thresholds catch more truly high-risk students but raise more false alarms."""
    y = np.asarray(actual_risk) == "High"
    p = np.asarray(p_high, dtype=float)
    rows = []
    for t in thresholds:
        flag = p >= t
        tp = int((flag & y).sum())
        rows.append({"threshold": t, "flagged": int(flag.sum()), "true_high_caught": tp,
                     "recall": round(tp / y.sum(), 3) if y.sum() else None,
                     "precision": round(tp / flag.sum(), 3) if flag.sum() else None})
    return pd.DataFrame(rows)
