BEGIN;

ALTER TABLE esku.service_identity DROP CONSTRAINT service_identity_service_check;
ALTER TABLE esku.service_identity ADD CONSTRAINT service_identity_service_check CHECK (
    service IN ('source', 'knowledge', 'reader', 'worker', 'budget_admin', 'indexer', 'graph_reader')
);

-- Only the trusted setup path can assign work. Keep all existing receipts.
CREATE TABLE esku.projection_assignment (
    generation uuid PRIMARY KEY,
    principal_id uuid NOT NULL REFERENCES esku.service_identity(principal_id)
);

CREATE FUNCTION esku.assigned_projection(target uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT EXISTS (SELECT 1 FROM esku.projection_assignment a JOIN esku.current_service() s
                   ON a.principal_id = s.principal_id
                   WHERE a.generation = target AND s.service = 'indexer');
$$;
REVOKE ALL ON FUNCTION esku.assigned_projection(uuid) FROM PUBLIC;
-- Previous indexers retain their projection view but need an explicit assignment to resume.
DO $$
DECLARE name_value name;
BEGIN
    FOR name_value IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'indexer' LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION esku.assigned_projection(uuid) TO %I', name_value);
    END LOOP;
END;
$$;

ALTER TABLE esku.projection_receipt ENABLE ROW LEVEL SECURITY;
CREATE POLICY assigned_receipts ON esku.projection_receipt FOR ALL
    USING (esku.assigned_projection(generation))
    WITH CHECK (esku.assigned_projection(generation));

COMMIT;
