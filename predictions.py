import pandas as pd
import plotly.express as px
import streamlit as st

from components.notify import flash
from components.prediction_cache import MODEL_BADGE, ensure_models, predictions_for
from components.theme import fmt, kpi
from database import repository as repo
from ml.prediction import (DISCLAIMER, build_prediction_frame, model_info, risk_contributions,
                           top_risk_factors)
from ml.preprocessing import RAW_FEATURES
from utils.authentication import require_role
from utils.csv_import import safe_csv
from utils.filters import filter_students

SHOW_COLS = ["student_code", "name", "department", "semester", "predicted_marks", "performance_category",
             "risk_category", "risk_confidence", "p_high", "risk_factors"]


def render(df, engine):
    user = require_role("admin", "teacher")
    st.title("Performance Predictions")
    if not ensure_models():
        return
    st.markdown(MODEL_BADGE, unsafe_allow_html=True)
    info = model_info()
    st.caption(f"Marks model: {info['performance_model']} · Risk model: {info['risk_model']} · "
               f"{info['version']}. {DISCLAIMER}")
    t1, t2 = st.tabs(["Cohort predictions", "What-if predictor"])
    with t1:
        _cohort(df, engine, user, info)
    with t2:
        _what_if(df)


def _cohort(df, engine, user, info):
    if df.empty:
        st.info("No students to predict for.")
        return
    pred = predictions_for(df)
    a, b, c = st.columns(3)
    with a: kpi("Avg predicted marks", fmt(pred["predicted_marks"].mean()))
    with b: kpi("Predicted High risk", f"{(pred['risk_category'] == 'High').sum():,}")
    with c: kpi("Incomplete inputs", f"{int(pred['incomplete_data'].sum())}")
    st.write("")
    q = st.text_input("Search name or Student ID", key="pred_q")
    view = filter_students(pred, q)
    if view.empty:
        st.info("No students match your search.")
        return
    st.dataframe(view[SHOW_COLS].head(200), use_container_width=True, hide_index=True)
    st.caption(f"Showing up to 200 of {len(view)} rows. The CSV contains all of them. "
               "Risk factors list indicators that raise the model's risk estimate above the typical student.")
    left, right = st.columns(2)
    left.download_button("Download predictions (CSV)", safe_csv(view[SHOW_COLS]), "predictions.csv", "text/csv")
    if engine is not None and right.button("Save these predictions to the database"):
        try:
            n = repo.save_predictions(engine, user, view, info["version"])
            flash(f"Saved {n} predictions.")
            st.rerun()
        except (ValueError, PermissionError) as e:
            st.error(str(e))
    st.plotly_chart(px.histogram(pred, x="predicted_marks", nbins=30, title="Distribution of predicted marks"),
                    use_container_width=True)


def _what_if(df):
    st.caption("Enter hypothetical values to see what the trained models predict. Nothing is saved.")
    depts = sorted(df["department"].unique()) if not df.empty else ["Data Science"]
    c1, c2, c3 = st.columns(3)
    vals = {
        "attendance_pct": c1.slider("Attendance %", 0, 100, 75),
        "prev_sem_marks": c2.slider("Previous semester marks", 0, 100, 60),
        "internal_marks": c3.slider("Internal marks", 0, 100, 58),
        "assignment_score": c1.slider("Assignment score", 0, 100, 60),
        "assignments_completed": c2.slider("Assignments completed (of 10)", 0, 10, 6),
        "study_hours": c3.slider("Study hours per day", 0.0, 12.0, 3.0, 0.5),
        "participation_score": c1.slider("Participation (0-10)", 0.0, 10.0, 5.0, 0.5),
        "semester": c2.slider("Semester", 1, 8, 3),
        "department": c3.selectbox("Department", depts)}
    row = pd.DataFrame([vals])[RAW_FEATURES]
    out = build_prediction_frame(row).iloc[0]
    a, b, c = st.columns(3)
    with a: kpi("Predicted marks", fmt(out["predicted_marks"]))
    with b: kpi("Performance band", out["performance_category"])
    with c: kpi("Risk category", f"{out['risk_category']} ({out['risk_confidence']:.0%})")
    probs = pd.DataFrame({"Risk": ["Low", "Medium", "High"],
                          "Probability": [out["p_low"], out["p_medium"], out["p_high"]]})
    st.plotly_chart(px.bar(probs, x="Risk", y="Probability", range_y=[0, 1], title="Model probability by risk class"),
                    use_container_width=True)
    factors = top_risk_factors(risk_contributions(row).iloc[0])
    if factors:
        st.write("**Indicators raising the risk estimate:** " + ", ".join(f["indicator"] for f in factors))
    else:
        st.success("No indicator raises risk above the typical student.")
