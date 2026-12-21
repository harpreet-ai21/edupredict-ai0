import streamlit as st
from utils.authentication import logout_user

# Menu per role. Access is enforced again inside each view and in data scoping.
MENU = {
    "admin":   ["Overview", "Students", "Records Entry", "User Management",
                "Predictions", "Risk Analysis", "Model Lab", "Analytics", "Reports"],
    "teacher": ["Dashboard", "Students", "Records Entry",
                "Predictions", "Risk Analysis", "Model Lab", "Analytics", "Reports"],
    "student": ["My Dashboard"],
}


def render_sidebar(user: dict, mode: str) -> str:
    with st.sidebar:
        st.markdown("## 🎓 EduPredict AI")
        st.caption("Academic Intelligence System")
        st.divider()
        page = st.radio("Navigation", MENU[user["role"]], label_visibility="collapsed")
        st.divider()
        st.caption(f"**{user['name']}**  \nRole: {user['role'].title()}  \nData source: {mode}")
        if st.button("Log out", use_container_width=True):
            logout_user()
            st.rerun()
    return page
