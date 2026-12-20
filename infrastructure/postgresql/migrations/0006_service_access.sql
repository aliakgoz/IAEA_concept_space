BEGIN;

-- Logins are provisioned separately. No service has access to this mapping.
CREATE TABLE esku.service_identity (
    login_name name PRIMARY KEY,
    principal_id uuid NOT NULL UNIQUE,
    service text NOT NULL CHECK (service IN (
        'source', 'knowledge', 'reader', 'worker', 'budget_admin', 'indexer'
    ))
);

CREATE FUNCTION esku.current_service()
RETURNS TABLE (principal_id uuid, service text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT s.principal_id, s.service FROM esku.service_identity s
    WHERE s.login_name = SESSION_USER;
$$;

CREATE FUNCTION esku.reader_original(target_revision uuid)
RETURNS jsonb LANGUAGE sql STABLE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT esku.authorized_original(target_revision, s.principal_id)
    FROM esku.current_service() s WHERE s.service = 'reader';
$$;

CREATE FUNCTION esku.job_original(target_job uuid)
RETURNS jsonb LANGUAGE sql STABLE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT esku.authorized_original(j.revision_id, (j.record ->> 'principal_id')::uuid)
    FROM esku.verification_job j JOIN esku.current_service() s ON s.service = 'worker'
    WHERE j.id = target_job AND j.status = 'running';
$$;

REVOKE ALL ON FUNCTION esku.current_service(), esku.reader_original(uuid),
    esku.job_original(uuid) FROM PUBLIC;

ALTER TABLE esku.verification_job ENABLE ROW LEVEL SECURITY;
CREATE POLICY job_access ON esku.verification_job USING (
    EXISTS (SELECT 1 FROM esku.current_service() s WHERE s.service = 'worker'
        OR (s.service = 'reader' AND s.principal_id = (record ->> 'principal_id')::uuid))
);

-- Protected columns and row policy keep the request and completion roles separate.
CREATE FUNCTION esku.check_job_transition() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF OLD.temporal_run_id IS NOT NULL AND NEW.temporal_run_id IS DISTINCT FROM OLD.temporal_run_id
        OR OLD.status IN ('succeeded', 'failed') AND
            (NEW.status, NEW.result, NEW.failure_code, NEW.finished_at) IS DISTINCT FROM
            (OLD.status, OLD.result, OLD.failure_code, OLD.finished_at)
        OR OLD.status = 'running' AND NEW.status = 'pending'
        OR OLD.status = 'pending' AND NEW.status = 'succeeded'
    THEN
        RAISE EXCEPTION 'Invalid verification transition' USING ERRCODE = '23514';
    END IF;
    IF NEW.status = 'succeeded' AND OLD.status = 'running'
        AND EXISTS (SELECT 1 FROM esku.current_service() WHERE service = 'worker')
    THEN
        IF NEW.result IS DISTINCT FROM esku.job_original(OLD.id) THEN
            RAISE EXCEPTION 'Invalid verification receipt' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION esku.check_job_transition() FROM PUBLIC;
CREATE TRIGGER verification_job_transition BEFORE UPDATE ON esku.verification_job
    FOR EACH ROW EXECUTE FUNCTION esku.check_job_transition();

ALTER TABLE esku.external_budget ENABLE ROW LEVEL SECURITY;
CREATE POLICY budget_view ON esku.external_budget FOR SELECT
    USING (EXISTS (SELECT 1 FROM esku.current_service() WHERE service = 'budget_admin'));
CREATE POLICY budget_authorization ON esku.external_budget FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM esku.current_service() s WHERE s.service = 'budget_admin'
        AND s.principal_id = (record ->> 'authorized_by')::uuid)
);

ALTER TABLE esku.atom_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY atom_history ON esku.atom_event FOR SELECT
    USING (EXISTS (SELECT 1 FROM esku.current_service() WHERE service = 'knowledge'));
CREATE POLICY atom_actor ON esku.atom_event FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM esku.current_service() s WHERE s.service = 'knowledge'
        AND s.principal_id = actor_id)
);

COMMIT;
