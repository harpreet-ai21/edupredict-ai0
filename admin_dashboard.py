import plotly.express as px
import streamlit as st

from components.theme import fmt, kpi


def render(df, totals=None):
    """df: students in scope. totals: database counts (admin only) or None in demo mode."""
    st.title("Overview")
    if df.empty:
        st.info("No student records yet.")
        return
    totals = totals or {}
    scored = df.dropna(subset=["final_marks"])
    pass_pct = (scored["final_marks"] >= 40).mean() * 100 if len(scored) else None

    r1 = st.columns(4)
    with r1[0]: kpi("Students", f"{totals.get('students', len(df)):,}")
    with r1[1]: kpi("Teachers", str(totals["teachers"]) if "teachers" in totals else "—")
    with r1[2]: kpi("Departments", str(totals.get("departments", df["department"].nunique())))
    with r1[3]: kpi("Academic records", f"{totals['records']:,}" if "records" in totals else "—")
    st.write("")
    r2 = st.columns(4)
    with r2[0]: kpi("Avg marks", fmt(df["final_marks"].mean()))
    with r2[1]: kpi("Avg attendance", fmt(df["attendance_pct"].mean(), "%"))
    with r2[2]: kpi("High risk (by marks)", f"{(df['risk_label'] == 'High').sum():,}")
    with r2[3]: kpi("Pass rate", fmt(pass_pct, "%"))
    st.write("")

    left, right = st.columns(2)
    dept = df.groupby("department", as_index=False)["final_marks"].mean()
    left.plotly_chart(px.bar(dept, x="department", y="final_marks",
                             title="Average marks by department"), use_container_width=True)
    sem = df.groupby("semester", as_index=False)["final_marks"].mean()
    right.plotly_chart(px.line(sem, x="semester", y="final_marks", markers=True,
                               title="Average marks by semester"), use_container_width=True)
    st.caption("Pass = final marks of 40 or more. Risk here is derived from final marks; "
               "trained-model risk predictions are added in Phases 5-6.")
