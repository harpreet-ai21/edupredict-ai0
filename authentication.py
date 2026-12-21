"""Authentication, session handling and role-based data scoping.

Passwords are hashed with bcrypt. Only students can self-register, and only
by claiming an existing, unclaimed student record. Teacher and admin accounts
are created by an admin.
"""
from sqlalchemy import text

from utils.validation import (validate_email, validate_name, validate_password,
                              validate_student_code)

ROLES = ("admin", "teacher", "student")
MAX_FAILED_ATTEMPTS = 5


# ---------- password hashing ----------
def hash_password(password: str) -> str:
    import bcrypt
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    import bcrypt
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# ---------- user creation ----------
def create_user(engine, email: str, password: str, full_name: str, role: str) -> int:
    """Create a user (used by admin tools and seeding). Returns the new user id."""
    if role not in ROLES:
        raise ValueError("Invalid role")
    for ok, msg in (validate_email(email), validate_password(password), validate_name(full_name)):
        if not ok:
            raise ValueError(msg)
    with engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM users WHERE email = :e"),
                              {"e": email.strip().lower()}).scalar()
        if exists:
            raise ValueError("An account with this email already exists.")
        return conn.execute(
            text("INSERT INTO users (email, password_hash, full_name, role) "
                 "VALUES (:e, :p, :n, :r) RETURNING id"),
            {"e": email.strip().lower(), "p": hash_password(password),
             "n": full_name.strip(), "r": role}).scalar()


def register_student(engine, email: str, password: str, full_name: str, student_code: str):
    """Self-registration: link a new login to an existing, unclaimed student record.
    Returns (ok, message)."""
    for ok, msg in (validate_email(email), validate_password(password),
                    validate_name(full_name), validate_student_code(student_code)):
        if not ok:
            return False, msg
    code = student_code.strip().upper()
    with engine.begin() as conn:
        student = conn.execute(
            text("SELECT id, name, user_id FROM students WHERE student_code = :c"),
            {"c": code}).mappings().first()
        # One generic message so the form does not reveal which student IDs exist.
        generic = "Registration failed. Check your Student ID and name, or contact your institution."
        if (student is None or student["user_id"] is not None
                or student["name"].strip().lower() != full_name.strip().lower()):
            return False, generic
        if conn.execute(text("SELECT 1 FROM users WHERE email = :e"),
                        {"e": email.strip().lower()}).scalar():
            return False, "An account with this email already exists."
        user_id = conn.execute(
            text("INSERT INTO users (email, password_hash, full_name, role) "
                 "VALUES (:e, :p, :n, 'student') RETURNING id"),
            {"e": email.strip().lower(), "p": hash_password(password),
             "n": full_name.strip()}).scalar()
        conn.execute(text("UPDATE students SET user_id = :u WHERE id = :s"),
                     {"u": user_id, "s": student["id"]})
    return True, "Account created. You can now log in."


# ---------- login ----------
_DUMMY_HASH = None


def _dummy_hash() -> str:
    """Hash checked when the email is unknown, so response time does not reveal which emails exist."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("not-a-real-password-1")
    return _DUMMY_HASH


def authenticate(engine, email: str, password: str):
    """Return a session user dict on success, else None."""
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, email, password_hash, full_name, role, is_active "
                 "FROM users WHERE email = :e"),
            {"e": (email or "").strip().lower()}).mappings().first()
        if row is None:
            verify_password(password or "", _dummy_hash())
            return None
        if not verify_password(password or "", row["password_hash"]) or not row["is_active"]:
            return None
        user = {"id": row["id"], "email": row["email"], "name": row["full_name"],
                "role": row["role"], "student_code": None, "department": None}
        if row["role"] == "student":
            s = conn.execute(
                text("SELECT s.student_code, d.name AS department FROM students s "
                     "JOIN departments d ON d.id = s.department_id WHERE s.user_id = :u"),
                {"u": row["id"]}).mappings().first()
            if s:
                user["student_code"], user["department"] = s["student_code"], s["department"]
        elif row["role"] == "teacher":
            t = conn.execute(
                text("SELECT d.name AS department FROM teachers t "
                     "JOIN departments d ON d.id = t.department_id WHERE t.user_id = :u"),
                {"u": row["id"]}).mappings().first()
            if t:
                user["department"] = t["department"]
        return user


# ---------- session helpers (Streamlit) ----------
def demo_user(role: str) -> dict:
    """Passwordless demo identity, used only when no database is connected."""
    return {"id": 0, "email": f"demo.{role}@local", "name": f"Demo {role.title()}",
            "role": role, "demo": True,
            "student_code": "STU00001" if role == "student" else None,
            "department": "Data Science" if role == "teacher" else None}


def current_user():
    import streamlit as st
    return st.session_state.get("user")


def login_user(user: dict):
    import streamlit as st
    st.session_state["user"] = user
    st.session_state["failed_attempts"] = 0


def logout_user():
    import streamlit as st
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def too_many_attempts() -> bool:
    import streamlit as st
    return st.session_state.get("failed_attempts", 0) >= MAX_FAILED_ATTEMPTS


def record_failed_attempt():
    import streamlit as st
    st.session_state["failed_attempts"] = st.session_state.get("failed_attempts", 0) + 1


def require_role(*allowed: str):
    """Stop the page unless the logged-in user has an allowed role."""
    import streamlit as st
    user = current_user()
    if user is None or user["role"] not in allowed:
        st.error("You do not have permission to view this page.")
        st.stop()
    return user


# ---------- data scoping (the actual privacy rule) ----------
def scope_students(df, user: dict):
    """Rows a user may see. Enforced here, not just by hiding menu items."""
    role = user.get("role")
    if role == "admin":
        return df
    if role == "teacher":
        return df[df["department"] == user.get("department")]
    if role == "student":
        code = user.get("student_code")
        return df[df["student_code"] == code] if code else df.iloc[0:0]
    return df.iloc[0:0]
