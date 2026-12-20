BEGIN;

CREATE INDEX pdf_active_importer ON esku.pdf_permit (principal_id, citation_id)
    WHERE revoked_at IS NULL;

-- The public catalogue cannot inspect approvals. A source login sees only its own active files.
CREATE FUNCTION esku.pdf_readiness(targets uuid[])
RETURNS TABLE (citation_id uuid, citation jsonb, revision_id uuid, collection text,
               ai_processing text, redistribution text, imported boolean)
LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT c.id, c.record, p.revision_id, p.revision #>> '{rights,collection}',
           p.revision #>> '{rights,ai_processing}', p.revision #>> '{rights,redistribution}',
           l.revision_id IS NOT NULL
    FROM esku.public_citation c CROSS JOIN esku.current_service() s
    LEFT JOIN esku.pdf_permit p ON p.citation_id = c.id AND p.principal_id = s.principal_id
                              AND p.revoked_at IS NULL
    LEFT JOIN esku.pdf_layout l ON l.revision_id = p.revision_id AND l.citation_id = c.id
    WHERE s.service = 'source' AND cardinality(targets) BETWEEN 1 AND 500
      AND array_ndims(targets) = 1 AND c.id = ANY(targets);
$$;

REVOKE ALL ON FUNCTION esku.pdf_readiness(uuid[]) FROM PUBLIC;

DO $$
DECLARE identity_row record;
BEGIN
    FOR identity_row IN SELECT s.login_name FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name WHERE s.service = 'source' LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION esku.pdf_readiness(uuid[]) TO %I',
                       identity_row.login_name);
    END LOOP;
END;
$$;

COMMIT;
