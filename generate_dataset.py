"""Synthetic dataset generator for EduPredict AI.

Seeded and documented. Final marks are generated from a documented
formula plus noise; they are ONLY ever used as a target, never a feature.
Run:  python data/generate_dataset.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
DEPARTMENTS = ["Computer Applications", "Data Science", "Mathematics", "Statistics"]
FIRST = ["Aarav","Diya","Rohan","Meera","Kabir","Ananya","Ishaan","Saanvi","Vihaan","Tara",
         "Arjun","Kiara","Dev","Riya","Neil","Zoya","Aditya","Navya","Karan","Pooja"]
LAST = ["Sharma","Patel","Singh","Nair","Gupta","Iyer","Khan","Reddy","Das","Mehta"]


def generate(n: int = 3000, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    clip = lambda x, lo=0, hi=100: np.clip(x, lo, hi)

    ability = rng.normal(0, 1, n)                       # latent, unobserved
    attendance = clip(75 + 8 * ability + rng.normal(0, 8, n), 35, 100)
    study_hours = clip(3 + 0.8 * ability + rng.normal(0, 1.2, n), 0, 10)
    participation = clip(5 + 1.2 * ability + rng.normal(0, 1.5, n), 0, 10)
    prev_sem = clip(65 + 12 * ability + rng.normal(0, 6, n))
    internal = clip(0.6 * prev_sem + 0.15 * attendance + 2.0 * study_hours
                    + rng.normal(0, 6, n) + 5)
    total_assign = 10
    completed = np.clip(np.round(total_assign * (0.45 + 0.07 * ability
                        + 0.003 * (attendance - 75)) + rng.normal(0, 1, n)), 0, total_assign)
    assignment = clip(completed * 8 + rng.normal(0, 6, n) + 10)

    # Target: end-semester marks (NOT available at prediction time)
    final = clip(0.30 * internal + 0.25 * prev_sem + 0.15 * assignment
                 + 0.15 * attendance + 1.5 * study_hours + 0.5 * participation
                 + rng.normal(0, 4, n))

    risk = np.where(final < 40, "High", np.where(final < 60, "Medium", "Low"))
    names = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(n)]
    return pd.DataFrame({
        "student_code": [f"STU{i:05d}" for i in range(1, n + 1)],
        "name": names,
        "department": rng.choice(DEPARTMENTS, n),
        "semester": rng.integers(1, 9, n),
        "attendance_pct": attendance.round(1),
        "prev_sem_marks": prev_sem.round(1),
        "internal_marks": internal.round(1),
        "assignment_score": assignment.round(1),
        "assignments_completed": completed.astype(int),
        "study_hours": study_hours.round(1),
        "participation_score": participation.round(1),
        "final_marks": final.round(1),
        "risk_label": risk,
    })


if __name__ == "__main__":
    out = Path(__file__).parent / "sample_students.csv"
    df = generate()
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} rows to {out}")
    print(df["risk_label"].value_counts())
