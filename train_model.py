"""Train, compare, evaluate and save the performance and risk models.

Usage:  python -m ml.train_model            (full run)
        python -m ml.train_model --quick    (smaller models, for tests)

Design rules
- Split once (80/20, stratified on risk). The test set is touched only for final reporting.
- Model SELECTION uses 5-fold cross-validation on the training set only.
- Final marks are targets only. The risk label is derived from them.
- Deployed regressor: best CV-RMSE among the three required families (RF, DT, GB).
  Linear Regression is reported as a baseline.
- Deployed classifier: best CV macro-F1, wrapped in sigmoid probability calibration.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path

import joblib
import sklearn
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.model_selection import StratifiedKFold, KFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeRegressor

from ml import evaluation as ev
from ml.preprocessing import (RAW_FEATURES, RANDOM_STATE, RISK_LABELS, TARGET_CLS, TARGET_REG,
                              assert_no_leakage, build_preprocessor, clean, load_dataset)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "sample_students.csv"
MODELS = ROOT / "models"
TEST_SIZE = 0.2
CV_FOLDS = 5
TREE_FAMILIES = ["Random Forest", "Decision Tree", "Gradient Boosting"]


def regressors(quick):
    n = 40 if quick else 200
    return {"Linear Regression (baseline)": LinearRegression(),
            "Decision Tree": DecisionTreeRegressor(max_depth=6, min_samples_leaf=10, random_state=RANDOM_STATE),
            "Random Forest": RandomForestRegressor(n_estimators=n, max_depth=14, min_samples_leaf=5,
                                                   n_jobs=-1, random_state=RANDOM_STATE),
            "Gradient Boosting": GradientBoostingRegressor(n_estimators=n + 60, learning_rate=0.05, max_depth=3,
                                                           subsample=0.8, random_state=RANDOM_STATE)}


def classifiers(quick):
    n = 40 if quick else 200
    return {"Logistic Regression": LogisticRegression(max_iter=2000, class_weight="balanced"),
            "Random Forest": RandomForestClassifier(n_estimators=n, max_depth=12, min_samples_leaf=5,
                                                    class_weight="balanced", n_jobs=-1, random_state=RANDOM_STATE),
            "Gradient Boosting": GradientBoostingClassifier(n_estimators=n, learning_rate=0.05, max_depth=3,
                                                            subsample=0.8, random_state=RANDOM_STATE)}


def _pipe(model):
    return Pipeline([("prep", build_preprocessor()), ("model", model)])


def _importance(pipe, X, y, scoring, top=8):
    r = permutation_importance(pipe, X, y, scoring=scoring, n_repeats=8, random_state=RANDOM_STATE, n_jobs=1)
    out = [{"feature": f, "importance": round(float(m), 4)} for f, m in zip(RAW_FEATURES, r.importances_mean)]
    return sorted(out, key=lambda d: d["importance"], reverse=True)[:top]


def run(data_path=DATA, out_dir=MODELS, quick=False, verbose=True):
    log = print if verbose else (lambda *a, **k: None)
    out_dir = Path(out_dir)
    assert_no_leakage(RAW_FEATURES)

    df, report = clean(load_dataset(data_path))
    log("Cleaning report:", report)
    eda = ev.eda_summary(df)
    ev.fig_correlation(df, out_dir / "figures" / "correlation.png")

    train, test = train_test_split(df, test_size=TEST_SIZE, stratify=df[TARGET_CLS], random_state=RANDOM_STATE)
    Xtr, Xte = train[RAW_FEATURES], test[RAW_FEATURES]
    folds = 3 if quick else CV_FOLDS

    # ---------------- regression ----------------
    reg_rows, reg_fitted = [], {}
    kf = KFold(folds, shuffle=True, random_state=RANDOM_STATE)
    for name, model in regressors(quick).items():
        pipe = _pipe(model)
        cv = cross_validate(pipe, Xtr, train[TARGET_REG], cv=kf,
                            scoring={"rmse": "neg_root_mean_squared_error", "r2": "r2"})
        pipe.fit(Xtr, train[TARGET_REG])
        m = ev.regression_metrics(test[TARGET_REG], pipe.predict(Xte))
        reg_rows.append({"model": name, "cv_rmse": round(float(-cv["test_rmse"].mean()), 3),
                         "cv_rmse_std": round(float(cv["test_rmse"].std()), 3),
                         "cv_r2": round(float(cv["test_r2"].mean()), 4),
                         "test_mae": round(m["mae"], 3), "test_rmse": round(m["rmse"], 3),
                         "test_r2": round(m["r2"], 4)})
        reg_fitted[name] = pipe
    best_reg = min((r for r in reg_rows if r["model"] in TREE_FAMILIES), key=lambda r: r["cv_rmse"])["model"]
    reg_pipe = reg_fitted[best_reg]
    reg_pred = reg_pipe.predict(Xte)
    ev.fig_actual_vs_predicted(test[TARGET_REG], reg_pred, out_dir / "figures" / "actual_vs_predicted.png",
                               f"{best_reg}: actual vs predicted")
    reg_imp = _importance(reg_pipe, Xte, test[TARGET_REG], "neg_root_mean_squared_error")
    ev.fig_importance(reg_imp, out_dir / "figures" / "importance_regression.png", "Drivers of predicted marks")

    # ---------------- classification ----------------
    cls_rows = []
    skf = StratifiedKFold(folds, shuffle=True, random_state=RANDOM_STATE)
    for name, model in classifiers(quick).items():
        pipe = _pipe(model)
        cv = cross_validate(pipe, Xtr, train[TARGET_CLS], cv=skf, scoring=["f1_macro", "accuracy"])
        pipe.fit(Xtr, train[TARGET_CLS])
        m = ev.classification_metrics(test[TARGET_CLS], pipe.predict(Xte))
        cls_rows.append({"model": name, "cv_macro_f1": round(float(cv["test_f1_macro"].mean()), 4),
                         "cv_accuracy": round(float(cv["test_accuracy"].mean()), 4),
                         "test_macro_f1": round(m["macro_f1"], 4), "test_accuracy": round(m["accuracy"], 4)})
    best_cls = max(cls_rows, key=lambda r: r["cv_macro_f1"])["model"]
    base_model = classifiers(quick)[best_cls]

    raw_pipe = _pipe(clone(base_model)).fit(Xtr, train[TARGET_CLS])
    cal_pipe = CalibratedClassifierCV(estimator=_pipe(clone(base_model)), method="sigmoid", cv=folds)
    cal_pipe.fit(Xtr, train[TARGET_CLS])

    classes = list(cal_pipe.classes_)
    p_raw, p_cal = raw_pipe.predict_proba(Xte), cal_pipe.predict_proba(Xte)
    y_cls = test[TARGET_CLS]
    cls_metrics = ev.classification_metrics(y_cls, cal_pipe.predict(Xte))
    hi = classes.index("High")
    calibration = {
        "method": "sigmoid (Platt) via CalibratedClassifierCV",
        "brier_multiclass_uncalibrated": round(ev.multiclass_brier(y_cls, p_raw, classes), 4),
        "brier_multiclass_calibrated": round(ev.multiclass_brier(y_cls, p_cal, classes), 4),
        "reliability_high_calibrated": ev.reliability_table((y_cls == "High").astype(int).values, p_cal[:, hi]),
        "reliability_high_uncalibrated": ev.reliability_table((y_cls == "High").astype(int).values, p_raw[:, hi])}
    ev.fig_confusion(cls_metrics["confusion_matrix"], RISK_LABELS,
                     out_dir / "figures" / "confusion_matrix.png", f"{best_cls} (calibrated)")
    cls_imp = _importance(cal_pipe, Xte, y_cls, "f1_macro")
    ev.fig_importance(cls_imp, out_dir / "figures" / "importance_risk.png", "Drivers of risk classification")

    # ---------------- persist ----------------
    version = "v1-" + datetime.now(timezone.utc).strftime("%Y%m%d")
    reference = {"median": Xtr[[c for c in RAW_FEATURES if c != "department"]].median().to_dict()}
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": reg_pipe, "version": version, "model_name": best_reg,
                 "features": RAW_FEATURES, "sklearn_version": sklearn.__version__},
                out_dir / "performance_model.joblib", compress=3)
    joblib.dump({"pipeline": cal_pipe, "version": version, "model_name": best_cls + " (calibrated)",
                 "features": RAW_FEATURES, "classes": classes, "reference": reference,
                 "sklearn_version": sklearn.__version__},
                out_dir / "risk_model.joblib", compress=3)

    pd.DataFrame({"student_code": test["student_code"].values, "department": test["department"].values,
                  "actual_marks": test[TARGET_REG].values, "predicted_marks": reg_pred.round(1),
                  "actual_risk": y_cls.values, "predicted_risk": cal_pipe.predict(Xte),
                  "p_high": p_cal[:, hi].round(4)}).to_csv(out_dir / "test_predictions.csv", index=False)

    metrics = {
        "version": version, "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {"source": str(Path(data_path).name), "cleaning": report, "train_rows": int(len(train)),
                    "test_rows": int(len(test)), "test_size": TEST_SIZE, "cv_folds": folds,
                    "random_state": RANDOM_STATE, "features": RAW_FEATURES, "sklearn_version": sklearn.__version__,
                    "test_student_codes_disjoint_from_train":
                        bool(set(train["student_code"]).isdisjoint(set(test["student_code"])))},
        "eda": eda,
        "regression": {"selected": best_reg, "comparison": reg_rows, "importance": reg_imp},
        "classification": {"selected": best_cls + " (calibrated)", "comparison": cls_rows,
                           "test": cls_metrics, "calibration": calibration, "importance": cls_imp},
        "limitations": ["Trained on a synthetic dataset: results reflect the generator's assumptions.",
                        "Final models are fit on the training split only, the test split is kept for reporting.",
                        "Predictions are estimates for decision support, not guaranteed outcomes."]}
    ev.save_json(metrics, out_dir / "metrics.json")
    from ml.model_card import build as build_model_card
    build_model_card(out_dir)
    if verbose:
        print("\nRegression comparison\n", pd.DataFrame(reg_rows).to_string(index=False))
        print("\nClassification comparison\n", pd.DataFrame(cls_rows).to_string(index=False))
        print(f"\nSelected: regressor={best_reg}, classifier={best_cls} (calibrated)")
        print("Confusion matrix (rows=actual", RISK_LABELS, "):", cls_metrics["confusion_matrix"])
        print("Brier uncalibrated vs calibrated:", calibration["brier_multiclass_uncalibrated"],
              calibration["brier_multiclass_calibrated"])
    return metrics


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--out", default=str(MODELS))
    a = ap.parse_args()
    run(a.data, a.out, a.quick)
