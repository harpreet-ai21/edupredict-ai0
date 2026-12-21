"""Pure-pandas analytics helpers (no plotting), so they can be unit-tested."""
import numpy as np
import pandas as pd

FEATURES = {"attendance_pct": "Attendance %", "study_hours": "Study hours",
            "assignments_completed": "Assignments completed", "internal_marks": "Internal marks",
            "prev_sem_marks": "Previous semester marks", "participation_score": "Participation"}
MIN_ROWS = 10


def strength(r: float) -> str:
    a = abs(r)
    return "strong" if a >= 0.6 else "moderate" if a >= 0.3 else "weak"


def correlation_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Pearson correlation of each indicator with final marks."""
    d = df.dropna(subset=["final_marks"])
    if len(d) < MIN_ROWS:
        return pd.DataFrame(columns=["feature", "label", "r", "strength"])
    rows = []
    for f, label in FEATURES.items():
        if f in d.columns and d[f].nunique() > 1:
            r = float(d[f].corr(d["final_marks"]))
            rows.append({"feature": f, "label": label, "r": round(r, 3), "strength": strength(r)})
    return pd.DataFrame(rows).sort_values("r", key=abs, ascending=False).reset_index(drop=True)


def trend_line(x, y):
    """Least-squares line over the data range as (xs, ys), or None."""
    x, y = pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")
    ok = x.notna() & y.notna()
    if ok.sum() < MIN_ROWS or x[ok].nunique() < 2:
        return None
    m, b = np.polyfit(x[ok], y[ok], 1)
    xs = np.array([x[ok].min(), x[ok].max()])
    return xs, m * xs + b


def completion_vs_marks(df: pd.DataFrame) -> pd.DataFrame:
    d = df.dropna(subset=["assignments_completed", "final_marks"])
    out = d.groupby(d["assignments_completed"].round().astype(int)).agg(
        avg_marks=("final_marks", "mean"), students=("final_marks", "size")).reset_index()
    out["avg_marks"] = out["avg_marks"].round(1)
    return out


def band_summary(df: pd.DataFrame, col: str, edges: list) -> pd.DataFrame:
    """Average final marks within value bands of `col` (e.g. attendance bands)."""
    d = df.dropna(subset=[col, "final_marks"]).copy()
    d["band"] = pd.cut(d[col], edges, include_lowest=True)
    out = d.groupby("band", observed=True).agg(avg_marks=("final_marks", "mean"),
                                               students=("final_marks", "size")).reset_index()
    out["band"] = out["band"].astype(str)
    out["avg_marks"] = out["avg_marks"].round(1)
    return out


def department_stats(df: pd.DataFrame, by: str = "department", risk_col: str = None) -> pd.DataFrame:
    risk_col = risk_col or ("risk_category" if "risk_category" in df.columns else "risk_label")
    scored = df.dropna(subset=["final_marks"])
    g = df.groupby(by)
    out = pd.DataFrame({
        "students": g.size(),
        "avg_marks": g["final_marks"].mean(),
        "avg_attendance": g["attendance_pct"].mean(),
        "pass_rate": scored.groupby(by)["final_marks"].apply(lambda s: (s >= 40).mean() * 100),
        "high_risk": g[risk_col].apply(lambda s: int((s == "High").sum()))})
    return out.round(1).reset_index()


def insights(df: pd.DataFrame) -> list:
    """Plain-language findings computed from the data in scope."""
    out = []
    d = df.dropna(subset=["final_marks"])
    if len(d) < MIN_ROWS:
        return ["Not enough records yet for reliable insights."]
    corr = correlation_summary(d)
    if len(corr):
        top = corr.iloc[0]
        out.append(f"{top['label']} has the strongest {top['strength']} link with final marks (r = {top['r']:+.2f}).")
    low = d[d["attendance_pct"] < 75]
    high = d[d["attendance_pct"] >= 75]
    if len(low) >= 5 and len(high) >= 5:
        out.append(f"Students below 75% attendance average {low['final_marks'].mean():.1f} marks versus "
                   f"{high['final_marks'].mean():.1f} for the rest ({len(low)} students below 75%).")
    ds = department_stats(d)
    if len(ds) > 1:
        best, worst = ds.sort_values("avg_marks").iloc[-1], ds.sort_values("avg_marks").iloc[0]
        out.append(f"Highest average marks: {best['department']} ({best['avg_marks']:.1f}). "
                   f"Lowest: {worst['department']} ({worst['avg_marks']:.1f}).")
    out.append(f"Overall pass rate (final marks of 40 or more) is {(d['final_marks'] >= 40).mean() * 100:.1f}%.")
    out.append("These are associations in the recorded data, not proof that one factor causes another.")
    return out
