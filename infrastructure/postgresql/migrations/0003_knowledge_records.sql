BEGIN;

ALTER TABLE esku.plain_text_fragment ADD UNIQUE (revision_id, id);

CREATE TABLE esku.source_section (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    revision_id uuid GENERATED ALWAYS AS ((record ->> 'revision_id')::uuid) STORED NOT NULL,
    section_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL,
    fragment_id uuid GENERATED ALWAYS AS ((record ->> 'fragment_id')::uuid) STORED NOT NULL,
    parent_id uuid GENERATED ALWAYS AS ((record ->> 'parent_id')::uuid) STORED,
    UNIQUE (revision_id, section_key),
    UNIQUE (revision_id, id),
    FOREIGN KEY (revision_id, fragment_id) REFERENCES esku.plain_text_fragment (revision_id, id),
    FOREIGN KEY (revision_id, parent_id) REFERENCES esku.source_section (revision_id, id),
    CHECK (parent_id IS DISTINCT FROM id)
);

CREATE TABLE esku.source_statement (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    revision_id uuid GENERATED ALWAYS AS ((record ->> 'revision_id')::uuid) STORED NOT NULL,
    fragment_id uuid GENERATED ALWAYS AS ((record ->> 'fragment_id')::uuid) STORED NOT NULL,
    section_id uuid GENERATED ALWAYS AS ((record ->> 'section_id')::uuid) STORED,
    UNIQUE (fragment_id),
    FOREIGN KEY (revision_id, fragment_id) REFERENCES esku.plain_text_fragment (revision_id, id),
    FOREIGN KEY (revision_id, section_id) REFERENCES esku.source_section (revision_id, id)
);

CREATE TABLE esku.proposition (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object')
);

CREATE TABLE esku.concept (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    concept_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE
);

CREATE TABLE esku.knowledge_atom (
    id uuid PRIMARY KEY,
    atom_key text COLLATE "C" NOT NULL UNIQUE,
    origin text NOT NULL CHECK (origin IN ('original_source', 'ai_extracted', 'ai_inferred'))
);

CREATE TABLE esku.atom_event (
    id uuid PRIMARY KEY,
    atom_id uuid NOT NULL REFERENCES esku.knowledge_atom (id),
    proposition_id uuid NOT NULL REFERENCES esku.proposition (id),
    before_version bigint,
    after_version bigint NOT NULL CHECK (after_version > 0),
    restored_from_version bigint,
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    actor_id uuid NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (atom_id, after_version),
    FOREIGN KEY (atom_id, before_version) REFERENCES esku.atom_event (atom_id, after_version),
    FOREIGN KEY (atom_id, restored_from_version) REFERENCES esku.atom_event (atom_id, after_version),
    CHECK (before_version IS NOT DISTINCT FROM NULLIF(after_version - 1, 0)),
    CHECK (restored_from_version IS NULL OR (
        before_version IS NOT NULL AND restored_from_version < before_version
    ))
);

CREATE TABLE esku.atom_evidence (
    event_id uuid NOT NULL REFERENCES esku.atom_event (id),
    statement_id uuid NOT NULL REFERENCES esku.source_statement (id),
    role text NOT NULL CHECK (role IN ('supports', 'counterevidence')),
    note text,
    PRIMARY KEY (event_id, statement_id, role)
);

CREATE INDEX atom_evidence_statement_idx ON esku.atom_evidence (statement_id, event_id);

CREATE TABLE esku.atom_concept (
    event_id uuid NOT NULL REFERENCES esku.atom_event (id),
    concept_id uuid NOT NULL REFERENCES esku.concept (id),
    PRIMARY KEY (event_id, concept_id)
);

CREATE INDEX atom_concept_concept_idx ON esku.atom_concept (concept_id, event_id);

ALTER TABLE esku.outbox_event
    ALTER COLUMN revision_id DROP NOT NULL,
    ADD COLUMN atom_event_id uuid UNIQUE REFERENCES esku.atom_event (id),
    ADD CHECK ((revision_id IS NOT NULL) <> (atom_event_id IS NOT NULL));

COMMIT;
