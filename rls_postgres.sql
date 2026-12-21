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
