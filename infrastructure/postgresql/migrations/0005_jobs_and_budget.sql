BEGIN;

CREATE TABLE esku.verification_job (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    job_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE,
    revision_id uuid GENERATED ALWAYS AS ((record ->> 'revision_id')::uuid) STORED NOT NULL
        REFERENCES esku.source_revision (id),
    temporal_run_id uuid UNIQUE,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'succeeded', 'failed')),
    result jsonb CHECK (result IS NULL OR jsonb_typeof(result) = 'object'),
    failure_code text,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at timestamptz,
    CHECK ((status = 'succeeded') = (result IS NOT NULL)),
    CHECK ((status = 'failed') = (failure_code IS NOT NULL)),
    CHECK ((status IN ('succeeded', 'failed')) = (finished_at IS NOT NULL))
);

CREATE TABLE esku.external_budget (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    budget_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE,
    token_limit bigint GENERATED ALWAYS AS ((record ->> 'token_limit')::bigint) STORED NOT NULL
        CHECK (token_limit >= 0),
    cost_limit numeric GENERATED ALWAYS AS ((record #>> '{cost_limit,amount}')::numeric) STORED NOT NULL
        CHECK (cost_limit >= 0 AND cost_limit < 'Infinity'::numeric),
    currency text GENERATED ALWAYS AS (record #>> '{cost_limit,currency}') STORED NOT NULL,
    held_tokens bigint NOT NULL DEFAULT 0 CHECK (held_tokens >= 0),
    held_cost numeric NOT NULL DEFAULT 0 CHECK (held_cost >= 0 AND held_cost < 'Infinity'::numeric),
    charged_tokens numeric NOT NULL DEFAULT 0 CHECK (charged_tokens >= 0 AND charged_tokens < 'Infinity'::numeric),
    charged_cost numeric NOT NULL DEFAULT 0 CHECK (charged_cost >= 0 AND charged_cost < 'Infinity'::numeric)
);

CREATE TABLE esku.budget_reservation (
    id uuid PRIMARY KEY,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    attempt_key text COLLATE "C" GENERATED ALWAYS AS (record ->> 'key') STORED NOT NULL UNIQUE,
    budget_id uuid GENERATED ALWAYS AS ((record ->> 'budget_id')::uuid) STORED NOT NULL
        REFERENCES esku.external_budget (id),
    status text NOT NULL DEFAULT 'reserved' CHECK (status IN ('reserved', 'claimed', 'settled', 'released')),
    execution_id uuid UNIQUE REFERENCES esku.model_execution (id),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    claimed_at timestamptz,
    closed_at timestamptz,
    CHECK ((status IN ('claimed', 'settled')) = (claimed_at IS NOT NULL)),
    CHECK ((status IN ('settled', 'released')) = (closed_at IS NOT NULL)),
    CHECK ((status = 'settled') = (execution_id IS NOT NULL))
);

ALTER TABLE esku.model_execution
    ADD COLUMN reservation_id uuid
        GENERATED ALWAYS AS ((record ->> 'reservation_id')::uuid) STORED
        REFERENCES esku.budget_reservation (id);

COMMIT;
