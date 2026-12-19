BEGIN;

ALTER TABLE esku.service_identity DROP CONSTRAINT service_identity_service_check;
ALTER TABLE esku.service_identity ADD CONSTRAINT service_identity_service_check CHECK (
    service IN ('source', 'knowledge', 'reader', 'worker', 'budget_admin', 'indexer',
                'graph_reader', 'catalogue')
);

-- A public citation never creates a full-text revision, a grant, a job or an outbox event.
CREATE TABLE esku.public_citation (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (
        jsonb_typeof(record) = 'object'
        AND record ?& ARRAY['code','title','year','isbn','series','publisher','source_url']
        AND (record - ARRAY['code','title','year','isbn','series','publisher','source_url']) = '{}'::jsonb
    ),
    isbn text GENERATED ALWAYS AS (record ->> 'isbn') STORED NOT NULL UNIQUE,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

COMMIT;
