import pandas as pd
import streamlit as st

from ml.prediction import build_prediction_frame, models_available


@st.cache_data(ttl=600, show_spinner="Running the trained models...")
def predictions_for(df: pd.DataFrame) -> pd.DataFrame:
    return build_prediction_frame(df)


def ensure_models() -> bool:
    if not models_available():
        st.error("Trained models were not found in the models/ folder. Run: python -m ml.train_model")
        return False
    return True


MODEL_BADGE = '<span class="badge badge-ml">ML prediction</span>'
RULE_BADGE = '<span class="badge badge-rule">Rule-based</span>'
