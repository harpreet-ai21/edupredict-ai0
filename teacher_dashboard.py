import plotly.express as px
import streamlit as st

from components.theme import fmt, kpi
from utils.authentication import require_role


def render(df):
    user = require_role("teacher")
    st.title(f"{user.get('department') or 'Department'} Dashboard")
    if df.empty:
        st.info("No students in your department yet.")
        return
    c1, c2, c3, c4 = st.columns(4)
    with c1: kpi("Students", f"{len(df):,}")
    with c2: kpi("Avg marks", fmt(df['final_marks'].mean()))
    with c3: kpi("Avg attendance", fmt(df['attendance_pct'].mean(), "%"))
    with c4: kpi("Below 75% attendance", f"{(df['attendance_pct'] < 75).sum():,}")
    st.write("")
    sem = df.groupby("semester", as_index=False)["final_marks"].mean()
    st.plotly_chart(px.bar(sem, x="semester", y="final_marks", title="Average marks by semester"),
                    use_container_width=True)
    st.subheader("Students needing attention")
    st.caption("Rule: attendance below 75% or final marks below 40. "
               "Model-based risk predictions arrive in Phase 6.")
    watch = df[(df["attendance_pct"] < 75) | (df["final_marks"] < 40)]
    if watch.empty:
        st.success("No students currently match the attention rule.")
    else:
        st.dataframe(watch[["student_code", "name", "semester", "attendance_pct", "internal_marks",
                            "final_marks"]], use_container_width=True, hide_index=True)
