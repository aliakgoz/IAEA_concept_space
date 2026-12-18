BEGIN;

-- Public bibliographic metadata. No source identifiers, file approvals or text.
CREATE TABLE esku.series_register (
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    ordinal integer NOT NULL CHECK (ordinal > 0),
    code text NOT NULL CHECK (length(code) BETWEEN 1 AND 64),
    record jsonb NOT NULL CHECK (
        jsonb_typeof(record) = 'object'
        AND record ?& ARRAY['code','title','year','level','topics','links','portal','isbn']
        AND record->>'code' IS NOT NULL AND record->>'code' = code
        AND (record - ARRAY['code','title','year','level','topics','links','portal','isbn']) = '{}'::jsonb
    ),
    PRIMARY KEY (digest, ordinal),
    UNIQUE (digest, code)
);

DO $$
DECLARE account record;
BEGIN
    FOR account IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'catalogue' LOOP
        EXECUTE format('GRANT SELECT, INSERT ON esku.series_register TO %I', account.login_name);
    END LOOP;
END;
$$;

COMMIT;
