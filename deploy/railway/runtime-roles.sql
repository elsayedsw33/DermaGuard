-- Run as the setup identity after Alembic, on the dedicated demo database.
-- psql's colon-quote syntax escapes password values read from the environment.
\set ON_ERROR_STOP on
\getenv api_password DG_API_DB_PASSWORD
\getenv worker_password DG_WORKER_DB_PASSWORD

BEGIN;
SELECT 'CREATE ROLE dermaguard_api LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dermaguard_api')
\gexec
SELECT 'CREATE ROLE dermaguard_worker LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dermaguard_worker')
\gexec
ALTER ROLE dermaguard_api PASSWORD :'api_password';
ALTER ROLE dermaguard_worker PASSWORD :'worker_password';

GRANT USAGE ON SCHEMA public TO dermaguard_api, dermaguard_worker;
GRANT SELECT ON organizations, clinic_review_admins TO dermaguard_api;
GRANT SELECT, UPDATE ON users TO dermaguard_api;
GRANT SELECT, INSERT, UPDATE ON refresh_sessions TO dermaguard_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON auth_ip_limits TO dermaguard_api;
GRANT SELECT, INSERT ON patients, case_images, predictions, reviews,
    audit_events, clinic_visibility_changes TO dermaguard_api;
GRANT SELECT, INSERT, UPDATE ON cases, specialty_assignments,
    clinic_specialty_visibility TO dermaguard_api;

GRANT SELECT ON organizations, case_images TO dermaguard_worker;
GRANT SELECT, UPDATE ON cases, predictions TO dermaguard_worker;
COMMIT;
