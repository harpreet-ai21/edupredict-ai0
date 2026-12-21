"""Search and filter helpers shared by several pages."""
import pandas as pd


def filter_students(df: pd.DataFrame, query: str = "", semesters=(), departments=()) -> pd.DataFrame:
    """Case-insensitive substring search on name / Student ID. The query is matched literally
    (never as a regular expression), so characters such as ( or * are safe."""
    out = df
    q = (query or "").strip()
    if q:
        mask = (out["name"].str.contains(q, case=False, na=False, regex=False)
                | out["student_code"].str.contains(q, case=False, na=False, regex=False))
        out = out[mask]
    if len(semesters):
        out = out[out["semester"].isin(list(semesters))]
    if len(departments):
        out = out[out["department"].isin(list(departments))]
    return out
