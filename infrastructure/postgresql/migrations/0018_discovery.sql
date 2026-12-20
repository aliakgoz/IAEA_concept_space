BEGIN;

-- External identifiers belong to a discovery set. They cannot act as file permits.
CREATE TABLE esku.discovery_set (
    digest text PRIMARY KEY CHECK (digest ~ '^[a-f0-9]{64}$'),
    n integer NOT NULL CHECK (n > 0)
);

CREATE TABLE esku.discovery_observation (
    digest text NOT NULL REFERENCES esku.discovery_set,
    observed date NOT NULL,
    source text NOT NULL,
    profile text NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (digest, observed, source, profile)
);

CREATE TABLE esku.discovery_record (
    digest text NOT NULL REFERENCES esku.discovery_set,
    doi text NOT NULL,
    record jsonb NOT NULL CHECK (
        jsonb_typeof(record) = 'object' AND record ?& ARRAY['doi','publisher','kind','title','year','landing']
        AND record->>'doi' IS NOT NULL AND record->>'doi' = doi
        AND (record - ARRAY['doi','publisher','kind','title','year','landing','isbn','series','code','language'])
            = '{}'::jsonb
    ),
    PRIMARY KEY (digest, doi)
);

DO $$
DECLARE account record;
BEGIN
    FOR account IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'catalogue' LOOP
        EXECUTE format('GRANT SELECT, INSERT ON esku.discovery_set, esku.discovery_record, esku.discovery_observation TO %I',
                       account.login_name);
    END LOOP;
END;
$$;

COMMIT;
