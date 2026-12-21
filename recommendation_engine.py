"""Rule-based academic recommendation engine.

These are RULES applied to a student's recorded data. They are NOT machine-learning
output, and the UI labels them "Rule-based". The only ML input is the optional
risk category, used to add a risk-level intervention.

Priority: 1 = urgent, 2 = important, 3 = suggested.
"""
import math

import pandas as pd

T = {"attendance": 75, "attendance_critical": 60, "assignments_done": 7, "internal": 50,
     "prev": 50, "study_hours": 2.0, "participation": 4.0, "decline": 10,
     "strong_internal": 75, "strong_attendance": 85, "strong_assignments": 8, "weak_subject": 50}

INTERVENTION_BY_RISK = {
    "High": "Arrange a mentor meeting this week, agree a recovery plan, and review attendance and assignments weekly.",
    "Medium": "Check in within two weeks and point the student to targeted revision support.",
    "Low": "No intervention needed. Keep monitoring at the regular review points.",
}


def intervention_for_risk(category: str) -> str:
    return INTERVENTION_BY_RISK.get(category, "No recommendation available.")


def _num(v):
    try:
        v = float(v)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _rec(rule_id, priority, title, text, evidence):
    return {"rule_id": rule_id, "priority": priority, "title": title, "text": text,
            "evidence": evidence, "source": "rule_based"}


def generate_recommendations(student, risk_category=None, subject_marks: pd.DataFrame = None) -> list:
    """student: dict or Series with attendance_pct, internal_marks, assignment_score,
    assignments_completed, prev_sem_marks, study_hours, participation_score.
    subject_marks: optional DataFrame with columns subject, internal_marks (one row per subject)."""
    g = lambda k: _num(student.get(k) if hasattr(student, "get") else None)
    att, internal, done = g("attendance_pct"), g("internal_marks"), g("assignments_completed")
    prev, hours, part = g("prev_sem_marks"), g("study_hours"), g("participation_score")
    recs = []

    if att is not None and att < T["attendance"]:
        recs.append(_rec("ATT_LOW", 1 if att < T["attendance_critical"] else 2, "Improve attendance",
                         "Aim to attend every class over the next four weeks and talk to a teacher about anything "
                         "that is making attendance difficult.",
                         f"Attendance is {att:.0f}% (target {T['attendance']}%)."))
    if done is not None and done < T["assignments_done"]:
        recs.append(_rec("ASSIGN_LOW", 2, "Set a weekly assignment schedule",
                         "Block fixed weekly slots for assignments, start each one when it is set, and tick "
                         "them off with a teacher or study partner.",
                         f"{done:.0f} of 10 assignments completed (target {T['assignments_done']}+)."))
    if internal is not None and internal < T["internal"]:
        recs.append(_rec("INTERNAL_LOW", 1 if internal < 40 else 2, "Targeted subject revision",
                         "Review the topics lost marks in the internal exams, then practise past questions on "
                         "those topics each week.",
                         f"Internal marks are {internal:.0f} (pass-level target {T['internal']}+)."))
    if prev is not None and prev < T["prev"]:
        recs.append(_rec("PREV_LOW", 2, "Rebuild foundations",
                         "Revisit core topics from the previous semester that later subjects depend on, "
                         "using bridge material or peer tutoring.",
                         f"Previous semester marks were {prev:.0f}."))
    if hours is not None and hours < T["study_hours"]:
        recs.append(_rec("STUDY_LOW", 3, "Build a daily study routine",
                         "Start with a realistic daily block, increasing gradually towards two hours or more.",
                         f"Self-reported study time is {hours:.1f} hours per day."))
    if part is not None and part < T["participation"]:
        recs.append(_rec("PART_LOW", 3, "Take part more in class",
                         "Set a goal of asking or answering one question per class and join a study group.",
                         f"Participation score is {part:.1f} out of 10."))
    if internal is not None and prev is not None and internal - prev <= -T["decline"]:
        recs.append(_rec("DECLINE", 2, "Investigate the drop in performance",
                         "Have a short conversation to find out what changed and adjust the study plan early.",
                         f"Internal marks ({internal:.0f}) are {prev - internal:.0f} points below last semester ({prev:.0f})."))

    if subject_marks is not None and len(subject_marks):
        weak = (subject_marks.dropna(subset=["internal_marks"])
                .query("internal_marks < @T['weak_subject']").sort_values("internal_marks").head(3))
        for _, row in weak.iterrows():
            recs.append(_rec(f"SUBJECT_WEAK:{row['subject']}", 2, f"Extra practice: {row['subject']}",
                             f"Schedule additional practice sessions and worked examples for {row['subject']}, "
                             "and ask the subject teacher for extra support.",
                             f"Internal marks in {row['subject']} are {row['internal_marks']:.0f}."))

    if risk_category in ("High", "Medium"):
        recs.append(_rec(f"RISK_{risk_category.upper()}", 1 if risk_category == "High" else 2,
                         f"{risk_category}-risk follow-up", INTERVENTION_BY_RISK[risk_category],
                         f"The trained model places this student in the {risk_category} risk group "
                         "(an estimate, not a certainty)."))

    if (internal is not None and att is not None and done is not None and not recs
            and internal >= T["strong_internal"] and att >= T["strong_attendance"]
            and done >= T["strong_assignments"]):
        recs.append(_rec("STRONG", 3, "Stretch with advanced learning",
                         "Consider advanced electives, a mini-project, a competition, or mentoring a peer.",
                         f"Internal {internal:.0f}, attendance {att:.0f}%, {done:.0f} of 10 assignments done."))
    if not recs:
        recs.append(_rec("ON_TRACK", 3, "Keep up the current routine",
                         "No weak areas were found in the recorded data. Keep the current routine and review progress next term.",
                         "All checked indicators are at or above target."))
    return sorted(recs, key=lambda r: (r["priority"], r["rule_id"]))
