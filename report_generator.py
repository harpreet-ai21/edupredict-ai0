"""PDF report generation with ReportLab (free, pure Python).

All text from the database is XML-escaped before it reaches ReportLab, so names such as
"<b>x</b> & Co" cannot break layout or inject markup. Built-in Helvetica covers Latin
characters only. Non-Latin names would need a bundled TTF font (see README, future scope).
"""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.analytics import department_stats

BRAND = colors.HexColor("#4F46E5")
LIGHT = colors.HexColor("#EEF2FF")
DISCLAIMER = ("Predictions and risk levels are model estimates for decision support, not guaranteed outcomes. "
              "Recommendations are rule-based, derived from the recorded data.")
_styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=_styles["Heading1"], textColor=BRAND, fontSize=18, spaceAfter=4)
H2 = ParagraphStyle("H2", parent=_styles["Heading2"], textColor=colors.HexColor("#0F172A"), fontSize=12, spaceBefore=10)
BODY = ParagraphStyle("Body", parent=_styles["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, textColor=colors.HexColor("#64748B"))
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=8, leading=10)


def _p(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def _fmt(v, suffix="", d=1):
    try:
        if v is None or v != v:
            return "-"
        return f"{float(v):.{d}f}{suffix}"
    except (TypeError, ValueError):
        return str(v)


def _table(rows, header, widths=None, wrap_cols=()):
    data = [[_p(h, CELL) for h in header]]
    for r in rows:
        data.append([_p(c, CELL) if i in wrap_cols else str(c) for i, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), LIGHT), ("FONTSIZE", (0, 1), (-1, -1), 8),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")])]))
    return t


def _bar_chart(labels, values, ymax=100):
    if not len(labels):
        return Spacer(1, 1)
    d = Drawing(170 * mm, 55 * mm)
    c = VerticalBarChart()
    c.x, c.y, c.width, c.height = 12 * mm, 14 * mm, 150 * mm, 36 * mm
    c.data = [[float(v) for v in values]]
    c.categoryAxis.categoryNames = [str(l)[:18] for l in labels]
    c.categoryAxis.labels.fontSize = 7
    c.categoryAxis.labels.angle = 20
    c.categoryAxis.labels.boxAnchor = "ne"
    top = max(c.data[0])
    c.valueAxis.valueMin = 0
    c.valueAxis.valueMax = ymax if ymax is not None else max(1.0, top * 1.15)
    c.valueAxis.labels.fontSize = 7
    c.bars[0].fillColor = BRAND
    d.add(c)
    return d


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(15 * mm, 9 * mm, "EduPredict AI. " + DISCLAIMER[:95] + "...")
    canvas.drawRightString(195 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _build(title, subtitle, story) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=18 * mm, title=title, author="EduPredict AI")
    head = [_p(title, H1), _p(f"{subtitle}  |  Generated {datetime.now():%d %b %Y %H:%M}", SMALL), Spacer(1, 6)]
    tail = [Spacer(1, 10), _p(DISCLAIMER, SMALL)]
    doc.build(head + story + tail, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


# ---------------- individual student ----------------
def student_report_pdf(student, prediction=None, recommendations=None, history: pd.DataFrame = None) -> bytes:
    """student: dict/Series of the overview row. prediction: dict/Series from the models (optional)."""
    s = student
    story = [_p("Academic profile", H2),
             _table([[s.get("student_code"), s.get("name"), s.get("department"), int(s.get("semester"))]],
                    ["Student ID", "Name", "Department", "Semester"], wrap_cols=(1, 2)),
             _p("Current indicators", H2),
             _table([[_fmt(s.get("attendance_pct"), "%"), _fmt(s.get("internal_marks")),
                      _fmt(s.get("assignment_score")), _fmt(s.get("assignments_completed"), "", 0),
                      _fmt(s.get("prev_sem_marks")), _fmt(s.get("study_hours")), _fmt(s.get("participation_score"))]],
                    ["Attendance", "Internal", "Assignment score", "Assignments done", "Prev. sem",
                     "Study hrs/day", "Participation"])]
    if prediction is not None:
        p = prediction
        story += [_p("Model prediction (ML)", H2),
                  _table([[_fmt(p.get("predicted_marks")), p.get("performance_category"), p.get("risk_category"),
                           _fmt(p.get("p_high") * 100 if p.get("p_high") is not None else None, "%", 0)]],
                         ["Predicted marks", "Performance band", "Risk level", "P(High risk)"]),
                  _p("Main indicators raising the risk estimate: " + str(p.get("risk_factors") or "None"), BODY)]
        if p.get("incomplete_data"):
            story.append(_p("Note: some inputs were missing, so this estimate is less reliable.", SMALL))
    if recommendations:
        story.append(_p("Recommendations (rule-based)", H2))
        story.append(_table([[r["priority"], r["title"], r["text"], r["evidence"]] for r in recommendations],
                            ["Priority", "Area", "Suggested action", "Evidence"],
                            widths=[16 * mm, 38 * mm, 78 * mm, 48 * mm], wrap_cols=(1, 2, 3)))
    if history is not None and len(history):
        story.append(_p("Academic history by subject", H2))
        rows = [[int(r["semester"]), r["subject"], _fmt(r["attendance_pct"], "%"), _fmt(r["internal_marks"]),
                 _fmt(r["assignment_score"]), _fmt(r["final_marks"])] for _, r in history.head(40).iterrows()]
        story.append(_table(rows, ["Sem", "Subject", "Attendance", "Internal", "Assignments", "Final"],
                            wrap_cols=(1,)))
    return _build("Student Performance Report", f"{s.get('name')} ({s.get('student_code')})", story)


# ---------------- risk report ----------------
def risk_report_pdf(pred: pd.DataFrame, threshold: float, scope: str, max_rows: int = 200) -> bytes:
    story = []
    if pred.empty:
        story.append(_p("No students in scope.", BODY))
        return _build("Academic Risk Report", scope, story)
    counts = pred["risk_category"].value_counts().reindex(["Low", "Medium", "High"]).fillna(0).astype(int)
    flagged = pred[pred["p_high"] >= threshold].sort_values("p_high", ascending=False)
    story += [_p("Summary", H2),
              _table([[len(pred), counts["Low"], counts["Medium"], counts["High"], len(flagged)]],
                     ["Students", "Low risk", "Medium risk", "High risk", f"Flagged (P(High) >= {threshold:.2f})"]),
              Spacer(1, 6), _bar_chart(list(counts.index), list(counts.values), ymax=None),
              _p("Flagged students", H2)]
    if flagged.empty:
        story.append(_p("No students reach the flagging threshold.", BODY))
    else:
        rows = [[r["student_code"], r["name"], r["department"], int(r["semester"]), r["risk_category"],
                 _fmt(r["p_high"] * 100, "%", 0), r["risk_factors"]] for _, r in flagged.head(max_rows).iterrows()]
        story.append(_table(rows, ["ID", "Name", "Department", "Sem", "Risk", "P(High)", "Main indicators"],
                            widths=[20 * mm, 30 * mm, 30 * mm, 10 * mm, 16 * mm, 16 * mm, 58 * mm], wrap_cols=(1, 2, 6)))
        if len(flagged) > max_rows:
            story.append(_p(f"Showing the first {max_rows} of {len(flagged)} flagged students. Use the CSV export for all.", SMALL))
    return _build("Academic Risk Report", scope, story)


# ---------------- department / semester ----------------
def _group_report(title, scope, df, by, label):
    story = []
    if df.empty:
        story.append(_p("No data in scope.", BODY))
        return _build(title, scope, story)
    st = department_stats(df, by=by)
    rows = [[r[by], int(r["students"]), _fmt(r["avg_marks"]), _fmt(r["avg_attendance"], "%"),
             _fmt(r["pass_rate"], "%"), int(r["high_risk"])] for _, r in st.iterrows()]
    story += [_p(f"Performance by {label}", H2),
              _table(rows, [label.title(), "Students", "Avg marks", "Avg attendance", "Pass rate", "High risk"],
                     wrap_cols=(0,)),
              Spacer(1, 6), _bar_chart(list(st[by]), list(st["avg_marks"])),
              _p("Pass rate = share of students with final marks of 40 or more. High risk uses the "
                 "model's predicted category when available, otherwise the marks-based label.", SMALL)]
    return _build(title, scope, story)


def department_report_pdf(df: pd.DataFrame, scope: str = "All departments") -> bytes:
    return _group_report("Department Performance Report", scope, df, "department", "department")


def semester_report_pdf(df: pd.DataFrame, semester=None, scope: str = "All departments") -> bytes:
    if semester is None:
        return _group_report("Semester Performance Report", scope, df, "semester", "semester")
    sub = df[df["semester"] == semester]
    return _group_report(f"Semester {semester} Performance Report", scope, sub, "department", "department")
