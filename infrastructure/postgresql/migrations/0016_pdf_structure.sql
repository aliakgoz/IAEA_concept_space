BEGIN;

-- Preserve the original function grants and store both profiles under the same lock.
CREATE OR REPLACE FUNCTION esku.save_pdf_reading(target uuid, proposed jsonb)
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
    IF coalesce(proposed ->> 'profile', '') NOT IN ('reading-order/1', 'reading-order/2') THEN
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

COMMIT;
