"""Create the first administrator account.

    python -m database.create_admin --email you@example.com --name "Your Name"

The password is typed at a hidden prompt, so it never appears in shell history or source code.
"""
import argparse
import getpass

from database.connection import get_engine
from utils.authentication import create_user


def create_admin(engine, email: str, name: str, password: str) -> int:
    return create_user(engine, email, password, name, "admin")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", required=True)
    a = ap.parse_args()
    eng = get_engine()
    if eng is None:
        raise SystemExit("Could not connect to the database. Check DATABASE_URL in .env.")
    pw = getpass.getpass("Password (8+ characters, letters and digits): ")
    if pw != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    try:
        create_admin(eng, a.email, a.name, pw)
    except ValueError as e:
        raise SystemExit(str(e))
    print(f"Administrator {a.email} created.")
