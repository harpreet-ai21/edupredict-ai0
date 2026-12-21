"""Write models/MODEL_CARD.md from models/metrics.json (numbers are never typed by hand)."""
import json
from pathlib import Path

import pandas as pd

MODELS = Path(__file__).resolve().parent.parent / "models"


def build(models_dir=MODELS):
    m = json.loads((Path(models_dir) / "metrics.json").read_text())
    d, reg, cls = m["dataset"], m["regression"], m["classification"]
    cal = cls["calibration"]
    md = f"""# EduPredict AI model card ({m['version']})

Trained: {m['trained_at']}  |  Data: `{d['source']}` ({d['train_rows']} train / {d['test_rows']} test rows)

## Prediction timing
Models use information available **before** the final exam (attendance, internal marks, assignments,
previous semester marks, study hours, participation, semester, department). `final_marks` is only a target.
The risk label is derived from final marks: High < 40, Medium < 60, otherwise Low.

## Validation
80/20 stratified split, {d['cv_folds']}-fold cross-validation on the training set for model selection,
test set used only for final reporting. Train and test students are disjoint: {d['test_student_codes_disjoint_from_train']}.

## Regression (predicted marks)
{pd.DataFrame(reg['comparison']).to_markdown(index=False)}

Deployed: **{reg['selected']}** (best CV-RMSE among Random Forest, Decision Tree, Gradient Boosting).

## Risk classification
{pd.DataFrame(cls['comparison']).to_markdown(index=False)}

Deployed: **{cls['selected']}**. Confusion matrix (rows = actual Low/Medium/High):
`{cls['test']['confusion_matrix']}`. High-risk recall: {cls['test']['per_class']['High']['recall']:.2f}.

Calibration: multiclass Brier score {cal['brier_multiclass_uncalibrated']} (uncalibrated) vs
{cal['brier_multiclass_calibrated']} (calibrated).

## Limitations
""" + "\n".join(f"- {x}" for x in m["limitations"]) + "\n"
    (Path(models_dir) / "MODEL_CARD.md").write_text(md, encoding="utf-8")
    return md


if __name__ == "__main__":
    build()
