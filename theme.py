import streamlit as st

CSS = """
<style>
.block-container {padding-top: 1.5rem; max-width: 1200px;}
.kpi {background:#fff; border-radius:14px; padding:16px 18px;
      box-shadow:0 1px 3px rgba(15,23,42,.08); border-left:5px solid #4F46E5;}
.kpi .label {font-size:.8rem; color:#64748B; text-transform:uppercase; letter-spacing:.04em;}
.kpi .value {font-size:1.8rem; font-weight:700; color:#0F172A;}
.badge {display:inline-block; padding:2px 10px; border-radius:999px; font-size:.75rem; font-weight:600;}
.badge-ml {background:#E0E7FF; color:#3730A3;}
.badge-rule {background:#FEF3C7; color:#92400E;}
.demo-banner {background:#FEF3C7; color:#92400E; padding:8px 14px; border-radius:10px; margin-bottom:12px;}
[data-testid="stSidebar"] {background:#0F172A;}
[data-testid="stSidebar"] * {color:#E2E8F0;}
</style>
"""


def apply_theme():
    st.markdown(CSS, unsafe_allow_html=True)


def kpi(label: str, value: str):
    st.markdown(f'<div class="kpi"><div class="label">{label}</div>'
                f'<div class="value">{value}</div></div>', unsafe_allow_html=True)


def fmt(value, suffix: str = "", decimals: int = 1) -> str:
    """Format a number for display, or an em dash when it is missing."""
    try:
        if value is None or value != value:
            return "—"
        return f"{float(value):.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return "—"
