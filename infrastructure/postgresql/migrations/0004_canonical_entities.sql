BEGIN;

CREATE TABLE esku.model_execution (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    execution_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE,
    model_name text COLLATE "C" GENERATED ALWAYS AS (record ->> 'model_name') STORED NOT NULL,
    model_version text COLLATE "C" GENERATED ALWAYS AS (record ->> 'model_version') STORED NOT NULL,
    UNIQUE (id, model_name, model_version)
);

ALTER TABLE esku.atom_event
    ADD COLUMN model_execution_id uuid
        GENERATED ALWAYS AS ((snapshot #>> '{model,execution_id}')::uuid) STORED,
    ADD COLUMN model_name text COLLATE "C" GENERATED ALWAYS AS (snapshot #>> '{model,name}') STORED,
    ADD COLUMN model_version text COLLATE "C" GENERATED ALWAYS AS (snapshot #>> '{model,version}') STORED,
    ADD FOREIGN KEY (model_execution_id, model_name, model_version)
        REFERENCES esku.model_execution (id, model_name, model_version),
    ADD CHECK (model_execution_id IS NULL OR (model_name IS NOT NULL AND model_version IS NOT NULL));

CREATE TABLE esku.relationship (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    relationship_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL,
    version bigint GENERATED ALWAYS AS ((record ->> 'version')::bigint) STORED NOT NULL CHECK (version > 0),
    source_concept_id uuid GENERATED ALWAYS AS ((record #>> '{source,concept_id}')::uuid) STORED
        REFERENCES esku.concept (id),
    source_atom_id uuid GENERATED ALWAYS AS ((record #>> '{source,atom_id}')::uuid) STORED,
    source_atom_version bigint GENERATED ALWAYS AS ((record #>> '{source,version}')::bigint) STORED,
    target_concept_id uuid GENERATED ALWAYS AS ((record #>> '{target,concept_id}')::uuid) STORED
        REFERENCES esku.concept (id),
    target_atom_id uuid GENERATED ALWAYS AS ((record #>> '{target,atom_id}')::uuid) STORED,
    target_atom_version bigint GENERATED ALWAYS AS ((record #>> '{target,version}')::bigint) STORED,
    model_execution_id uuid GENERATED ALWAYS AS ((record ->> 'model_execution_id')::uuid) STORED
        REFERENCES esku.model_execution (id),
    UNIQUE (relationship_key, version),
    CHECK (num_nonnulls(source_concept_id, source_atom_id) = 1),
    CHECK (num_nonnulls(target_concept_id, target_atom_id) = 1),
    CHECK ((record #>> '{source,kind}') IS NOT DISTINCT FROM
        CASE WHEN source_concept_id IS NOT NULL THEN 'concept' ELSE 'atom' END),
    CHECK ((record #>> '{target,kind}') IS NOT DISTINCT FROM
        CASE WHEN target_concept_id IS NOT NULL THEN 'concept' ELSE 'atom' END),
    FOREIGN KEY (source_atom_id, source_atom_version)
        REFERENCES esku.atom_event (atom_id, after_version) MATCH FULL,
    FOREIGN KEY (target_atom_id, target_atom_version)
        REFERENCES esku.atom_event (atom_id, after_version) MATCH FULL
);

CREATE TABLE esku.relationship_evidence (
    relationship_id uuid NOT NULL REFERENCES esku.relationship (id),
    statement_id uuid NOT NULL REFERENCES esku.source_statement (id),
    role text NOT NULL CHECK (role IN ('supports', 'counterevidence')),
    PRIMARY KEY (relationship_id, statement_id, role)
);

CREATE INDEX relationship_evidence_statement_idx
    ON esku.relationship_evidence (statement_id, relationship_id);

CREATE TABLE esku.inference (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    inference_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE,
    conclusion_atom_id uuid GENERATED ALWAYS AS ((record #>> '{conclusion,atom_id}')::uuid) STORED NOT NULL,
    conclusion_version bigint GENERATED ALWAYS AS ((record #>> '{conclusion,version}')::bigint) STORED NOT NULL,
    model_execution_id uuid GENERATED ALWAYS AS ((record ->> 'model_execution_id')::uuid) STORED
        REFERENCES esku.model_execution (id),
    FOREIGN KEY (conclusion_atom_id, conclusion_version) REFERENCES esku.atom_event (atom_id, after_version)
);

CREATE TABLE esku.inference_premise (
    inference_id uuid NOT NULL REFERENCES esku.inference (id),
    atom_id uuid NOT NULL,
    atom_version bigint NOT NULL,
    PRIMARY KEY (inference_id, atom_id, atom_version),
    FOREIGN KEY (atom_id, atom_version) REFERENCES esku.atom_event (atom_id, after_version)
);

CREATE INDEX inference_premise_atom_version_idx
    ON esku.inference_premise (atom_id, atom_version, inference_id);

CREATE TABLE esku.inference_relationship (
    inference_id uuid NOT NULL REFERENCES esku.inference (id),
    relationship_id uuid NOT NULL REFERENCES esku.relationship (id),
    PRIMARY KEY (inference_id, relationship_id)
);

CREATE INDEX inference_relationship_version_idx
    ON esku.inference_relationship (relationship_id, inference_id);

CREATE TABLE esku.spatial_map (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    map_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL,
    version bigint GENERATED ALWAYS AS ((record ->> 'version')::bigint) STORED NOT NULL CHECK (version > 0),
    UNIQUE (map_key, version)
);

CREATE TABLE esku.spatial_representation (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    map_id uuid GENERATED ALWAYS AS ((record ->> 'map_id')::uuid) STORED NOT NULL
        REFERENCES esku.spatial_map (id),
    concept_id uuid GENERATED ALWAYS AS ((record ->> 'concept_id')::uuid) STORED NOT NULL
        REFERENCES esku.concept (id),
    UNIQUE (map_id, concept_id)
);

COMMIT;
