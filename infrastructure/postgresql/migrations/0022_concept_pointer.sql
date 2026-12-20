BEGIN;

-- Source navigation only. This table has no assertion, model input or approval column.
CREATE TABLE esku.concept_pointer (
    owner_id uuid NOT NULL REFERENCES esku.service_identity(principal_id),
    revision_id uuid NOT NULL REFERENCES esku.source_revision(id),
    concept_id uuid NOT NULL REFERENCES esku.concept(id),
    paragraph varchar(32) NOT NULL CHECK (paragraph ~ '^[0-9]+([.][0-9]+){1,6}$'),
    block_id uuid NOT NULL,
    page integer NOT NULL CHECK (page > 0),
    unit varchar(24) NOT NULL CHECK (unit ~ '^(Principle|Requirement) [1-9][0-9]{0,3}$'),
    fingerprint text NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, revision_id, concept_id, paragraph)
);
CREATE INDEX concept_pointer_by_topic ON esku.concept_pointer(owner_id, concept_id, revision_id);

ALTER TABLE esku.concept_pointer ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_readable_pointers ON esku.concept_pointer USING (
    owner_id = (SELECT principal_id FROM esku.current_service() WHERE service = 'reader')
    AND EXISTS (
        SELECT 1 FROM esku.reader_pdf(revision_id) p
        CROSS JOIN esku.reader_pdf_history(revision_id) h
        WHERE h.superseded_at IS NULL AND p.revision->>'language' = 'en'
          AND p.revision #>> '{rights,collection}' = 'allowed'
    )
);

DO $$
DECLARE account record;
BEGIN
    FOR account IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'reader' LOOP
        EXECUTE format('GRANT SELECT, INSERT (owner_id, revision_id, concept_id, paragraph,
                        block_id, page, unit, fingerprint) ON esku.concept_pointer TO %I', account.login_name);
    END LOOP;
END;
$$;

COMMIT;
