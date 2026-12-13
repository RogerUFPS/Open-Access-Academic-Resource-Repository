\set ON_ERROR_STOP on
\getenv migrator_password MIGRATOR_PASSWORD
\getenv runtime_password RUNTIME_PASSWORD
\getenv audit_password AUDIT_PASSWORD

BEGIN;
SELECT pg_advisory_xact_lock(726213, 1);

-- Los nombres quedan reservados para una sola instalación por clúster.
DO $$
BEGIN
    IF EXISTS (
        SELECT FROM pg_roles
        WHERE rolname IN ('biblioteca_migrator', 'biblioteca_runtime', 'biblioteca_audit')
          AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
               OR EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid))
    ) THEN
        RAISE EXCEPTION 'Ya existe un rol reservado con privilegios incompatibles';
    END IF;
END $$;

SELECT format('CREATE ROLE %I', name)
FROM unnest(ARRAY['biblioteca_migrator', 'biblioteca_runtime', 'biblioteca_audit']) AS name
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name)
\gexec

ALTER ROLE biblioteca_migrator LOGIN PASSWORD :'migrator_password';
ALTER ROLE biblioteca_runtime LOGIN PASSWORD :'runtime_password';
ALTER ROLE biblioteca_audit LOGIN PASSWORD :'audit_password';

SET LOCAL search_path = public, pg_catalog;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO biblioteca_migrator;
GRANT USAGE ON SCHEMA public TO biblioteca_runtime, biblioteca_audit;
SELECT format('GRANT CONNECT ON DATABASE %I TO biblioteca_migrator, biblioteca_runtime, biblioteca_audit', current_database())
\gexec

-- Adopta las tablas de la instalación anterior que poseía POSTGRES_USER.
-- Las secuencias dependientes cambian de propietario junto con su tabla.
SELECT format('ALTER TABLE %I.%I OWNER TO biblioteca_migrator', schemaname, tablename)
FROM pg_tables
WHERE schemaname = 'public' AND tableowner = current_user
  AND tablename ~ '^(account|agent|auditlog|auth|catalog|django|harvesting|journal|platforms)_'
\gexec

SELECT format('ALTER FUNCTION %I.%I() OWNER TO biblioteca_migrator', n.nspname, p.proname)
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.proowner = current_user::regrole AND p.pronargs = 0
  AND p.proname IN (
      'account_reject_superadmin_audit_mutation',
      'agent_suspend_rag_dependencies',
      'harvestjournal_quantity_guard_fn'
  )
\gexec

COMMIT;
