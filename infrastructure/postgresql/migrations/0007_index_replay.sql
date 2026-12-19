BEGIN;

-- One durable coordinate per concept in the structural sparse representation.
-- Keep these coordinates across restores. They have no semantic distance.
CREATE TABLE esku.concept_dimension (
    concept_id uuid PRIMARY KEY REFERENCES esku.concept (id),
    dimension bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);

ALTER TABLE esku.outbox_event
    DROP CONSTRAINT outbox_event_check,
    ADD COLUMN concept_id uuid UNIQUE REFERENCES esku.concept (id),
    ADD COLUMN relationship_id uuid UNIQUE REFERENCES esku.relationship (id),
    ADD CONSTRAINT one_event_subject CHECK (
        num_nonnulls(revision_id, atom_event_id, concept_id, relationship_id) = 1
    ),
    ADD CONSTRAINT known_event_type CHECK (event_type = CASE
        WHEN revision_id IS NOT NULL THEN 'source_revision_registered'
        WHEN atom_event_id IS NOT NULL THEN 'knowledge_atom_changed'
        WHEN concept_id IS NOT NULL THEN 'concept_registered'
        ELSE 'relationship_registered' END);

CREATE FUNCTION esku.enqueue_graph_record() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF TG_TABLE_NAME = 'concept' THEN
        INSERT INTO esku.concept_dimension (concept_id) VALUES (NEW.id);
        INSERT INTO esku.outbox_event (concept_id, event_type) VALUES (NEW.id, 'concept_registered');
    ELSE
        INSERT INTO esku.outbox_event (relationship_id, event_type)
            VALUES (NEW.id, 'relationship_registered');
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION esku.enqueue_graph_record() FROM PUBLIC;

CREATE TRIGGER concept_projection AFTER INSERT ON esku.concept
    FOR EACH ROW EXECUTE FUNCTION esku.enqueue_graph_record();
CREATE TRIGGER relationship_projection AFTER INSERT ON esku.relationship
    FOR EACH ROW EXECUTE FUNCTION esku.enqueue_graph_record();

INSERT INTO esku.concept_dimension (concept_id) SELECT id FROM esku.concept ORDER BY id;
INSERT INTO esku.outbox_event (concept_id, event_type)
    SELECT id, 'concept_registered' FROM esku.concept ORDER BY id;
INSERT INTO esku.outbox_event (relationship_id, event_type)
    SELECT id, 'relationship_registered' FROM esku.relationship ORDER BY id;

-- A restricted view deliberately omits original text, prompts, reasons, grants and credentials.
CREATE VIEW esku.projection_event AS
SELECT o.id, o.event_type, o.revision_id, o.concept_id,
       a.id AS atom_event_id, a.atom_id, a.after_version AS atom_version,
       ARRAY(
           SELECT ac.concept_id FROM esku.atom_concept ac
           WHERE ac.event_id = a.id ORDER BY ac.concept_id
       ) AS concepts,
       ARRAY(
           SELECT d.dimension FROM esku.atom_concept ac
           JOIN esku.concept_dimension d ON d.concept_id = ac.concept_id
           WHERE ac.event_id = a.id ORDER BY ac.concept_id
       ) AS dimensions,
       ARRAY(
           SELECT DISTINCT s.revision_id FROM esku.atom_evidence e
           JOIN esku.source_statement s ON s.id = e.statement_id
           WHERE e.event_id = a.id ORDER BY s.revision_id
       ) AS revisions,
       r.id AS relationship_id, r.version AS relationship_version,
       r.record ->> 'relationship_type' AS relationship_type,
       r.record #>> '{source,kind}' AS source_kind, COALESCE(r.source_concept_id, src.id) AS source_id,
       r.record #>> '{target,kind}' AS target_kind, COALESCE(r.target_concept_id, dst.id) AS target_id
FROM esku.outbox_event o
LEFT JOIN esku.atom_event a ON a.id = o.atom_event_id
LEFT JOIN esku.relationship r ON r.id = o.relationship_id
LEFT JOIN esku.atom_event src ON (src.atom_id, src.after_version) = (r.source_atom_id, r.source_atom_version)
LEFT JOIN esku.atom_event dst ON (dst.atom_id, dst.after_version) = (r.target_atom_id, r.target_atom_version);

-- No global high-water mark. A transaction with a lower sequence ID may commit later.
CREATE TABLE esku.projection_receipt (
    generation uuid NOT NULL,
    event_id bigint NOT NULL REFERENCES esku.outbox_event (id),
    delivered_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (generation, event_id)
);

COMMIT;
