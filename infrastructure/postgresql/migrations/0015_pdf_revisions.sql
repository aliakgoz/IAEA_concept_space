BEGIN;

ALTER TABLE esku.source_revision ADD UNIQUE (document_id, id);

-- Only the trusted operator records a reviewed replacement. No service can read the report.
CREATE TABLE esku.pdf_revision_event (
    request_id uuid PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES esku.source_document (id),
    previous_id uuid NOT NULL UNIQUE REFERENCES esku.pdf_layout (revision_id),
    replacement_id uuid NOT NULL UNIQUE REFERENCES esku.pdf_layout (revision_id),
    sequence_number bigint NOT NULL CHECK (sequence_number > 0),
    reviewer_id uuid NOT NULL,
    operator_login name NOT NULL DEFAULT SESSION_USER,
    reason text NOT NULL CHECK (reason ~ '[^[:space:]]' AND length(reason) <= 1024),
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    report jsonb NOT NULL,
    UNIQUE (document_id, sequence_number),
    FOREIGN KEY (document_id, previous_id) REFERENCES esku.source_revision (document_id, id),
    FOREIGN KEY (document_id, replacement_id) REFERENCES esku.source_revision (document_id, id),
    CHECK (previous_id <> replacement_id),
    CHECK ((report #>> '{delta,previous}')::uuid IS NOT DISTINCT FROM previous_id),
    CHECK ((report #>> '{delta,replacement}')::uuid IS NOT DISTINCT FROM replacement_id),
    CHECK (jsonb_typeof(report #> '{delta,changes}') IS NOT DISTINCT FROM 'array'),
    CHECK (jsonb_typeof(report -> 'impact') IS NOT DISTINCT FROM 'object')
);

-- Find exact incoming dependencies without scanning unrelated versions.
CREATE INDEX revision_source_atom_idx ON esku.relationship (source_atom_id, source_atom_version);
CREATE INDEX revision_target_atom_idx ON esku.relationship (target_atom_id, target_atom_version);
CREATE INDEX revision_conclusion_idx ON esku.inference (conclusion_atom_id, conclusion_version);

-- Return only the requested edition's history. Do not disclose the other revision or its grant.
CREATE FUNCTION esku.reader_pdf_history(target uuid)
RETURNS TABLE (applicability text, regulatory_status text, recorded_from timestamptz,
               superseded_at timestamptz)
LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT r.record ->> 'applicability', r.record ->> 'regulatory_status',
           entered.registered_at, retired.registered_at
    FROM esku.source_revision r JOIN esku.pdf_layout l ON l.revision_id = r.id
    LEFT JOIN esku.pdf_revision_event entered ON entered.replacement_id = r.id
    LEFT JOIN esku.pdf_revision_event retired ON retired.previous_id = r.id
    WHERE r.id = target AND esku.reader_original(target) IS NOT NULL;
$$;
REVOKE ALL ON FUNCTION esku.reader_pdf_history(uuid) FROM PUBLIC;

DO $$
DECLARE identity_row record;
BEGIN
    FOR identity_row IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'reader' LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION esku.reader_pdf_history(uuid) TO %I',
                       identity_row.login_name);
    END LOOP;
END;
$$;

COMMIT;
