"""Build database/supabase_setup.sql (schema + row-level security) for pasting into the
Supabase SQL Editor.   python -m database.build_setup_sql
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = ("-- EduPredict AI: complete Supabase setup. Paste into Supabase > SQL Editor and run once.\n"
          "-- Generated from schema.sql + rls_postgres.sql by database/build_setup_sql.py. Do not edit by hand.\n\n")


def build() -> str:
    return (HEADER + (HERE / "schema.sql").read_text(encoding="utf-8").strip() + "\n\n"
            + (HERE / "rls_postgres.sql").read_text(encoding="utf-8").strip() + "\n")


if __name__ == "__main__":
    (HERE / "supabase_setup.sql").write_text(build(), encoding="utf-8")
    print("Wrote database/supabase_setup.sql")
