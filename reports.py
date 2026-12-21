import streamlit as st

from components.prediction_cache import ensure_models, predictions_for
from database import repository as repo
from ml.recommendation_engine import generate_recommendations
from utils import report_generator as rg
from utils.authentication import require_role
from utils.csv_import import safe_csv

TYPES = ["Individual student report", "Academic risk report", "Department performance report",
         "Semester report", "CSV exports"]


def student_pdf(row, engine, user):
    """Build one student's PDF. Used by staff here and by students for their own report."""
    history = None
    if engine is not None:
        try:
            history = repo.student_history(engine, user, row["student_code"])
        except (PermissionError, ValueError):
            history = None
    subj = None
    if history is not None and len(history):
        subj = history[history["semester"] == row["semester"]][["subject", "internal_marks"]]
    recs = generate_recommendations(row, row.get("risk_category"), subj)
    return rg.student_report_pdf(row, row, recs, history), recs


def render(df, engine):
    user = require_role("admin", "teacher")
    st.title("Reports")
    if df.empty:
        st.info("No data available for reports.")
        return
    if not ensure_models():
        return
    pred = predictions_for(df)
    scope = user.get("department") or "All departments"
    kind = st.selectbox("Report type", TYPES)

    if kind == "Individual student report":
        code = st.selectbox("Student", pred["student_code"].tolist(),
                            format_func=lambda c: f"{c} · {pred.loc[pred['student_code'] == c, 'name'].iloc[0]}")
        row = pred[pred["student_code"] == code].iloc[0]
        with st.spinner("Building PDF..."):
            pdf, recs = student_pdf(row, engine, user)
        st.download_button("Download student report (PDF)", pdf, f"report_{code}.pdf", "application/pdf")
        with st.expander("Recommendations included (rule-based)"):
            for r in recs:
                st.write(f"**{r['title']}**: {r['text']} _{r['evidence']}_")
        if engine is not None and st.button("Save these recommendations to the database"):
            try:
                repo.save_recommendations(engine, user, code, recs)
                st.success("Recommendations saved.")
            except (ValueError, PermissionError) as e:
                st.error(str(e))
    elif kind == "Academic risk report":
        thr = st.slider("Flag when P(High risk) is at least", 0.05, 0.90, 0.30, 0.05)
        with st.spinner("Building PDF..."):
            pdf = rg.risk_report_pdf(pred, thr, scope)
        st.download_button("Download risk report (PDF)", pdf, "risk_report.pdf", "application/pdf")
    elif kind == "Department performance report":
        with st.spinner("Building PDF..."):
            pdf = rg.department_report_pdf(pred, scope)
        st.download_button("Download department report (PDF)", pdf, "department_report.pdf", "application/pdf")
    elif kind == "Semester report":
        sem = st.selectbox("Semester", ["All"] + sorted(int(s) for s in pred["semester"].unique()))
        with st.spinner("Building PDF..."):
            pdf = rg.semester_report_pdf(pred, None if sem == "All" else sem, scope)
        st.download_button("Download semester report (PDF)", pdf, "semester_report.pdf", "application/pdf")
    else:
        st.caption("CSV files neutralise spreadsheet formulas in text cells.")
        st.download_button("Academic records (CSV)", safe_csv(df), "academic_records.csv", "text/csv")
        st.download_button("Records with predictions (CSV)",
                           safe_csv(pred.drop(columns=["incomplete_data"])), "records_with_predictions.csv", "text/csv")
