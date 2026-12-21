"""Post-deployment checks. Each returns a Result: ok=True (PASS), False (FAIL) or None (SKIPPED)."""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from sqlalchemy import text

TABLES = ["departments", "users", "teachers", "students", "subjects", "attendance",
          "academic_records", "predictions", "recommendations"]
TIMEOUT = 20


@dataclass
class Result:
    name: str
    ok: object          # True / False / None (skipped)
    detail: str = ""


def check_models() -> Result:
    try:
        import pandas as pd
        from ml.prediction import build_prediction_frame, models_available
        if not models_available():
            return Result("Trained models load", False, "models/*.joblib not found")
        row = pd.DataFrame([dict(attendance_pct=80, prev_sem_marks=65, internal_marks=62, assignment_score=65,
                                 assignments_completed=7, study_hours=3, participation_score=5, semester=3,
                                 department="Data Science")])
        out = build_prediction_frame(row).iloc[0]
        return Result("Trained models load and predict", True, f"sample prediction {out['predicted_marks']} marks, {out['risk_category']} risk")
    except Exception as e:
        return Result("Trained models load and predict", False, str(e)[:200])


def check_database(engine) -> list:
    if engine is None:
        return [Result("Database connection", False, "could not connect (check DATABASE_URL)")]
    out = [Result("Database connection", True, engine.dialect.name)]
    try:
        with engine.connect() as c:
            counts = {t: c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in TABLES}
            c.execute(text("SELECT COUNT(*) FROM student_overview")).scalar()
            admins = c.execute(text("SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active")).scalar()
        out.append(Result("All 9 tables and the overview view exist", True,
                          ", ".join(f"{t}={n}" for t, n in counts.items() if n)))
        out.append(Result("At least one active administrator", admins >= 1,
                          f"{admins} active admin(s). Run: python -m database.create_admin" if admins < 1 else f"{admins} found"))
    except Exception as e:
        out.append(Result("All 9 tables and the overview view exist", False,
                          "schema missing? Run: python -m database.init_db  (" + str(e)[:90].replace("\n", " ") + ")"))
    return out


def check_rls(engine) -> Result:
    name = "Row-level security on all tables (PostgreSQL)"
    if engine is None or engine.dialect.name != "postgresql":
        return Result(name, None, "skipped: only applies to PostgreSQL / Supabase")
    try:
        with engine.connect() as c:
            rows = c.execute(text("SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = 'public'")).mappings().all()
            opts = c.execute(text("SELECT reloptions FROM pg_class WHERE relname = 'student_overview'")).scalar()
        flags = {r["tablename"]: bool(r["rowsecurity"]) for r in rows}
        off = [t for t in TABLES if not flags.get(t)]
        invoker = "security_invoker=on" in str(opts or "").replace("true", "on")
        if off:
            return Result(name, False, "RLS is OFF for: " + ", ".join(off) + ". Run: python -m database.init_db")
        if not invoker:
            return Result(name, False, "view student_overview is not security_invoker. Run: python -m database.init_db")
        return Result(name, True, "enabled on all tables, view is security_invoker")
    except Exception as e:
        return Result(name, False, str(e)[:200])


def _get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def check_health(app_url: str) -> Result:
    name = "App is reachable (Streamlit health endpoint)"
    try:
        status, body = _get(app_url.rstrip("/") + "/_stcore/health")
        ok = status == 200 and body.strip().lower() == "ok"
        return Result(name, ok, f"HTTP {status}" + ("" if ok else f", body: {body[:60]!r}"))
    except Exception as e:
        return Result(name, False, str(e)[:150])


def check_rest_exposure(supabase_url: str, anon_key: str) -> Result:
    """The public (anon) key must NOT be able to read any rows through Supabase's REST API."""
    name = "Supabase public API exposes no data"
    leaks = []
    try:
        for table in ("users", "students", "academic_records", "student_overview"):
            status, body = _get(f"{supabase_url.rstrip('/')}/rest/v1/{table}?select=*&limit=1",
                                {"apikey": anon_key, "Authorization": f"Bearer {anon_key}"})
            if status == 200:
                try:
                    rows = json.loads(body)
                except ValueError:
                    rows = [body]
                if rows:
                    leaks.append(table)
            # 401 / 403 / 404 (not exposed) are all acceptable
        if leaks:
            return Result(name, False, "DATA IS PUBLICLY READABLE via: " + ", ".join(leaks) +
                          ". Run database/rls_postgres.sql immediately.")
        return Result(name, True, "anon key returned no rows for users, students, academic_records, student_overview")
    except Exception as e:
        return Result(name, False, str(e)[:150])


def run_all(engine, app_url=None, supabase_url=None, anon_key=None) -> list:
    results = [check_models(), *check_database(engine), check_rls(engine)]
    results.append(check_rest_exposure(supabase_url, anon_key) if supabase_url and anon_key
                   else Result("Supabase public API exposes no data", None, "skipped: pass --supabase-url and --anon-key"))
    results.append(check_health(app_url) if app_url
                   else Result("App is reachable (Streamlit health endpoint)", None, "skipped: pass --url"))
    return results
