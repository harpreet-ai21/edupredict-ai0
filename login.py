import streamlit as st
from utils.authentication import (authenticate, demo_user, login_user, record_failed_attempt,
                                  register_student, too_many_attempts)


def render(engine, mode: str):
    st.markdown("## 🎓 EduPredict AI")
    st.caption("AI-Powered Student Performance Prediction and Academic Intelligence System")

    if mode == "demo":
        st.info("Demo mode: no database is connected, so you can explore with a passwordless "
                "demo identity using synthetic data.")
        cols = st.columns(3)
        for col, role in zip(cols, ("admin", "teacher", "student")):
            if col.button(f"Continue as {role.title()}", use_container_width=True, key=f"demo_{role}"):
                login_user(demo_user(role))
                st.rerun()
        return

    login_tab, register_tab = st.tabs(["Log in", "Student registration"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in", use_container_width=True)
        if submitted:
            if too_many_attempts():
                st.error("Too many failed attempts. Refresh the page and try again later.")
            else:
                with st.spinner("Signing in..."):
                    user = authenticate(engine, email, password)
                if user:
                    login_user(user)
                    st.rerun()
                else:
                    record_failed_attempt()
                    st.error("Invalid email or password.")

    with register_tab:
        st.caption("Students claim their existing institutional record. "
                   "Teacher and admin accounts are created by an administrator.")
        with st.form("register_form"):
            name = st.text_input("Full name (as on your student record)")
            code = st.text_input("Student ID (e.g. STU00001)")
            email_r = st.text_input("Email", key="reg_email")
            pw1 = st.text_input("Password (8+ characters, letters and digits)", type="password", key="reg_pw1")
            pw2 = st.text_input("Confirm password", type="password", key="reg_pw2")
            go = st.form_submit_button("Create account", use_container_width=True)
        if go:
            if pw1 != pw2:
                st.error("Passwords do not match.")
            else:
                ok, msg = register_student(engine, email_r, pw1, name, code)
                (st.success if ok else st.error)(msg)
