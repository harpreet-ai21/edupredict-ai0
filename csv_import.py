"""CSV validation for student uploads, and safe CSV export."""
import pandas as pd

from utils.validation import validate_name, validate_range, validate_student_code

REQUIRED = ["student_code", "name", "department", "semester", "study_hours", "participation_score"]
ACADEMIC = ["attendance_pct", "internal_marks", "assignment_score",
            "assignments_completed", "prev_sem_marks"]
OPTIONAL = ACADEMIC + ["final_marks"]
MAX_ROWS = 5000


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() == ""


def validate_students_csv(df: pd.DataFrame, valid_departments):
    """Return (clean_df, errors). Invalid rows are dropped and reported by row number."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        return pd.DataFrame(), [f"Missing required columns: {', '.join(missing)}"]
    if len(df) > MAX_ROWS:
        return pd.DataFrame(), [f"File has {len(df)} rows. The limit is {MAX_ROWS}."]

    has_academic = all(c in df.columns for c in ACADEMIC)
    valid_departments = set(valid_departments)
    errors, good, seen = [], [], set()

    for i, row in df.iterrows():
        line = i + 2                                   # header is line 1
        probs = []
        code = str(row["student_code"]).strip().upper()
        ok, msg = validate_student_code(code)
        if not ok: probs.append(msg)
        elif code in seen: probs.append(f"Duplicate Student ID {code} in file.")
        ok, msg = validate_name(str(row["name"]) if pd.notna(row["name"]) else "")
        if not ok: probs.append(msg)
        if str(row["department"]).strip() not in valid_departments:
            probs.append(f"Unknown department '{row['department']}'.")
        checks = [("semester", 1, 8), ("study_hours", 0, 24), ("participation_score", 0, 10)]
        if has_academic:
            checks += [("attendance_pct", 0, 100), ("internal_marks", 0, 100),
                       ("assignment_score", 0, 100), ("assignments_completed", 0, 10),
                       ("prev_sem_marks", 0, 100)]
        if "final_marks" in df.columns and not _blank(row["final_marks"]):
            checks.append(("final_marks", 0, 100))
        for col, lo, hi in checks:
            ok, msg = validate_range(row[col], lo, hi, col)
            if not ok: probs.append(msg)
        if probs:
            errors.append(f"Row {line}: " + " ".join(probs))
            continue
        seen.add(code)
        rec = {"student_code": code, "name": str(row["name"]).strip(),
               "department": str(row["department"]).strip(), "semester": int(float(row["semester"])),
               "study_hours": float(row["study_hours"]),
               "participation_score": float(row["participation_score"])}
        if has_academic:
            for c in ACADEMIC:
                rec[c] = float(row[c])
            rec["assignments_completed"] = int(round(rec["assignments_completed"]))
            rec["final_marks"] = (float(row["final_marks"]) if "final_marks" in df.columns
                                  and not _blank(row["final_marks"]) else None)
        good.append(rec)
    return pd.DataFrame(good), errors


def safe_csv(df: pd.DataFrame) -> bytes:
    """CSV bytes with spreadsheet-formula injection neutralised (cells starting = + - @ tab or CR)."""
    out = df.copy()
    for col in out.select_dtypes(include="object").columns:
        out[col] = out[col].map(
            lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v)
    return out.to_csv(index=False).encode("utf-8")
