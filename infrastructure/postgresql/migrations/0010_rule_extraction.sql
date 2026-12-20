BEGIN;

ALTER TABLE esku.knowledge_atom DROP CONSTRAINT knowledge_atom_origin_check;
ALTER TABLE esku.knowledge_atom ADD CONSTRAINT knowledge_atom_origin_check CHECK (
    origin IN ('original_source', 'rule_extracted', 'ai_extracted', 'ai_inferred')
);

COMMIT;
