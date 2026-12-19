BEGIN;

CREATE TABLE esku.original_read_grant (
    revision_id uuid NOT NULL REFERENCES esku.source_revision (id),
    principal_id uuid NOT NULL,
    PRIMARY KEY (revision_id, principal_id)
);

CREATE FUNCTION esku.authorized_original(target_revision uuid, reader_principal uuid)
RETURNS jsonb
LANGUAGE sql
STABLE
STRICT
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT revision.record -> 'original'
    FROM esku.source_revision AS revision
    JOIN esku.original_read_grant AS permission ON permission.revision_id = revision.id
    WHERE revision.id = target_revision
      AND permission.principal_id = reader_principal
      AND revision.record #>> '{rights,collection}' = 'allowed';
$function$;

REVOKE ALL ON FUNCTION esku.authorized_original(uuid, uuid) FROM PUBLIC;

COMMIT;
