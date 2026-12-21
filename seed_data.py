"""Create the schema and load fictional demo data.

Usage (after setting DATABASE_URL or SQLITE_PATH in .env):
    python -m database.seed_data            # 300 students
    python -m database.seed_data --students 600

Demo account passwords are generated randomly and printed ONCE. Nothing is hardcoded.
"""
import argparse
import random
import re
import secrets

import pandas as pd
from sqlalchemy import text

from database.connection import DEMO_CSV, SCHEMA_FILE, get_engine

RLS_FILE = SCHEMA_FILE.parent / "rls_postgres.sql"
from utils.authentication import create_user

SUBJECTS = {
    "Computer Applications": ["Programming in Python", "Database Systems", "Data Structures",
                              "Computer Networks", "Operating Systems"],
    "Data Science": ["Machine Learning", "Statistics for Data Science", "Data Visualization",
                     "Big Data Analytics", "Python for Data Science"],
    "Mathematics": ["Calculus", "Linear Algebra", "Discrete Mathematics",
                    "Probability Theory", "Numerical Methods"],
    "Statistics": ["Statistical Inference", "Regression Analysis", "Time Series Analysis",
                   "Sampling Theory", "Experimental Design"],
}
CLASSES_HELD = 40


def init_schema(engine):
    """Run schema.sql, adapting the few PostgreSQL-only keywords for SQLite."""
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    if engine.dialect.name == "sqlite":
        sql = sql.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
    sql = re.sub(r"^--.*$", "", sql, flags=re.MULTILINE)
    if engine.dialect.name == "postgresql":          # lock down Supabase's public REST API
        sql += "\n" + RLS_FILE.read_text(encoding="utf-8")
    with engine.begin() as conn:
        for stmt in (s.strip() for s in sql.split(";")):
            if stmt:
                conn.execute(text(stmt))


def _clip(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def seed(engine, n_students: int = 300, seed_value: int = 7) -> dict:
    """Load demo data. Returns the generated demo credentials."""
    rng = random.Random(seed_value)
    df = pd.read_csv(DEMO_CSV).head(n_students)
    creds = {}

    with engine.begin() as conn:
        if conn.execute(text("SELECT COUNT(*) FROM students")).scalar():
            raise RuntimeError("Database already contains students. Use a fresh database.")
        dept_id, subj_ids = {}, {}
        for d, names in SUBJECTS.items():
            dept_id[d] = conn.execute(text("INSERT INTO departments (name) VALUES (:n) RETURNING id"),
                                      {"n": d}).scalar()
            subj_ids[d] = []
            for i, n in enumerate(names, 1):
                code = "".join(w[0] for w in d.split()).upper() + f"{100 + i}"
                subj_ids[d].append(conn.execute(
                    text("INSERT INTO subjects (code, name, department_id) VALUES (:c, :n, :d) RETURNING id"),
                    {"c": code, "n": n, "d": dept_id[d]}).scalar())

    # Accounts (create_user manages its own transaction)
    admin_pw = secrets.token_urlsafe(9) + "a1"
    create_user(engine, "admin@edupredict.demo", admin_pw, "Demo Admin", "admin")
    creds["admin@edupredict.demo"] = admin_pw
    for d, did in dept_id.items():
        email = "teacher." + d.split()[0].lower() + "@edupredict.demo"
        pw = secrets.token_urlsafe(9) + "a1"
        uid = create_user(engine, email, pw, f"Prof. {d.split()[0]}", "teacher")
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO teachers (user_id, department_id) VALUES (:u, :d)"),
                         {"u": uid, "d": did})
        creds[email] = pw

    with engine.begin() as conn:
        for _, r in df.iterrows():
            sid = conn.execute(
                text("INSERT INTO students (student_code, name, department_id, semester, study_hours, "
                     "participation_score) VALUES (:c, :n, :d, :s, :h, :p) RETURNING id"),
                {"c": r.student_code, "n": r["name"], "d": dept_id[r.department], "s": int(r.semester),
                 "h": float(r.study_hours), "p": float(r.participation_score)}).scalar()
            att_rows, rec_rows = [], []
            for subj in subj_ids[r.department]:
                att = _clip(r.attendance_pct + rng.uniform(-4, 4))
                att_rows.append({"s": sid, "j": subj, "sem": int(r.semester), "h": CLASSES_HELD,
                                 "a": int(round(att / 100 * CLASSES_HELD))})
                rec_rows.append({
                    "s": sid, "j": subj, "sem": int(r.semester),
                    "as_": round(_clip(r.assignment_score + rng.uniform(-6, 6)), 1),
                    "ac": int(_clip(r.assignments_completed + rng.choice([-1, 0, 0, 1]), 0, 10)),
                    "im": round(_clip(r.internal_marks + rng.uniform(-6, 6)), 1),
                    "pm": round(_clip(r.prev_sem_marks + rng.uniform(-6, 6)), 1),
                    "fm": round(_clip(r.final_marks + rng.uniform(-5, 5)), 1)})
            conn.execute(text("INSERT INTO attendance (student_id, subject_id, semester, classes_held, "
                              "classes_attended) VALUES (:s, :j, :sem, :h, :a)"), att_rows)
            conn.execute(text("INSERT INTO academic_records (student_id, subject_id, semester, "
                              "assignment_score, assignments_completed, internal_marks, prev_sem_marks, "
                              "final_marks) VALUES (:s, :j, :sem, :as_, :ac, :im, :pm, :fm)"), rec_rows)

    # Two ready-made student logins
    for _, r in df.head(2).iterrows():
        email = f"{r.student_code.lower()}@edupredict.demo"
        pw = secrets.token_urlsafe(9) + "a1"
        uid = create_user(engine, email, pw, r["name"], "student")
        with engine.begin() as conn:
            conn.execute(text("UPDATE students SET user_id = :u WHERE student_code = :c"),
                         {"u": uid, "c": r.student_code})
        creds[email] = pw
    return creds


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=300)
    args = ap.parse_args()
    eng = get_engine()
    if eng is None:
        raise SystemExit("No database configured. Set DATABASE_URL or SQLITE_PATH in .env")
    init_schema(eng)
    out = seed(eng, args.students)
    print("Seed complete. Save these demo credentials now (shown once):")
    for k, v in out.items():
        print(f"  {k}  /  {v}")
