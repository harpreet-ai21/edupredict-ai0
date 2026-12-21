# EduPredict AI model card (v1-20261220)

Trained: 2026-12-20T17:28:07+00:00  |  Data: `sample_students.csv` (2400 train / 600 test rows)

## Prediction timing
Models use information available **before** the final exam (attendance, internal marks, assignments,
previous semester marks, study hours, participation, semester, department). `final_marks` is only a target.
The risk label is derived from final marks: High < 40, Medium < 60, otherwise Low.

## Validation
80/20 stratified split, 5-fold cross-validation on the training set for model selection,
test set used only for final reporting. Train and test students are disjoint: True.

## Regression (predicted marks)
| model                        |   cv_rmse |   cv_rmse_std |   cv_r2 |   test_mae |   test_rmse |   test_r2 |
|:-----------------------------|----------:|--------------:|--------:|-----------:|------------:|----------:|
| Linear Regression (baseline) |     4.117 |         0.149 |  0.8812 |      3.132 |       3.922 |    0.8875 |
| Decision Tree                |     5.353 |         0.199 |  0.7989 |      4.105 |       5.143 |    0.8065 |
| Random Forest                |     4.443 |         0.131 |  0.8616 |      3.35  |       4.169 |    0.8728 |
| Gradient Boosting            |     4.361 |         0.157 |  0.8667 |      3.237 |       4.051 |    0.8799 |

Deployed: **Gradient Boosting** (best CV-RMSE among Random Forest, Decision Tree, Gradient Boosting).

## Risk classification
| model               |   cv_macro_f1 |   cv_accuracy |   test_macro_f1 |   test_accuracy |
|:--------------------|--------------:|--------------:|----------------:|----------------:|
| Logistic Regression |        0.7635 |        0.8308 |          0.7652 |          0.82   |
| Random Forest       |        0.7667 |        0.8358 |          0.7986 |          0.8417 |
| Gradient Boosting   |        0.7695 |        0.8458 |          0.8229 |          0.8467 |

Deployed: **Gradient Boosting (calibrated)**. Confusion matrix (rows = actual Low/Medium/High):
`[[251, 44, 0], [28, 243, 4], [0, 16, 14]]`. High-risk recall: 0.47.

Calibration: multiclass Brier score 0.2147 (uncalibrated) vs
0.211 (calibrated).

## Limitations
- Trained on a synthetic dataset: results reflect the generator's assumptions.
- Final models are fit on the training split only, the test split is kept for reporting.
- Predictions are estimates for decision support, not guaranteed outcomes.
