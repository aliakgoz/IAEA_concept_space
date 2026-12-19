BEGIN;

-- The existing version UUID remains the target of evidence, inferences and the outbox.
ALTER TABLE esku.relationship
    ADD COLUMN change_id uuid UNIQUE,
    ADD COLUMN actor_id uuid,
    ADD COLUMN actor_login name,
    ADD COLUMN change_reason text,
    ADD COLUMN recorded_at timestamptz,
    ADD COLUMN before_version bigint,
    ADD COLUMN restored_from_version bigint;

-- Existing versions may have gaps. Preserve the actual preceding snapshot.
-- Actor, time, request and reason were not recorded before this migration.
WITH previous AS (
    SELECT id, lag(version) OVER (PARTITION BY relationship_key ORDER BY version) AS prior
    FROM esku.relationship
)
UPDATE esku.relationship AS r SET before_version = p.prior
FROM previous AS p WHERE r.id = p.id AND p.prior IS NOT NULL;

ALTER TABLE esku.relationship
    ADD FOREIGN KEY (relationship_key, before_version)
        REFERENCES esku.relationship (relationship_key, version),
    ADD FOREIGN KEY (relationship_key, restored_from_version)
        REFERENCES esku.relationship (relationship_key, version),
    ADD CHECK (before_version IS NULL OR before_version < version),
    ADD CHECK (restored_from_version IS NULL OR (
        before_version IS NOT NULL AND restored_from_version < before_version
    )),
    ADD CHECK (change_id IS NULL OR (
        recorded_at IS NOT NULL AND actor_login IS NOT NULL AND change_reason IS NOT NULL
        AND change_reason ~ '[^[:space:]]'
        AND before_version IS NOT DISTINCT FROM NULLIF(version - 1, 0)
    ));

CREATE FUNCTION esku.stamp_relationship() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    principal uuid;
    key_value text := NEW.record ->> 'key';
    next_version bigint := (NEW.record ->> 'version')::bigint;
BEGIN
    -- Stored generated columns are not available in a BEFORE trigger.
    SELECT s.principal_id INTO principal FROM esku.current_service() s WHERE s.service = 'knowledge';
    IF principal IS NOT NULL AND NEW.actor_id IS NOT NULL AND NEW.actor_id <> principal THEN
        RAISE EXCEPTION 'The actor must match the authenticated writer' USING ERRCODE = '42501';
    END IF;
    NEW.actor_id := COALESCE(principal, NEW.actor_id);
    NEW.actor_login := SESSION_USER;
    NEW.recorded_at := clock_timestamp();
    NEW.before_version := NULLIF(next_version - 1, 0);

    -- Keep the old registration API for initial versions, trusted imports and identical repeats.
    IF NEW.change_id IS NULL THEN
        IF NEW.restored_from_version IS NOT NULL OR (principal IS NOT NULL AND next_version > 1
            AND NOT EXISTS (SELECT 1 FROM esku.relationship WHERE id = NEW.id))
        THEN
            RAISE EXCEPTION 'Use an explicit change request for an edit' USING ERRCODE = '23514';
        END IF;
        NEW.change_id := gen_random_uuid();
        NEW.change_reason := 'Register relationship version';
    ELSIF NEW.actor_id IS NULL THEN
        RAISE EXCEPTION 'An edit requires an actor' USING ERRCODE = '23514';
    END IF;

    IF EXISTS (SELECT 1 FROM esku.relationship
               WHERE relationship_key = key_value AND version > next_version)
        AND NOT EXISTS (SELECT 1 FROM esku.relationship WHERE id = NEW.id)
    THEN
        RAISE EXCEPTION 'Cannot insert inside historical versions' USING ERRCODE = '23514';
    END IF;
    IF NEW.restored_from_version IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM esku.relationship
        WHERE relationship_key = key_value AND version = NEW.restored_from_version
          AND record - 'version' = NEW.record - 'version'
    ) THEN
        RAISE EXCEPTION 'Restoration must reproduce the selected snapshot' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION esku.stamp_relationship() FROM PUBLIC;
CREATE TRIGGER stamp_relationship BEFORE INSERT ON esku.relationship
    FOR EACH ROW EXECUTE FUNCTION esku.stamp_relationship();

-- A later insert cannot silently attach new evidence to an immutable version.
CREATE FUNCTION esku.check_relationship_evidence() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM esku.relationship r
        WHERE r.id = NEW.relationship_id AND r.record -> 'evidence' @>
            jsonb_build_array(jsonb_build_object('statement_id', NEW.statement_id, 'role', NEW.role))
    ) THEN
        RAISE EXCEPTION 'Evidence does not belong to the snapshot' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION esku.check_relationship_evidence() FROM PUBLIC;
CREATE TRIGGER check_relationship_evidence BEFORE INSERT ON esku.relationship_evidence
    FOR EACH ROW EXECUTE FUNCTION esku.check_relationship_evidence();

-- The snapshot and all of its normalized links must commit together.
CREATE FUNCTION esku.require_relationship_evidence() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF jsonb_typeof(NEW.record -> 'evidence') IS DISTINCT FROM 'array'
        OR jsonb_array_length(NEW.record -> 'evidence') = 0
        OR jsonb_array_length(NEW.record -> 'evidence') <> (
            SELECT count(*) FROM esku.relationship_evidence WHERE relationship_id = NEW.id
        )
    THEN
        RAISE EXCEPTION 'Incomplete relationship evidence' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION esku.require_relationship_evidence() FROM PUBLIC;
CREATE CONSTRAINT TRIGGER require_relationship_evidence AFTER INSERT ON esku.relationship
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION esku.require_relationship_evidence();

ALTER TABLE esku.relationship ENABLE ROW LEVEL SECURITY;
CREATE POLICY relationship_read ON esku.relationship FOR SELECT
    USING (EXISTS (SELECT 1 FROM esku.current_service() WHERE service = 'knowledge'));
CREATE POLICY relationship_write ON esku.relationship FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM esku.current_service() s
            WHERE s.service = 'knowledge' AND s.principal_id = actor_id)
);

COMMIT;
