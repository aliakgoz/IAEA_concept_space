BEGIN;

ALTER TABLE esku.service_identity DROP CONSTRAINT service_identity_service_check;
ALTER TABLE esku.service_identity ADD CONSTRAINT service_identity_service_check CHECK (
    service IN ('source', 'knowledge', 'reader', 'worker', 'budget_admin', 'indexer',
                'graph_reader', 'catalogue', 'controller')
);

-- Private, append-only development runs. None of these records authorize external spending.
CREATE TABLE esku.embedding_plan (
    owner_id uuid NOT NULL REFERENCES esku.service_identity(principal_id),
    job_id uuid NOT NULL,
    revision_id uuid NOT NULL REFERENCES esku.source_revision(id),
    reader_id uuid NOT NULL REFERENCES esku.service_identity(principal_id),
    specification jsonb NOT NULL CHECK (jsonb_typeof(specification) = 'object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, job_id)
);

CREATE TABLE esku.embedding_attempt (
    owner_id uuid NOT NULL,
    job_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    ticket uuid NOT NULL,
    token_count integer NOT NULL CHECK (token_count BETWEEN 3 AND 8192),
    reserve_micros bigint NOT NULL CHECK (reserve_micros >= 0),
    terms jsonb NOT NULL CHECK (jsonb_typeof(terms) = 'object'),
    issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, job_id, ticket),
    FOREIGN KEY (owner_id, job_id) REFERENCES esku.embedding_plan
);

CREATE TABLE esku.embedding_receipt (
    owner_id uuid NOT NULL,
    job_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    object_key text NOT NULL CHECK (object_key ~ '^embedding/v1/[a-f0-9]{64}$'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    version_id text NOT NULL CHECK (version_id NOT IN ('', 'null')),
    entries integer NOT NULL CHECK (entries BETWEEN 1 AND 16),
    run jsonb NOT NULL CHECK (jsonb_typeof(run) = 'object'),
    verified_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, job_id, ordinal),
    UNIQUE (owner_id, job_id, object_key),
    FOREIGN KEY (owner_id, job_id) REFERENCES esku.embedding_plan
);

ALTER TABLE esku.embedding_plan ENABLE ROW LEVEL SECURITY;
ALTER TABLE esku.embedding_attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE esku.embedding_receipt ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_plans ON esku.embedding_plan USING (
    owner_id = (SELECT principal_id FROM esku.current_service() WHERE service = 'controller'));
CREATE POLICY own_attempts ON esku.embedding_attempt USING (
    owner_id = (SELECT principal_id FROM esku.current_service() WHERE service = 'controller'));
CREATE POLICY own_receipts ON esku.embedding_receipt USING (
    owner_id = (SELECT principal_id FROM esku.current_service() WHERE service = 'controller'));

COMMIT;
