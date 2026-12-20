BEGIN;

-- A derived profile points to native statements. Do not change old layouts or offsets.
CREATE TABLE esku.pdf_reading (
    revision_id uuid NOT NULL REFERENCES esku.pdf_layout (revision_id),
    record jsonb NOT NULL,
    profile text GENERATED ALWAYS AS (record ->> 'profile') STORED NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (revision_id, profile),
    CHECK (revision_id IS NOT DISTINCT FROM (record ->> 'revision_id')::uuid),
    CHECK (jsonb_typeof(record -> 'blocks') IS NOT DISTINCT FROM 'array'),
    CHECK ((record ->> 'source_profile') IS NOT DISTINCT FROM 'native-lines/1')
);

CREATE FUNCTION esku.save_pdf_reading(target uuid, proposed jsonb)
RETURNS boolean LANGUAGE plpgsql VOLATILE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM esku.pdf_permit p JOIN esku.current_service() s
      ON s.service = 'source' AND s.principal_id = p.principal_id
      WHERE p.revision_id = target AND p.revoked_at IS NULL FOR UPDATE OF p;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'PDF permission required' USING ERRCODE = '42501';
    END IF;
    IF (proposed ->> 'profile') IS DISTINCT FROM 'reading-order/1' THEN
        RAISE EXCEPTION 'Unsupported PDF reading profile' USING ERRCODE = '23514';
    END IF;
    INSERT INTO esku.pdf_reading (revision_id, record)
        VALUES (target, proposed) ON CONFLICT DO NOTHING;
    IF FOUND THEN RETURN true; END IF;
    IF NOT EXISTS (SELECT 1 FROM esku.pdf_reading r
                   WHERE r.revision_id = target AND r.profile = proposed ->> 'profile'
                     AND r.record = proposed) THEN
        RAISE EXCEPTION 'Conflicting reading order' USING ERRCODE = '23514';
    END IF;
    RETURN false;
END;
$$;

-- Reuse all the grant and withdrawal checks in reader_pdf, including for legacy imports.
CREATE FUNCTION esku.reader_pdf_order(target uuid, requested text)
RETURNS TABLE (revision jsonb, layout jsonb, reading jsonb)
LANGUAGE sql STABLE STRICT SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT p.revision, p.layout, r.record FROM esku.reader_pdf(target) p
    LEFT JOIN esku.pdf_reading r ON r.revision_id = target AND r.profile = requested;
$$;
REVOKE ALL ON FUNCTION esku.save_pdf_reading(uuid, jsonb),
    esku.reader_pdf_order(uuid, text) FROM PUBLIC;

DO $$
DECLARE identity_row record;
BEGIN
    FOR identity_row IN SELECT s.login_name, s.service FROM esku.service_identity s
        JOIN pg_catalog.pg_roles r ON r.rolname = s.login_name
        WHERE s.service IN ('source', 'reader') LOOP
        IF identity_row.service = 'source' THEN
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.save_pdf_reading(uuid, jsonb) TO %I',
                           identity_row.login_name);
        ELSE
            EXECUTE format('GRANT EXECUTE ON FUNCTION esku.reader_pdf_order(uuid, text) TO %I',
                           identity_row.login_name);
        END IF;
    END LOOP;
END;
$$;

COMMIT;
