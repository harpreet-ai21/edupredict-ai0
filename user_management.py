import streamlit as st

from components.notify import need_database, run_action
from database import repository as repo
from utils.authentication import require_role


def render(engine):
    user = require_role("admin")
    st.title("User Management")
    if need_database(engine):
        return
    users = repo.list_users(engine, user)
    t1, t2 = st.tabs(["Accounts", "Create staff account"])
    with t1:
        st.dataframe(users.drop(columns=["created_at"], errors="ignore"), use_container_width=True, hide_index=True)
        pick = st.selectbox("Account", users["id"].tolist(),
                            format_func=lambda i: users.loc[users["id"] == i, "email"].iloc[0])
        active = bool(users.loc[users["id"] == pick, "is_active"].iloc[0])
        label = "Deactivate account" if active else "Reactivate account"
        if st.button(label):
            run_action(repo.set_user_active, engine, user, pick, not active, success="Account updated.")
    with t2:
        depts = repo.get_departments(engine)
        with st.form("new_staff", clear_on_submit=True):
            name = st.text_input("Full name")
            email = st.text_input("Email")
            pw = st.text_input("Temporary password (8+ characters, letters and digits)", type="password")
            role = st.selectbox("Role", ["teacher", "admin"])
            dept = st.selectbox("Department (teachers)", depts)
            if st.form_submit_button("Create account", use_container_width=True):
                run_action(repo.create_staff_account, engine, user, email, pw, name, role,
                           dept if role == "teacher" else None, success=f"{role.title()} account created.")
