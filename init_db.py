"""Create the schema (and, on PostgreSQL/Supabase, enable row-level security). No demo data.
Safe to run repeatedly.

    python -m database.init_db
"""
from database.connection import get_engine, get_mode
from database.seed_data import init_schema

if __name__ == "__main__":
    engine = get_engine()
    if engine is None:
        raise SystemExit("Could not connect. Set DATABASE_URL (or SQLITE_PATH) in .env and check the connection string.")
    init_schema(engine)
    print(f"Schema ready on {get_mode()}." + (" Row-level security enabled." if get_mode() == "postgres" else ""))
