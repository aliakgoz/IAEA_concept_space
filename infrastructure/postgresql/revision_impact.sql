-- Each node is an exact version. UNION removes repeats and terminates cycles.
WITH RECURSIVE affected(kind, id) AS (
    (SELECT 'atom'::text, e.event_id FROM esku.atom_evidence e WHERE e.statement_id = ANY(%(ids)s::uuid[])
     UNION
     SELECT 'relationship', e.relationship_id FROM esku.relationship_evidence e
        WHERE e.statement_id = ANY(%(ids)s::uuid[]))
    UNION
    SELECT edge.kind, edge.id FROM affected a
    CROSS JOIN LATERAL (
        -- Follow both ends, but only for the referenced version.
        SELECT 'relationship'::text, r.id
        FROM esku.atom_event v JOIN esku.relationship r
          ON (r.source_atom_id = v.atom_id AND r.source_atom_version = v.after_version)
          OR (r.target_atom_id = v.atom_id AND r.target_atom_version = v.after_version)
        WHERE a.kind = 'atom' AND v.id = a.id
        UNION ALL
        SELECT 'inference', p.inference_id
        FROM esku.atom_event v JOIN esku.inference_premise p
          ON p.atom_id = v.atom_id AND p.atom_version = v.after_version
        WHERE a.kind = 'atom' AND v.id = a.id
        UNION ALL
        SELECT 'inference', i.id
        FROM esku.atom_event v JOIN esku.inference i
          ON i.conclusion_atom_id = v.atom_id AND i.conclusion_version = v.after_version
        WHERE a.kind = 'atom' AND v.id = a.id
        UNION ALL
        SELECT 'inference', p.inference_id FROM esku.inference_relationship p
        WHERE a.kind = 'relationship' AND p.relationship_id = a.id
        UNION ALL
        SELECT 'atom', v.id FROM esku.inference i JOIN esku.atom_event v
          ON i.conclusion_atom_id = v.atom_id AND i.conclusion_version = v.after_version
        WHERE a.kind = 'inference' AND i.id = a.id
        UNION ALL
        -- Concept membership is informative. Never invalidate every member of a concept.
        SELECT 'concept', c.concept_id FROM esku.atom_concept c
        WHERE a.kind = 'atom' AND c.event_id = a.id
        UNION ALL
        SELECT 'concept', endpoint.id FROM esku.relationship r
        CROSS JOIN LATERAL (VALUES (r.source_concept_id), (r.target_concept_id)) endpoint(id)
        WHERE a.kind = 'relationship' AND r.id = a.id AND endpoint.id IS NOT NULL
    ) edge(kind, id)
)
SELECT a.kind, coalesce(v.atom_id, a.id) AS key, v.after_version
FROM affected a LEFT JOIN esku.atom_event v ON a.kind = 'atom' AND v.id = a.id
ORDER BY a.kind, key, v.after_version;
