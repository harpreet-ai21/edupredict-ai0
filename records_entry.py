import plotly.express as px
import streamlit as st

from components.notify import need_database, run_action
from database import repository as repo
from utils.authentication import require_role


def render(df, engine):
    user = require_role("admin", "teacher")
    st.title("Attendance & Academic Records")
    if need_database(engine):
        return
    if df.empty:
        st.info("No students available.")
        return

    code = st.selectbox("Student", df["student_code"].tolist(),
                        format_func=lambda c: f"{c} · {df.loc[df['student_code'] == c, 'name'].iloc[0]}")
    r = df[df["student_code"] == code].iloc[0]
    subjects = repo.get_subjects(engine, r["department"])
    if not subjects:
        st.warning(f"No subjects are defined for {r['department']} yet, so marks cannot be entered.")
        return
    c1, c2 = st.columns(2)
    sem = c1.number_input("Semester", 1, 8, int(r["semester"]))
    subj = c2.selectbox("Subject", subjects, format_func=lambda s: f"{s['code']} · {s['name']}")

    left, right = st.columns(2)
    with left:
        st.subheader("Attendance")
        with st.form("att_form"):
            held = st.number_input("Classes held", 0, 500, 40)
            attended = st.number_input("Classes attended", 0, 500, 36)
            if held:
                st.caption(f"Attendance: {attended / held * 100:.1f}%")
            if st.form_submit_button("Save attendance", use_container_width=True):
                run_action(repo.upsert_attendance, engine, user, code, subj["id"], sem, held, attended,
                           success="Attendance saved.")
    with right:
        st.subheader("Marks")
        with st.form("marks_form"):
            a1, a2 = st.columns(2)
            assign = a1.number_input("Assignment score", 0.0, 100.0, 60.0)
            done = a2.number_input("Assignments completed (of 10)", 0, 10, 6)
            internal = a1.number_input("Internal marks", 0.0, 100.0, 55.0)
            prev = a2.number_input("Previous semester marks", 0.0, 100.0, 55.0)
            has_final = st.checkbox("Final marks are available")
            final = st.number_input("Final marks", 0.0, 100.0, 50.0)
            if st.form_submit_button("Save marks", use_container_width=True):
                run_action(repo.upsert_record, engine, user, code, subj["id"], sem, assign, done,
                           internal, prev, final if has_final else None, success="Marks saved.")

    st.divider()
    st.subheader("Academic history")
    hist = repo.student_history(engine, user, code)
    if hist.empty:
        st.info("No records yet for this student.")
        return
    st.dataframe(hist, use_container_width=True, hide_index=True)
    trend = hist.groupby("semester", as_index=False)[["internal_marks", "assignment_score"]].mean()
    st.plotly_chart(px.line(trend, x="semester", y=["internal_marks", "assignment_score"], markers=True,
                            title="Progress by semester (average across subjects)"), use_container_width=True)
