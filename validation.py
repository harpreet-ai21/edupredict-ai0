"""Input validation helpers. Each returns (ok: bool, message: str)."""
import re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
CODE_RE = re.compile(r"^STU\d{5}$")


def validate_email(email: str):
    if not email or not EMAIL_RE.match(email.strip()):
        return False, "Enter a valid email address."
    return True, ""


def validate_password(password: str):
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters."
    if len(password) > 64 or len(password.encode("utf-8")) > 72:
        return False, "Password is too long (64 characters, 72 bytes at most)."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must contain at least one letter and one digit."
    return True, ""


def validate_student_code(code: str):
    if not code or not CODE_RE.match(code.strip().upper()):
        return False, "Student ID must look like STU00001."
    return True, ""


def validate_name(name: str):
    if not name or len(name.strip()) < 2 or len(name) > 150:
        return False, "Enter your full name (2-150 characters)."
    return True, ""


def validate_range(value, low: float, high: float, label: str):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False, f"{label} must be a number."
    if v != v:
        return False, f"{label} is missing."
    if not (low <= v <= high):
        return False, f"{label} must be between {low:g} and {high:g}."
    return True, ""
