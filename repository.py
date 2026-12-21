"""All database reads/writes for students and academic records.

Every write checks the caller's role: admins may manage everything, teachers only
their own department, students nothing. Raises PermissionError / ValueError.
"""
import pandas as pd
from sqlalchemy import text

from utils.authentication import create_user
from utils.csv_import import ACADEMIC
from utils.validation import validate_name, validate_range, validate_student_code

CLASSES_HELD_DEFAULT = 40


# ---------- permissions ----------
def _require_staff(user):
    if user.get("role") not in ("admin", "teacher"):
        raise PermissionError("You do not have permission to do this.")


def _check_dept(user, dept_name):
    _require_staff(user)
    if user["role"] == "teacher" and user.get("department") != dept_name:
        raise PermissionError("Teachers can only manage their own department.")


def _student(conn, code):
    row = conn.execute(
        text("SELECT s.id, s.user_id, s.semester, d.name AS department FROM students s "
             "JOIN departments d ON d.id = s.department_id WHERE s.student_code = :c"),
        {"c": code.strip().upper()}).mappings().first()
    if row is None:
        raise ValueError(f"Student {code} not found.")
    return row


def _check(results):
    for ok, msg in results:
        if not ok:
            raise ValueError(msg)


# ---------- lookups ----------
def get_departments(engine):
    with engine.connect() as c:
        return [r["name"] for r in c.execute(text("SELECT name FROM departments ORDER BY name")).mappings().all()]


def get_subjects(engine, dept_name):
    with engine.connect() as c:
        rows = c.execute(
            text("SELECT sub.id, sub.code, sub.name FROM subjects sub JOIN departments d "
                 "ON d.id = sub.department_id WHERE d.name = :d ORDER BY sub.code"),
            {"d": dept_name}).mappings().all()
    return [dict(r) for r in rows]


def counts(engine):
    q = {"students": "students", "teachers": "teachers", "departments": "departments",
         "records": "academic_records"}
    with engine.connect() as c:
        return {k: c.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for k, t in q.items()}


# ---------- students ----------
def add_student(engine, user, code, name, dept, semester, study_hours, participation):
    _check_dept(user, dept)
    _check([validate_student_code(code), validate_name(name),
            validate_range(semester, 1, 8, "Semester"),
            validate_range(study_hours, 0, 24, "Study hours"),
            validate_range(participation, 0, 10, "Participation")])
    code = code.strip().upper()
    with engine.begin() as c:
        if c.execute(text("SELECT 1 FROM students WHERE student_code = :c"), {"c": code}).scalar():
            raise ValueError(f"Student ID {code} already exists.")
        d = c.execute(text("SELECT id FROM departments WHERE name = :n"), {"n": dept}).scalar()
        if d is None:
            raise ValueError("Unknown department.")
        c.execute(text("INSERT INTO students (student_code, name, department_id, semester, study_hours, "
                       "participation_score) VALUES (:c, :n, :d, :s, :h, :p)"),
                  {"c": code, "n": name.strip(), "d": d, "s": int(semester),
                   "h": float(study_hours), "p": float(participation)})


def update_student(engine, user, code, name, dept, semester, study_hours, participation):
    _check([validate_name(name), validate_range(semester, 1, 8, "Semester"),
            validate_range(study_hours, 0, 24, "Study hours"),
            validate_range(participation, 0, 10, "Participation")])
    with engine.begin() as c:
        s = _student(c, code)
        _check_dept(user, s["department"])      # must manage the current department
        _check_dept(user, dept)                 # and the target department
        d = c.execute(text("SELECT id FROM departments WHERE name = :n"), {"n": dept}).scalar()
        if d is None:
            raise ValueError("Unknown department.")
        c.execute(text("UPDATE students SET name = :n, department_id = :d, semester = :s, "
                       "study_hours = :h, participation_score = :p WHERE id = :i"),
                  {"n": name.strip(), "d": d, "s": int(semester), "h": float(study_hours),
                   "p": float(participation), "i": s["id"]})


def delete_student(engine, user, code):
    with engine.begin() as c:
        s = _student(c, code)
        _check_dept(user, s["department"])
        if s["user_id"] is not None:   # keep the login from outliving its record
            c.execute(text("UPDATE users SET is_active = FALSE WHERE id = :u"), {"u": s["user_id"]})
        c.execute(text("DELETE FROM students WHERE id = :i"), {"i": s["id"]})


# ---------- attendance and marks ----------
def upsert_attendance(engine, user, code, subject_id, semester, held, attended):
    _check([validate_range(semester, 1, 8, "Semester"), validate_range(held, 0, 500, "Classes held"),
            validate_range(attended, 0, 500, "Classes attended")])
    if int(attended) > int(held):
        raise ValueError("Classes attended cannot exceed classes held.")
    with engine.begin() as c:
        s = _student(c, code)
        _check_dept(user, s["department"])
        p = {"s": s["id"], "j": int(subject_id), "sem": int(semester), "h": int(held), "a": int(attended)}
        n = c.execute(text("UPDATE attendance SET classes_held = :h, classes_attended = :a "
                           "WHERE student_id = :s AND subject_id = :j AND semester = :sem"), p).rowcount
        if not n:
            c.execute(text("INSERT INTO attendance (student_id, subject_id, semester, classes_held, "
                           "classes_attended) VALUES (:s, :j, :sem, :h, :a)"), p)


def upsert_record(engine, user, code, subject_id, semester, assignment_score,
                  assignments_completed, internal_marks, prev_sem_marks, final_marks=None):
    _check([validate_range(semester, 1, 8, "Semester"),
            validate_range(assignment_score, 0, 100, "Assignment score"),
            validate_range(assignments_completed, 0, 10, "Assignments completed"),
            validate_range(internal_marks, 0, 100, "Internal marks"),
            validate_range(prev_sem_marks, 0, 100, "Previous semester marks")])
    if final_marks is not None:
        _check([validate_range(final_marks, 0, 100, "Final marks")])
    with engine.begin() as c:
        s = _student(c, code)
        _check_dept(user, s["department"])
        p = {"s": s["id"], "j": int(subject_id), "sem": int(semester), "as_": float(assignment_score),
             "ac": int(assignments_completed), "im": float(internal_marks),
             "pm": float(prev_sem_marks), "fm": None if final_marks is None else float(final_marks)}
        n = c.execute(text("UPDATE academic_records SET assignment_score = :as_, assignments_completed = :ac, "
                           "internal_marks = :im, prev_sem_marks = :pm, final_marks = :fm "
                           "WHERE student_id = :s AND subject_id = :j AND semester = :sem"), p).rowcount
        if not n:
            c.execute(text("INSERT INTO academic_records (student_id, subject_id, semester, assignment_score, "
                           "assignments_completed, internal_marks, prev_sem_marks, final_marks) "
                           "VALUES (:s, :j, :sem, :as_, :ac, :im, :pm, :fm)"), p)


def student_history(engine, user, code):
    """Per-subject academic history. Students may only read their own."""
    with engine.connect() as c:
        s = _student(c, code)
        if user.get("role") == "student":
            own = c.execute(text("SELECT 1 FROM students WHERE id = :i AND user_id = :u"),
                            {"i": s["id"], "u": user.get("id")}).scalar()
            if not own:
                raise PermissionError("You can only view your own records.")
        else:
            _check_dept(user, s["department"])
        rows = c.execute(
            text("SELECT r.semester, sub.name AS subject, r.internal_marks, r.assignment_score, "
                 "r.assignments_completed, r.prev_sem_marks, r.final_marks, "
                 "ROUND(100.0 * a.classes_attended / NULLIF(a.classes_held, 0), 1) AS attendance_pct "
                 "FROM academic_records r JOIN subjects sub ON sub.id = r.subject_id "
                 "LEFT JOIN attendance a ON a.student_id = r.student_id AND a.subject_id = r.subject_id "
                 "AND a.semester = r.semester WHERE r.student_id = :i ORDER BY r.semester, sub.name"),
            {"i": s["id"]}).mappings().all()
    df = pd.DataFrame([dict(r) for r in rows])
    for col in df.columns.difference(["subject"]):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# ---------- bulk import ----------
def import_students(engine, user, clean_df):
    """Insert validated rows. Returns (inserted, skipped_messages)."""
    _require_staff(user)
    inserted, skipped = 0, []
    with engine.begin() as c:
        for _, r in clean_df.iterrows():
            if user["role"] == "teacher" and r["department"] != user.get("department"):
                skipped.append(f"{r['student_code']}: outside your department.")
                continue
            if c.execute(text("SELECT 1 FROM students WHERE student_code = :c"),
                         {"c": r["student_code"]}).scalar():
                skipped.append(f"{r['student_code']}: already exists.")
                continue
            d = c.execute(text("SELECT id FROM departments WHERE name = :n"), {"n": r["department"]}).scalar()
            sid = c.execute(
                text("INSERT INTO students (student_code, name, department_id, semester, study_hours, "
                     "participation_score) VALUES (:c, :n, :d, :s, :h, :p) RETURNING id"),
                {"c": r["student_code"], "n": r["name"], "d": d, "s": int(r["semester"]),
                 "h": float(r["study_hours"]), "p": float(r["participation_score"])}).scalar()
            if all(col in clean_df.columns for col in ACADEMIC):
                fm = r.get("final_marks")
                fm = None if fm is None or pd.isna(fm) else float(fm)
                for sub in c.execute(text("SELECT id FROM subjects WHERE department_id = :d"),
                                     {"d": d}).mappings().all():
                    c.execute(text("INSERT INTO attendance (student_id, subject_id, semester, classes_held, "
                                   "classes_attended) VALUES (:s, :j, :sem, :h, :a)"),
                              {"s": sid, "j": sub["id"], "sem": int(r["semester"]), "h": CLASSES_HELD_DEFAULT,
                               "a": int(round(float(r["attendance_pct"]) / 100 * CLASSES_HELD_DEFAULT))})
                    c.execute(text("INSERT INTO academic_records (student_id, subject_id, semester, "
                                   "assignment_score, assignments_completed, internal_marks, prev_sem_marks, "
                                   "final_marks) VALUES (:s, :j, :sem, :a, :ac, :im, :pm, :fm)"),
                              {"s": sid, "j": sub["id"], "sem": int(r["semester"]),
                               "a": float(r["assignment_score"]), "ac": int(r["assignments_completed"]),
                               "im": float(r["internal_marks"]), "pm": float(r["prev_sem_marks"]), "fm": fm})
            inserted += 1
    return inserted, skipped


# ---------- user administration (admin only) ----------
def _require_admin(user):
    if user.get("role") != "admin":
        raise PermissionError("Administrator access required.")


def list_users(engine, user):
    _require_admin(user)
    with engine.connect() as c:
        rows = c.execute(text("SELECT id, email, full_name, role, is_active, created_at FROM users "
                              "ORDER BY id")).mappings().all()
    return pd.DataFrame([dict(r) for r in rows])


def create_staff_account(engine, user, email, password, full_name, role, dept=None):
    _require_admin(user)
    if role not in ("admin", "teacher"):
        raise ValueError("Role must be admin or teacher.")
    if role == "teacher" and not dept:
        raise ValueError("Choose a department for the teacher.")
    if role == "teacher" and dept not in get_departments(engine):
        raise ValueError("Unknown department.")
    uid = create_user(engine, email, password, full_name, role)
    if role == "teacher":
        with engine.begin() as c:
            d = c.execute(text("SELECT id FROM departments WHERE name = :n"), {"n": dept}).scalar()
            c.execute(text("INSERT INTO teachers (user_id, department_id) VALUES (:u, :d)"),
                      {"u": uid, "d": d})
    return uid


def set_user_active(engine, user, user_id, active: bool):
    _require_admin(user)
    if int(user_id) == user.get("id") and not active:
        raise ValueError("You cannot deactivate your own account.")
    with engine.begin() as c:
        c.execute(text("UPDATE users SET is_active = :a WHERE id = :i"), {"a": bool(active), "i": int(user_id)})


# ---------- stored predictions ----------
def save_predictions(engine, user, pred_df, model_version):
    """Store model predictions (needs columns student_code, predicted_marks, risk_category, p_high).
    p_high is saved in predictions.risk_probability (probability of High risk). Returns rows saved."""
    _require_staff(user)
    with engine.begin() as c:
        lookup = {r["student_code"]: (r["id"], r["department"]) for r in c.execute(
            text("SELECT s.student_code, s.id, d.name AS department FROM students s "
                 "JOIN departments d ON d.id = s.department_id")).mappings().all()}
        rows = []
        for _, r in pred_df.iterrows():
            if r["student_code"] not in lookup:
                raise ValueError(f"Student {r['student_code']} not found.")
            sid, dept = lookup[r["student_code"]]
            _check_dept(user, dept)
            rows.append({"s": sid, "m": float(r["predicted_marks"]), "c": r["risk_category"],
                         "p": float(r["p_high"]), "v": model_version})
        if rows:
            c.execute(text("INSERT INTO predictions (student_id, predicted_marks, risk_category, "
                           "risk_probability, model_version) VALUES (:s, :m, :c, :p, :v)"), rows)
    return len(rows)


def prediction_history(engine, user, code):
    with engine.connect() as c:
        s = _student(c, code)
        if user.get("role") == "student":
            if not c.execute(text("SELECT 1 FROM students WHERE id = :i AND user_id = :u"),
                             {"i": s["id"], "u": user.get("id")}).scalar():
                raise PermissionError("You can only view your own predictions.")
        else:
            _check_dept(user, s["department"])
        rows = c.execute(text("SELECT created_at, predicted_marks, risk_category, risk_probability, "
                              "model_version FROM predictions WHERE student_id = :i ORDER BY id"),
                         {"i": s["id"]}).mappings().all()
    return pd.DataFrame([dict(r) for r in rows])


# ---------- stored recommendations ----------
def save_recommendations(engine, user, code, recs):
    """Replace a student's stored recommendations with a new rule-based set."""
    with engine.begin() as c:
        s = _student(c, code)
        _check_dept(user, s["department"])
        c.execute(text("DELETE FROM recommendations WHERE student_id = :i"), {"i": s["id"]})
        rows = [{"i": s["id"], "r": r["rule_id"][:40], "t": f"{r['title']}: {r['text']} ({r['evidence']})"}
                for r in recs]
        if rows:
            c.execute(text("INSERT INTO recommendations (student_id, rule_id, text, source) "
                           "VALUES (:i, :r, :t, 'rule_based')"), rows)
    return len(recs)


# ---------- aggregate analytics ----------
def _dept_filter(user):
    _require_staff(user)
    return ("WHERE d.name = :dept", {"dept": user["department"]}) if user["role"] == "teacher" else ("", {})


def subject_averages(engine, user):
    where, params = _dept_filter(user)
    with engine.connect() as c:
        rows = c.execute(text(
            "SELECT sub.name AS subject, d.name AS department, ROUND(AVG(r.final_marks), 1) AS avg_final, "
            "ROUND(AVG(r.internal_marks), 1) AS avg_internal, COUNT(*) AS records "
            "FROM academic_records r JOIN subjects sub ON sub.id = r.subject_id "
            "JOIN departments d ON d.id = sub.department_id " + where +
            " GROUP BY sub.name, d.name ORDER BY avg_final"), params).mappings().all()
    df = pd.DataFrame([dict(r) for r in rows])
    for col in ("avg_final", "avg_internal"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def semester_trend(engine, user):
    where, params = _dept_filter(user)
    with engine.connect() as c:
        rows = c.execute(text(
            "SELECT r.semester, ROUND(AVG(r.final_marks), 1) AS avg_final, "
            "ROUND(AVG(r.internal_marks), 1) AS avg_internal, COUNT(*) AS records "
            "FROM academic_records r JOIN students s ON s.id = r.student_id "
            "JOIN departments d ON d.id = s.department_id " + where +
            " GROUP BY r.semester ORDER BY r.semester"), params).mappings().all()
    df = pd.DataFrame([dict(r) for r in rows])
    for col in ("avg_final", "avg_internal"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
