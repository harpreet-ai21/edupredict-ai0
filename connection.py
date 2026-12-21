"""Backend selection: Postgres (DATABASE_URL) -> SQLite (SQLITE_PATH) -> demo mode (CSV)."""
import os
import time
from pathlib import Path
import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DEMO_CSV = ROOT / "data" / "sample_students.csv"
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


def _get_secret(name: str) -> str:
    """Environment variable first, then Streamlit secrets (when running in Streamlit)."""
    value = os.getenv(name, "")
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(name, ""))
    except Exception:
        return ""


_ENGINES = {}
_LAST_FAIL = {}
RETRY_SECONDS = 30


class DataLoadError(RuntimeError):
    """The configured database is reachable but student data could not be loaded."""


def db_configured() -> bool:
    """True when a database URL or SQLite path is set (even if it cannot be reached right now)."""
    return bool(_get_secret("DATABASE_URL") or _get_secret("SQLITE_PATH"))


def _connect(url: str, sqlite_path: str):
    from sqlalchemy import create_engine, text
    if url:
        # Supabase gives postgresql://; SQLAlchemy wants an explicit driver for postgres:// URLs.
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        engine = create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2, pool_recycle=300)
    else:
        engine = create_engine(f"sqlite:///{sqlite_path}")
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return engine


def get_engine():
    """SQLAlchemy engine, or None if nothing is configured or the database is unreachable.
    Successful engines are cached. Failures are NOT cached for long: they are retried
    every RETRY_SECONDS, so a database that was asleep (e.g. a paused Supabase project)
    is picked up again without restarting the app."""
    url, path = _get_secret("DATABASE_URL"), _get_secret("SQLITE_PATH")
    if not (url or path):
        return None
    key = (url, path)
    if key in _ENGINES:
        return _ENGINES[key]
    if time.time() - _LAST_FAIL.get(key, 0) < RETRY_SECONDS:
        return None
    try:
        _ENGINES[key] = _connect(url, path)
        return _ENGINES[key]
    except Exception:
        _LAST_FAIL[key] = time.time()
        return None


def get_mode() -> str:
    """'postgres', 'sqlite' or 'demo'."""
    engine = get_engine()
    if engine is None:
        return "demo"
    return "postgres" if engine.dialect.name == "postgresql" else "sqlite"


NUMERIC_COLS = ["attendance_pct", "prev_sem_marks", "internal_marks", "assignment_score",
                "assignments_completed", "study_hours", "participation_score", "final_marks"]


def load_students() -> pd.DataFrame:
    """Student overview. Uses the database when connected, the demo CSV only when NO database
    is connected. A database that fails to answer raises DataLoadError instead of silently
    showing demo data."""
    engine = get_engine()
    if engine is None:
        return pd.read_csv(DEMO_CSV)
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT * FROM student_overview")).mappings().all()
    except Exception as e:
        raise DataLoadError("Could not read student data from the database. "
                            "Check that the schema was initialised.") from e
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        return pd.read_csv(DEMO_CSV).iloc[0:0]          # keeps the expected columns
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
