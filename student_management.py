import pandas as pd
import streamlit as st

from components.notify import need_database, run_action
from components.theme import fmt, kpi
from database import repository as repo
from utils.authentication import require_role
from utils.filters import filter_students
from utils.csv_import import REQUIRED, OPTIONAL, safe_csv, validate_students_csv

PAGE_SIZES = [10, 25, 50]


def _departments(engine, user):
    depts = repo.get_departments(engine)
    return [user["department"]] if user["role"] == "teacher" else depts


def render(df, engine):
    user = require_role("admin", "teacher")
    st.title("Students")
    tabs = st.tabs(["Directory", "Add / Edit / Delete", "Import CSV"])
    with tabs[0]:
        _directory(df, engine, user)
    with tabs[1]:
        _manage(df, engine, user)
    with tabs[2]:
        _import(engine, user)


def _directory(df, engine, user):
    if df.empty:
        st.info("No students found. Add a student or import a CSV.")
        return
    c1, c2, c3 = st.columns([2, 2, 1])
    q = c1.text_input("Search by name or Student ID", placeholder="e.g. Meera or STU00012")
    sems = c2.multiselect("Semester", sorted(df["semester"].unique()))
    size = c3.selectbox("Rows per page", PAGE_SIZES)
    depts = []
    if user["role"] == "admin":
        depts = st.multiselect("Department", sorted(df["department"].unique()))
    view = filter_students(df, q, sems, depts)
    if view.empty:
        st.info("No students match your filters.")
        return

    pages = max(1, -(-len(view) // size))
    page = st.number_input(f"Page (1-{pages})", 1, pages, 1) if pages > 1 else 1
    show = view.iloc[(page - 1) * size: page * size]
    st.dataframe(show.drop(columns=["risk_label"], errors="ignore"), use_container_width=True, hide_index=True)
    st.caption(f"{len(view)} students · page {page} of {pages}")
    st.download_button("Export filtered students (CSV)", safe_csv(view), "students.csv", "text/csv")

    st.divider()
    st.subheader("Student profile")
    code = st.selectbox("Select a student", view["student_code"].tolist(),
                        format_func=lambda c: f"{c} · {view.loc[view['student_code'] == c, 'name'].iloc[0]}")
    r = view[view["student_code"] == code].iloc[0]
    st.caption(f"{r['name']} · {r['department']} · Semester {int(r['semester'])}")
    a, b, c, d = st.columns(4)
    with a: kpi("Attendance", fmt(r['attendance_pct'], "%"))
    with b: kpi("Internal", fmt(r['internal_marks']))
    with c: kpi("Assignments", fmt(r['assignment_score']))
    with d: kpi("Study hrs/day", fmt(r['study_hours']))
    if engine is not None:
        hist = repo.student_history(engine, user, code)
        if hist.empty:
            st.info("No subject-level records for this student yet.")
        else:
            st.dataframe(hist, use_container_width=True, hide_index=True)


def _manage(df, engine, user):
    if need_database(engine):
        return
    depts = _departments(engine, user)
    st.subheader("Add student")
    with st.form("add_student", clear_on_submit=True):
        c1, c2 = st.columns(2)
        code = c1.text_input("Student ID", placeholder="STU00301")
        name = c2.text_input("Full name")
        dept = c1.selectbox("Department", depts)
        sem = c2.number_input("Semester", 1, 8, 1)
        hours = c1.number_input("Study hours per day", 0.0, 24.0, 2.0, 0.5)
        part = c2.number_input("Participation score (0-10)", 0.0, 10.0, 5.0, 0.5)
        if st.form_submit_button("Add student", use_container_width=True):
            run_action(repo.add_student, engine, user, code, name, dept, sem, hours, part,
                       success=f"Student {code.strip().upper()} added.")

    if df.empty:
        return
    st.divider()
    st.subheader("Edit or delete")
    code = st.selectbox("Student", df["student_code"].tolist(), key="edit_pick",
                        format_func=lambda c: f"{c} · {df.loc[df['student_code'] == c, 'name'].iloc[0]}")
    r = df[df["student_code"] == code].iloc[0]
    with st.form(f"edit_{code}"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", r["name"])
        dept = c2.selectbox("Department", depts, index=depts.index(r["department"]) if r["department"] in depts else 0)
        sem = c1.number_input("Semester", 1, 8, int(r["semester"]))
        hours = c2.number_input("Study hours per day", 0.0, 24.0, float(r["study_hours"]), 0.5)
        part = c1.number_input("Participation score (0-10)", 0.0, 10.0, float(r["participation_score"]), 0.5)
        if st.form_submit_button("Save changes", use_container_width=True):
            run_action(repo.update_student, engine, user, code, name, dept, sem, hours, part,
                       success=f"Student {code} updated.")
    with st.expander("Delete this student"):
        st.warning("This permanently deletes the student and all their attendance and marks.")
        sure = st.checkbox(f"I understand. Delete {code}.", key=f"del_ok_{code}")
        if st.button("Delete student", disabled=not sure, type="primary"):
            run_action(repo.delete_student, engine, user, code, success=f"Student {code} deleted.")


def _import(engine, user):
    if need_database(engine):
        return
    st.caption("Required columns: " + ", ".join(REQUIRED))
    st.caption("Optional (all five academic columns together create marks and attendance): "
               + ", ".join(OPTIONAL))
    up = st.file_uploader("Upload a CSV file", type=["csv"])
    if up is None:
        return
    if up.size > 2_000_000:
        st.error("File is larger than 2 MB.")
        return
    try:
        raw = pd.read_csv(up)
    except Exception:
        st.error("Could not read this file as CSV.")
        return
    clean, errors = validate_students_csv(raw, repo.get_departments(engine))
    st.write(f"**{len(clean)}** valid rows, **{len(errors)}** rows with problems.")
    if errors:
        with st.expander("Show problems"):
            st.write("\n".join(f"- {e}" for e in errors[:100]))
    if not clean.empty:
        st.dataframe(clean.head(20), use_container_width=True, hide_index=True)
        if st.button("Import valid rows", type="primary"):
            with st.spinner("Importing..."):
                try:
                    n, skipped = repo.import_students(engine, user, clean)
                except Exception:
                    st.error("Import failed. No changes were saved.")
                    return
            st.cache_data.clear()
            st.success(f"Imported {n} students.")
            if skipped:
                st.warning("Skipped: " + "; ".join(skipped[:20]))
