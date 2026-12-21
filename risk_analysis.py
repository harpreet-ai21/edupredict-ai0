import plotly.express as px
import streamlit as st

from components.prediction_cache import MODEL_BADGE, RULE_BADGE, ensure_models, predictions_for
from components.theme import kpi
from ml.prediction import DISCLAIMER
from ml.recommendation_engine import generate_recommendations
from utils.authentication import require_role
from utils.csv_import import safe_csv

COLORS = {"Low": "#16A34A", "Medium": "#F59E0B", "High": "#DC2626"}


def render(df, engine=None):
    require_role("admin", "teacher")
    st.title("Academic Risk Analysis")
    if not ensure_models():
        return
    if df.empty:
        st.info("No students to analyse.")
        return
    st.markdown(MODEL_BADGE + "  Risk probabilities come from a calibrated classifier. " + DISCLAIMER,
                unsafe_allow_html=True)
    pred = predictions_for(df)

    st.subheader("Flag students for review")
    thr = st.slider("Flag when the probability of High risk is at least", 0.05, 0.90, 0.30, 0.05)
    st.caption("On the held-out test set, 0.30 caught about 80% of truly high-risk students with about 71% "
               "precision. Lower thresholds catch more but raise more false alarms. See Model Lab for the full table.")
    flagged = pred[pred["p_high"] >= thr].sort_values("p_high", ascending=False)

    a, b, c = st.columns(3)
    with a: kpi("Students", f"{len(pred):,}")
    with b: kpi("Flagged for review", f"{len(flagged):,}")
    with c: kpi("Predicted High (top class)", f"{(pred['risk_category'] == 'High').sum():,}")
    st.write("")

    dist = pred["risk_category"].value_counts().reindex(["Low", "Medium", "High"]).fillna(0).reset_index()
    dist.columns = ["Risk", "Students"]
    l, r = st.columns(2)
    l.plotly_chart(px.bar(dist, x="Risk", y="Students", color="Risk", color_discrete_map=COLORS,
                          title="Predicted risk distribution"), use_container_width=True)
    dept = pred.groupby(["department", "risk_category"]).size().reset_index(name="Students")
    r.plotly_chart(px.bar(dept, x="department", y="Students", color="risk_category",
                          color_discrete_map=COLORS, title="Risk by department"), use_container_width=True)

    st.subheader("Flagged students")
    if flagged.empty:
        st.success("No students reach this threshold.")
        return
    table = flagged[["student_code", "name", "department", "semester", "risk_category", "p_high",
                     "risk_factors", "attendance_pct", "internal_marks"]]
    st.dataframe(table.head(200), use_container_width=True, hide_index=True)
    st.download_button("Download flagged students (CSV)", safe_csv(table), "flagged_students.csv", "text/csv")

    st.subheader("Student detail")
    code = st.selectbox("Student", flagged["student_code"].tolist(),
                        format_func=lambda c: f"{c} · {flagged.loc[flagged['student_code'] == c, 'name'].iloc[0]}")
    s = flagged[flagged["student_code"] == code].iloc[0]
    st.write(f"**{s['name']}**: {s['risk_category']} risk, P(High) = {s['p_high']:.0%}, "
             f"confidence in category {s['risk_confidence']:.0%}")
    if s["incomplete_data"]:
        st.warning("Some inputs for this student are missing, so the estimate is less reliable.")
    st.markdown(MODEL_BADGE + f" Main contributing indicators: **{s['risk_factors']}**", unsafe_allow_html=True)
    st.markdown(RULE_BADGE + " Recommended actions", unsafe_allow_html=True)
    for rec in generate_recommendations(s, s["risk_category"]):
        st.write(f"**{rec['title']}**: {rec['text']}  \n_{rec['evidence']}_")
