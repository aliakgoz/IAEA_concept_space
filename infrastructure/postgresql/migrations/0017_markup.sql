BEGIN;

-- Bind the approved bytes to one importer. A separate grant is necessary for each reader.
CREATE TABLE esku.markup_permit (
    revision_id uuid PRIMARY KEY,
    principal_id uuid NOT NULL REFERENCES esku.service_identity (principal_id),
    document jsonb NOT NULL,
    revision jsonb NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_at timestamptz,
    CHECK (revision ->> 'media_type' IN ('text/html', 'application/xml',
           'application/vnd.openxmlformats-officedocument.wordprocessingml.document') IS TRUE),
    CHECK ((revision #>> '{rights,collection}') IS NOT DISTINCT FROM 'allowed'),
    CHECK (length(trim(revision #>> '{rights,basis}')) > 0 IS TRUE),
    CHECK ((revision #>> '{original,sha256}') ~ '^[a-f0-9]{64}$' IS TRUE)
);

CREATE TABLE esku.markup_layout (
    revision_id uuid PRIMARY KEY REFERENCES esku.source_revision (id)
        REFERENCES esku.markup_permit (revision_id),
    record jsonb NOT NULL,
    CHECK (revision_id IS NOT DISTINCT FROM (record ->> 'revision_id')::uuid),
    CHECK (record ->> 'profile' IS NOT DISTINCT FROM 'element-text/1'),
    CHECK (jsonb_typeof(record -> 'blocks') IS NOT DISTINCT FROM 'array')
);

CREATE FUNCTION esku.source_markup(target uuid)
RETURNS TABLE (document jsonb, revision jsonb, layout jsonb)
LANGUAGE plpgsql VOLATILE STRICT SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM esku.markup_permit p JOIN esku.current_service() s
        ON s.service = 'source' AND s.principal_id = p.principal_id
        WHERE p.revision_id = target AND p.revoked_at IS NULL FOR UPDATE OF p;
    IF NOT FOUND THEN RETURN; END IF;
    RETURN QUERY SELECT p.document, p.revision, l.record
        FROM esku.markup_permit p JOIN esku.current_service() s
        ON s.service = 'source' AND s.principal_id = p.principal_id
        LEFT JOIN esku.markup_layout l USING (revision_id)
        WHERE p.revision_id = target AND p.revoked_at IS NULL;
END;
$$;

CREATE FUNCTION esku.check_markup() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE target uuid;
BEGIN
    IF TG_TABLE_NAME = 'source_revision' THEN target := NEW.id;
    ELSE target := NEW.revision_id; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM esku.markup_permit p JOIN esku.current_service() s
            ON s.service = 'source' AND s.principal_id = p.principal_id
        JOIN esku.source_revision r ON r.id = p.revision_id AND r.record = p.revision
        JOIN esku.source_document d ON d.id = r.document_id AND d.record = p.document
        JOIN esku.markup_layout l ON l.revision_id = r.id
        WHERE r.id = target AND p.revoked_at IS NULL FOR SHARE OF p
    ) THEN
        RAISE EXCEPTION 'Missing element layout or permission' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER require_markup AFTER INSERT ON esku.source_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.record ->> 'media_type' IN ('text/html', 'application/xml',
          'application/vnd.openxmlformats-officedocument.wordprocessingml.document'))
    EXECUTE FUNCTION esku.check_markup();
CREATE TRIGGER validate_markup AFTER INSERT ON esku.markup_layout
    FOR EACH ROW EXECUTE FUNCTION esku.check_markup();

CREATE OR REPLACE FUNCTION esku.authorized_original(target_revision uuid, reader_principal uuid)
RETURNS jsonb LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT r.record -> 'original'
    FROM esku.source_revision r JOIN esku.original_read_grant g ON g.revision_id = r.id
    WHERE r.id = target_revision AND g.principal_id = reader_principal
      AND r.record #>> '{rights,collection}' = 'allowed'
      AND (r.record ->> 'media_type' <> 'application/pdf' OR EXISTS (
        SELECT 1 FROM esku.pdf_permit p JOIN esku.pdf_layout l USING (revision_id)
        WHERE p.revision_id = r.id AND p.revision = r.record AND p.revoked_at IS NULL
      ))
      AND (r.record ->> 'media_type' NOT IN ('text/html', 'application/xml',
           'application/vnd.openxmlformats-officedocument.wordprocessingml.document') OR EXISTS (
        SELECT 1 FROM esku.markup_permit p JOIN esku.markup_layout l USING (revision_id)
        WHERE p.revision_id = r.id AND p.revision = r.record AND p.revoked_at IS NULL
      ));
$$;

CREATE FUNCTION esku.reader_markup(target uuid)
RETURNS TABLE (revision jsonb, layout jsonb)
LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT r.record, l.record FROM esku.markup_layout l
    JOIN esku.source_revision r ON r.id = l.revision_id
    WHERE r.id = target AND esku.reader_original(target) IS NOT NULL;
$$;

REVOKE ALL ON FUNCTION esku.source_markup(uuid), esku.reader_markup(uuid),
    esku.check_markup() FROM PUBLIC;

DO $$
DECLARE account record;
BEGIN
    FOR account IN SELECT s.login_name, s.service FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name
        WHERE s.service IN ('source', 'reader') LOOP
        IF account.service = 'source' THEN
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.source_markup(uuid) TO %I', account.login_name);
            EXECUTE format('GRANT INSERT ON esku.markup_layout TO %I', account.login_name);
        ELSE
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.reader_markup(uuid) TO %I', account.login_name);
        END IF;
    END LOOP;
END;
$$;

COMMIT;
