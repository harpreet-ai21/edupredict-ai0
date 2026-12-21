-- EduPredict AI: complete Supabase setup. Paste into Supabase > SQL Editor and run once.
-- Generated from schema.sql + rls_postgres.sql by database/build_setup_sql.py. Do not edit by hand.

-- EduPredict AI schema. Runs on PostgreSQL (Supabase) and SQLite.
-- database/seed_data.py converts SERIAL for SQLite automatically.
-- Statements are separated by semicolons, so keep comments free of them.

CREATE TABLE IF NOT EXISTS departments (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    role VARCHAR(10) NOT NULL CHECK (role IN ('admin', 'teacher', 'student')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS teachers (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    department_id INTEGER NOT NULL REFERENCES departments(id)
);

CREATE TABLE IF NOT EXISTS students (
    id SERIAL PRIMARY KEY,
    student_code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
    study_hours NUMERIC(3,1) NOT NULL DEFAULT 0 CHECK (study_hours BETWEEN 0 AND 24),
    participation_score NUMERIC(3,1) NOT NULL DEFAULT 0 CHECK (participation_score BETWEEN 0 AND 10)
);

CREATE TABLE IF NOT EXISTS subjects (
    id SERIAL PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id)
);

CREATE TABLE IF NOT EXISTS attendance (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
    classes_held INTEGER NOT NULL CHECK (classes_held >= 0),
    classes_attended INTEGER NOT NULL CHECK (classes_attended >= 0),
    CHECK (classes_attended <= classes_held),
    UNIQUE (student_id, subject_id, semester)
);

CREATE TABLE IF NOT EXISTS academic_records (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
    assignment_score NUMERIC(5,1) NOT NULL CHECK (assignment_score BETWEEN 0 AND 100),
    assignments_completed INTEGER NOT NULL CHECK (assignments_completed BETWEEN 0 AND 10),
    internal_marks NUMERIC(5,1) NOT NULL CHECK (internal_marks BETWEEN 0 AND 100),
    prev_sem_marks NUMERIC(5,1) NOT NULL CHECK (prev_sem_marks BETWEEN 0 AND 100),
    final_marks NUMERIC(5,1) CHECK (final_marks BETWEEN 0 AND 100),
    UNIQUE (student_id, subject_id, semester)
);

CREATE TABLE IF NOT EXISTS predictions (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    predicted_marks NUMERIC(5,1) NOT NULL,
    risk_category VARCHAR(10) NOT NULL CHECK (risk_category IN ('Low', 'Medium', 'High')),
    risk_probability NUMERIC(4,3) NOT NULL CHECK (risk_probability BETWEEN 0 AND 1),
    model_version VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recommendations (
    id SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    rule_id VARCHAR(40) NOT NULL,
    text TEXT NOT NULL,
    source VARCHAR(20) NOT NULL DEFAULT 'rule_based' CHECK (source = 'rule_based'),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_students_dept ON students(department_id);
CREATE INDEX IF NOT EXISTS idx_teachers_dept ON teachers(department_id);
CREATE INDEX IF NOT EXISTS idx_subjects_dept ON subjects(department_id);
CREATE INDEX IF NOT EXISTS idx_att_student_sem ON attendance(student_id, semester);
CREATE INDEX IF NOT EXISTS idx_rec_student_sem ON academic_records(student_id, semester);
CREATE INDEX IF NOT EXISTS idx_pred_student ON predictions(student_id);
CREATE INDEX IF NOT EXISTS idx_reco_student ON recommendations(student_id);

DROP VIEW IF EXISTS student_overview;

CREATE VIEW student_overview AS
SELECT t.*,
       CASE WHEN t.final_marks IS NULL THEN NULL
            WHEN t.final_marks < 40 THEN 'High'
            WHEN t.final_marks < 60 THEN 'Medium'
            ELSE 'Low' END AS risk_label
FROM (
    SELECT s.student_code, s.name, d.name AS department, s.semester,
           ROUND(100.0 * SUM(a.classes_attended) / NULLIF(SUM(a.classes_held), 0), 1) AS attendance_pct,
           ROUND(AVG(r.prev_sem_marks), 1) AS prev_sem_marks,
           ROUND(AVG(r.internal_marks), 1) AS internal_marks,
           ROUND(AVG(r.assignment_score), 1) AS assignment_score,
           ROUND(AVG(r.assignments_completed), 0) AS assignments_completed,
           s.study_hours, s.participation_score,
           ROUND(AVG(r.final_marks), 1) AS final_marks
    FROM students s
    JOIN departments d ON d.id = s.department_id
    LEFT JOIN academic_records r ON r.student_id = s.id AND r.semester = s.semester
    LEFT JOIN attendance a ON a.student_id = s.id AND a.semester = s.semester
                          AND a.subject_id = r.subject_id
    GROUP BY s.id, s.student_code, s.name, d.name, s.semester, s.study_hours, s.participation_score
) t;

-- PostgreSQL / Supabase only. Run once after schema.sql (seed_data.init_schema does this automatically).
--
-- Why: Supabase publishes every table in the public schema through its REST API.
-- Without row-level security, anyone holding the project's public (anon) key could read
-- the tables, including password hashes. With RLS enabled and NO policies, the REST API
-- returns nothing. EduPredict connects with the database connection string (the owner role,
-- which is not restricted by RLS), so the app itself keeps working.

ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE teachers ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE attendance ENABLE ROW LEVEL SECURITY;
ALTER TABLE academic_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE predictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE recommendations ENABLE ROW LEVEL SECURITY;

-- Views run with their owner's rights by default, which would bypass RLS. Make this one
-- respect the caller's rights instead (PostgreSQL 15 or newer, which Supabase uses).
ALTER VIEW student_overview SET (security_invoker = on);
