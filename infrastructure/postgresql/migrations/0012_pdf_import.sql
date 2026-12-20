BEGIN;

-- Only the operator can authorize a specific file and importer, or withdraw that decision.
CREATE TABLE esku.pdf_permit (
    revision_id uuid PRIMARY KEY,
    citation_id uuid NOT NULL REFERENCES esku.public_citation (id),
    principal_id uuid NOT NULL REFERENCES esku.service_identity (principal_id),
    document jsonb NOT NULL,
    revision jsonb NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_at timestamptz,
    CHECK ((revision ->> 'media_type') IS NOT DISTINCT FROM 'application/pdf'),
    CHECK ((revision #>> '{rights,collection}') IS NOT DISTINCT FROM 'allowed'),
    CHECK (length(trim(revision #>> '{rights,basis}')) > 0 IS TRUE),
    CHECK ((revision #>> '{original,sha256}') ~ '^[a-f0-9]{64}$' IS TRUE),
    UNIQUE (revision_id, citation_id)
);

CREATE TABLE esku.pdf_layout (
    revision_id uuid PRIMARY KEY REFERENCES esku.source_revision (id),
    record jsonb NOT NULL,
    citation_id uuid GENERATED ALWAYS AS ((record ->> 'citation_id')::uuid) STORED NOT NULL,
    FOREIGN KEY (revision_id, citation_id) REFERENCES esku.pdf_permit (revision_id, citation_id),
    CHECK (revision_id IS NOT DISTINCT FROM (record ->> 'revision_id')::uuid),
    CHECK (record ?& ARRAY['text','profile','quality'])
);

-- Serialize imports for one file. A concurrent withdrawal waits for this transaction.
CREATE FUNCTION esku.source_pdf(target uuid)
RETURNS TABLE (document jsonb, revision jsonb, citation_id uuid, layout jsonb)
LANGUAGE plpgsql VOLATILE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM esku.pdf_permit p JOIN esku.current_service() s
        ON s.service = 'source' AND s.principal_id = p.principal_id
    WHERE p.revision_id = target AND p.revoked_at IS NULL FOR UPDATE OF p;
    IF NOT FOUND THEN RETURN; END IF;
    -- Refresh the statement snapshot after waiting on a concurrent import.
    RETURN QUERY SELECT p.document, p.revision, p.citation_id, l.record
    FROM esku.pdf_permit p JOIN esku.current_service() s
        ON s.service = 'source' AND s.principal_id = p.principal_id
    LEFT JOIN esku.pdf_layout l ON l.revision_id = p.revision_id
    WHERE p.revision_id = target AND p.revoked_at IS NULL;
END;
$$;

-- Protect both new revisions and layout writes even if a caller bypasses the adapter.
CREATE FUNCTION esku.check_pdf() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE target uuid;
BEGIN
    IF TG_TABLE_NAME = 'source_revision' THEN
        target := NEW.id;
    ELSE
        target := NEW.revision_id;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM esku.pdf_permit p JOIN esku.current_service() s
            ON s.service = 'source' AND s.principal_id = p.principal_id
        JOIN esku.source_revision r ON r.id = p.revision_id AND r.record = p.revision
        JOIN esku.source_document d ON d.id = r.document_id AND d.record = p.document
        JOIN esku.pdf_layout l ON l.revision_id = r.id
        WHERE r.id = target
          AND p.revoked_at IS NULL FOR SHARE OF p
    ) THEN
        RAISE EXCEPTION 'Missing PDF authorization or layout' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER require_pdf_layout AFTER INSERT ON esku.source_revision
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.record ->> 'media_type' = 'application/pdf')
    EXECUTE FUNCTION esku.check_pdf();
CREATE TRIGGER validate_pdf_layout AFTER INSERT ON esku.pdf_layout
    FOR EACH ROW EXECUTE FUNCTION esku.check_pdf();

CREATE OR REPLACE FUNCTION esku.authorized_original(target_revision uuid, reader_principal uuid)
RETURNS jsonb LANGUAGE sql STABLE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT r.record -> 'original'
    FROM esku.source_revision r JOIN esku.original_read_grant g ON g.revision_id = r.id
    WHERE r.id = target_revision AND g.principal_id = reader_principal
      AND r.record #>> '{rights,collection}' = 'allowed'
      AND (r.record ->> 'media_type' <> 'application/pdf' OR EXISTS (
        SELECT 1 FROM esku.pdf_permit p JOIN esku.pdf_layout l USING (revision_id)
        WHERE p.revision_id = r.id AND p.revision = r.record AND p.revoked_at IS NULL
      ));
$$;

CREATE FUNCTION esku.reader_pdf(target uuid)
RETURNS TABLE (revision jsonb, layout jsonb)
LANGUAGE sql STABLE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT r.record, l.record FROM esku.pdf_layout l
    JOIN esku.source_revision r ON r.id = l.revision_id
    WHERE r.id = target AND esku.reader_original(target) IS NOT NULL;
$$;

REVOKE ALL ON FUNCTION esku.source_pdf(uuid), esku.check_pdf(),
    esku.reader_pdf(uuid) FROM PUBLIC;

-- Grant the same access to pre-existing service logins as to newly provisioned ones.
DO $$
DECLARE identity_row record;
BEGIN
    FOR identity_row IN SELECT s.login_name, s.service FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name
        WHERE s.service IN ('source', 'reader') LOOP
        IF identity_row.service = 'source' THEN
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.source_pdf(uuid) TO %I', identity_row.login_name);
            EXECUTE format('GRANT INSERT ON esku.pdf_layout TO %I', identity_row.login_name);
        ELSE
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.reader_pdf(uuid) TO %I', identity_row.login_name);
        END IF;
    END LOOP;
END;
$$;

COMMIT;
