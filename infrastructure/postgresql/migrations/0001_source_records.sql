BEGIN;

CREATE SCHEMA esku;

CREATE TABLE esku.source_document (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    source_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE
);

CREATE TABLE esku.source_revision (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    document_id uuid GENERATED ALWAYS AS ((record ->> 'document_id')::uuid) STORED NOT NULL
        REFERENCES esku.source_document (id),
    edition_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'edition_key') STORED NOT NULL,
    content_sha256 text COLLATE "C"
        GENERATED ALWAYS AS (record #>> '{original,sha256}') STORED NOT NULL
        CHECK (content_sha256 ~ '^[a-f0-9]{64}$'),
    UNIQUE (document_id, edition_key, content_sha256)
);

CREATE INDEX source_revision_content_sha256_idx ON esku.source_revision (content_sha256);

CREATE TABLE esku.plain_text_fragment (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    revision_id uuid GENERATED ALWAYS AS ((record ->> 'revision_id')::uuid) STORED NOT NULL
        REFERENCES esku.source_revision (id),
    start_offset bigint GENERATED ALWAYS AS ((record ->> 'start')::bigint) STORED NOT NULL,
    end_offset bigint GENERATED ALWAYS AS ((record ->> 'end')::bigint) STORED NOT NULL,
    CHECK (start_offset >= 0 AND end_offset > start_offset),
    CHECK (char_length(record ->> 'text') IS NOT DISTINCT FROM end_offset - start_offset),
    UNIQUE (revision_id, start_offset, end_offset)
);

CREATE TABLE esku.outbox_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revision_id uuid NOT NULL REFERENCES esku.source_revision (id),
    event_type text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at timestamptz,
    UNIQUE (revision_id, event_type)
);

COMMIT;
