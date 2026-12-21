"""Plotly chart builders. Each returns a figure; the data prep lives in utils/analytics.py."""
import plotly.express as px
import plotly.graph_objects as go

from utils.analytics import band_summary, completion_vs_marks, trend_line

RISK_COLORS = {"Low": "#16A34A", "Medium": "#F59E0B", "High": "#DC2626"}
LAYOUT = dict(margin=dict(l=10, r=10, t=45, b=10), height=360)


def _style(fig):
    fig.update_layout(**LAYOUT)
    return fig


def department_box(df):
    return _style(px.box(df, x="department", y="final_marks", title="Final marks by department"))


def semester_bar(df):
    g = df.groupby("semester", as_index=False)["final_marks"].mean()
    return _style(px.bar(g, x="semester", y="final_marks", title="Average final marks by semester"))


def scatter_with_trend(df, x, title, xlabel):
    d = df.dropna(subset=[x, "final_marks"])
    fig = px.scatter(d, x=x, y="final_marks", opacity=0.35, title=title,
                     labels={x: xlabel, "final_marks": "Final marks"})
    line = trend_line(d[x], d["final_marks"])
    if line is not None:
        fig.add_trace(go.Scatter(x=line[0], y=line[1], mode="lines", name="Trend", line=dict(color="red")))
    return _style(fig)


def completion_bar(df):
    c = completion_vs_marks(df)
    return _style(px.bar(c, x="assignments_completed", y="avg_marks", hover_data=["students"],
                         title="Average marks by assignments completed",
                         labels={"assignments_completed": "Assignments completed (of 10)", "avg_marks": "Avg marks"}))


def attendance_band_bar(df):
    b = band_summary(df, "attendance_pct", [0, 60, 75, 90, 100])
    return _style(px.bar(b, x="band", y="avg_marks", hover_data=["students"],
                         title="Average marks by attendance band"))


def marks_distribution(df):
    return _style(px.histogram(df.dropna(subset=["final_marks"]), x="final_marks", nbins=30,
                               title="Distribution of final marks"))


def risk_distribution(df, col):
    d = df[col].value_counts().reindex(["Low", "Medium", "High"]).fillna(0).reset_index()
    d.columns = ["Risk", "Students"]
    return _style(px.bar(d, x="Risk", y="Students", color="Risk", color_discrete_map=RISK_COLORS,
                         title="Risk category distribution"))


def subject_bar(sub):
    return _style(px.bar(sub, x="avg_final", y="subject", orientation="h", color="department",
                         title="Average final marks by subject"))


def history_line(trend):
    return _style(px.line(trend, x="semester", y=["avg_internal", "avg_final"], markers=True,
                          title="Historical academic trend (all records)"))
