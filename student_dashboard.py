import streamlit as st

from components.prediction_cache import MODEL_BADGE, RULE_BADGE, predictions_for
from components.theme import fmt, kpi
from ml.prediction import DISCLAIMER, models_available
from ml.recommendation_engine import generate_recommendations
from utils.authentication import require_role, scope_students


def render(df, engine=None):
    user = require_role("student")
    own = scope_students(df, user)          # only this student's row ever reaches the page
    st.title("My Dashboard")
    if own.empty:
        st.info("No academic record is linked to your account yet.")
        return
    r = own.iloc[0]
    st.caption(f"{r['name']} · {r['student_code']} · {r['department']} · Semester {int(r['semester'])}")
    c1, c2, c3, c4 = st.columns(4)
    with c1: kpi("Attendance", fmt(r['attendance_pct'], "%"))
    with c2: kpi("Internal marks", fmt(r['internal_marks']))
    with c3: kpi("Assignments", fmt(r['assignment_score']))
    with c4: kpi("Study hours/day", fmt(r['study_hours']))

    st.subheader("My prediction")
    if not models_available():
        st.info("Predictions are not available right now.")
        return
    p = predictions_for(own).iloc[0]
    st.markdown(MODEL_BADGE, unsafe_allow_html=True)
    a, b, c = st.columns(3)
    with a: kpi("Predicted marks", fmt(p["predicted_marks"]))
    with b: kpi("Performance band", p["performance_category"])
    with c: kpi("Risk level", p["risk_category"])
    if p["incomplete_data"]:
        st.warning("Some of your records are missing, so this estimate is less reliable.")
    st.write(f"**Main indicators:** {p['risk_factors']}")
    st.caption(DISCLAIMER + " Talk to your teacher about any concerns.")

    st.subheader("My recommendations")
    st.markdown(RULE_BADGE + " Based on your recorded marks and attendance", unsafe_allow_html=True)
    for rec in generate_recommendations(p, p["risk_category"]):
        st.write(f"**{rec['title']}**: {rec['text']}  \n_{rec['evidence']}_")
    from views.reports import student_pdf
    pdf, _ = student_pdf(p, engine, user)
    st.download_button("Download my report (PDF)", pdf, f"my_report_{p['student_code']}.pdf", "application/pdf")
    st.info("Progress charts and history arrive in Phase 9.")
