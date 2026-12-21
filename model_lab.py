import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ml.evaluation import threshold_tradeoff
from utils.authentication import require_role

MODELS = Path(__file__).resolve().parent.parent / "models"


def render():
    require_role("admin", "teacher")
    st.title("Model Lab")
    path = MODELS / "metrics.json"
    if not path.exists():
        st.error("No metrics found. Run: python -m ml.train_model")
        return
    m = json.loads(path.read_text())
    d, reg, cls = m["dataset"], m["regression"], m["classification"]
    st.caption(f"Version {m['version']} · trained {m['trained_at']} · data: {d['source']} "
               f"({d['train_rows']} train / {d['test_rows']} test) · {d['cv_folds']}-fold CV")
    st.warning("Trained on a synthetic dataset. Scores show the pipeline works, not real-campus accuracy.")

    t1, t2, t3, t4 = st.tabs(["Marks model", "Risk model", "Calibration & thresholds", "Method"])
    with t1:
        st.write(f"**Deployed:** {reg['selected']}")
        st.dataframe(pd.DataFrame(reg["comparison"]), use_container_width=True, hide_index=True)
        st.caption("Linear Regression is a baseline. It scores well because the synthetic data is close to linear.")
        tp = pd.read_csv(MODELS / "test_predictions.csv")
        fig = px.scatter(tp, x="actual_marks", y="predicted_marks", opacity=.5,
                         title="Actual vs predicted marks (held-out test set)")
        fig.add_shape(type="line", x0=0, y0=0, x1=100, y1=100, line=dict(dash="dash", color="red"))
        st.plotly_chart(fig, use_container_width=True)
        imp = pd.DataFrame(reg["importance"])
        st.plotly_chart(px.bar(imp, x="importance", y="feature", orientation="h",
                               title="Permutation importance (increase in RMSE when shuffled)"),
                        use_container_width=True)
    with t2:
        st.write(f"**Deployed:** {cls['selected']}")
        st.dataframe(pd.DataFrame(cls["comparison"]), use_container_width=True, hide_index=True)
        cm, labels = cls["test"]["confusion_matrix"], cls["test"]["labels"]
        fig = go.Figure(go.Heatmap(z=cm, x=labels, y=labels, text=cm, texttemplate="%{text}",
                                   colorscale="Blues", showscale=False))
        fig.update_layout(title="Confusion matrix (test set)", xaxis_title="Predicted", yaxis_title="Actual")
        st.plotly_chart(fig, use_container_width=True)
        pc = pd.DataFrame(cls["test"]["per_class"]).T.loc[labels, ["precision", "recall", "f1-score", "support"]]
        st.dataframe(pc.round(3), use_container_width=True)
        imp = pd.DataFrame(cls["importance"])
        st.plotly_chart(px.bar(imp, x="importance", y="feature", orientation="h",
                               title="Permutation importance (drop in macro-F1 when shuffled)"),
                        use_container_width=True)
    with t3:
        cal = cls["calibration"]
        st.write(f"Method: {cal['method']}. Multiclass Brier score (lower is better): "
                 f"{cal['brier_multiclass_uncalibrated']} before, {cal['brier_multiclass_calibrated']} after.")
        rel = pd.DataFrame(cal["reliability_high_calibrated"])
        fig = px.scatter(rel, x="mean_predicted", y="observed", size="n", title="Reliability: P(High risk)")
        fig.add_shape(type="line", x0=0, y0=0, x1=1, y1=1, line=dict(dash="dash"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Points near the dashed line mean the stated probabilities match what actually happened.")
        tp = pd.read_csv(MODELS / "test_predictions.csv")
        st.subheader("Flagging threshold trade-off")
        st.dataframe(threshold_tradeoff(tp["actual_risk"], tp["p_high"], (0.1, 0.2, 0.3, 0.4, 0.5)),
                     use_container_width=True, hide_index=True)
    with t4:
        st.markdown("""
**Prediction timing.** Models use only information available before the final exam. Final marks are a target, never an input.

**Pipeline.** Cleaning, median/mode imputation, feature engineering (assignment completion rate, internal minus previous marks, low-attendance flag, engagement index), one-hot encoding, scaling, model.

**Validation.** 80/20 stratified split. Models are chosen by cross-validation on the training set. The test set is used only for the numbers above.

**Explanations.** For each student, each indicator is replaced by the typical student's value. If the model's risk estimate falls, that indicator is raising the student's risk. This explains the model, it is not proof of cause.
""")
        for lim in m["limitations"]:
            st.write("- " + lim)
        figs = MODELS / "figures"
        if figs.exists():
            with st.expander("Static figures from training"):
                for f in sorted(figs.glob("*.png")):
                    st.image(str(f), caption=f.stem.replace("_", " "))
