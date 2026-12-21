# Dataset documentation

**`sample_students.csv`** is a synthetic dataset of 3,000 fictional students, produced by
`data/generate_dataset.py` (seed 42). No real student data is used.

| Column | Meaning | Range |
|---|---|---|
| student_code | Unique ID | STU00001.. |
| name, department, semester | Identity fields | semester 1-8 |
| attendance_pct | Attendance % | 35-100 |
| prev_sem_marks | Previous semester marks | 0-100 |
| internal_marks | Internal exam marks | 0-100 |
| assignment_score / assignments_completed | Assignment results | 0-100 / 0-10 |
| study_hours / participation_score | Self-reported study hours per day, participation | 0-24 / 0-10 |
| final_marks | End-semester marks (TARGET only) | 0-100 |
| risk_label | High < 40, Medium < 60, else Low (derived from final_marks) | - |

**How it is generated.** A hidden "ability" variable drives attendance, study hours, participation and
previous marks. Internal marks, assignments and final marks are weighted combinations of those with
Gaussian noise. Department and semester are random and carry no signal.

**What this means for results.** Models trained on it learn the generator's assumptions, so scores show
that the pipeline works, not how accurate it would be on a real campus. Use `ml/benchmark_uci.py` with the
public UCI Student Performance dataset for a real-data check.
