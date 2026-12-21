"""Benchmark the pipeline on the real UCI Student Performance dataset.

1. Download student-mat.zip from https://archive.ics.uci.edu/dataset/320/student+performance
2. Put student-mat.csv in data/uci/
3. python -m ml.benchmark_uci

Prediction timing: G1 and G2 are period grades that exist BEFORE the final grade G3,
so they play the role of internal marks. Run A uses G1+G2, run B uses G1 only (harder).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.tree import DecisionTreeRegressor

PATH = Path(__file__).resolve().parent.parent / "data" / "uci" / "student-mat.csv"
BASE = ["absences", "studytime", "failures", "Medu", "Fedu", "health", "freetime", "goout", "famrel", "age"]


def run(path=PATH, seed=42):
    df = pd.read_csv(path, sep=";")
    rows = []
    for label, extra in (("G1+G2", ["G1", "G2"]), ("G1 only", ["G1"])):
        X, y = df[BASE + extra], df["G3"]
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=seed)
        models = {"Linear Regression": LinearRegression(),
                  "Decision Tree": DecisionTreeRegressor(max_depth=5, min_samples_leaf=8, random_state=seed),
                  "Random Forest": RandomForestRegressor(200, min_samples_leaf=3, random_state=seed),
                  "Gradient Boosting": GradientBoostingRegressor(random_state=seed)}
        for name, m in models.items():
            cv_r2 = cross_val_score(m, Xtr, ytr, cv=KFold(5, shuffle=True, random_state=seed), scoring="r2").mean()
            p = m.fit(Xtr, ytr).predict(Xte)
            rows.append({"features": label, "model": name, "cv_r2": round(cv_r2, 3),
                         "test_mae": round(mean_absolute_error(yte, p), 3),
                         "test_rmse": round(float(np.sqrt(mean_squared_error(yte, p))), 3),
                         "test_r2": round(r2_score(yte, p), 3)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    if not PATH.exists():
        sys.exit(f"Dataset not found at {PATH}. See the instructions at the top of this file.")
    print(run().to_string(index=False))
