BEGIN;

-- A bookmark can identify an unresolved review. It cannot authorize a read or record a verdict.
CREATE TABLE esku.review_checkpoint (
    owner_id uuid NOT NULL REFERENCES esku.service_identity(principal_id),
    revision_id uuid NOT NULL REFERENCES esku.source_revision(id),
    ticket text NOT NULL CHECK (ticket ~ '^[0-9a-f]{64}$'),
    evidence text NOT NULL CHECK (evidence ~ '^[0-9a-f]{64}$'),
    candidates varchar(64)[] NOT NULL CHECK (
        array_ndims(candidates) = 1 AND array_lower(candidates, 1) = 1
        AND cardinality(candidates) BETWEEN 1 AND 5
        AND array_position(candidates, NULL) IS NULL
        AND array_to_string(candidates, ',') ~ '^[0-9]+([.][0-9]+)*(,[0-9]+([.][0-9]+)*){0,4}$'
        AND position(',' IN array_to_string(candidates, '')) = 0
    ),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, revision_id, ticket)
);

ALTER TABLE esku.review_checkpoint ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_live_reviews ON esku.review_checkpoint USING (
    owner_id = (SELECT principal_id FROM esku.current_service() WHERE service = 'reader')
    AND EXISTS (
        SELECT 1 FROM esku.reader_pdf(revision_id) p
        CROSS JOIN esku.reader_pdf_history(revision_id) h
        WHERE h.superseded_at IS NULL AND p.revision->>'language' = 'en'
          AND p.revision #>> '{rights,collection}' = 'allowed'
          AND p.revision #>> '{rights,ai_processing}' = 'allowed'
    )
);

DO $$
DECLARE account record;
BEGIN
    FOR account IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'reader' LOOP
        EXECUTE format('GRANT SELECT, INSERT (owner_id, revision_id, ticket, evidence, candidates)
                        ON esku.review_checkpoint TO %I', account.login_name);
    END LOOP;
END;
$$;

COMMIT;
