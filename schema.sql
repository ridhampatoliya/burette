-- Burette — Postgres event schema (v0 planning draft)
-- Core idea: every signal from OAuth/Playwright normalizes to ONE shape:
--   actor did action on object, in tool, at time, then handed to next.
-- Multi-tenant: every row scoped by company_id. Row-level security enforced.

-- ─────────────────────────────────────────────────────────────
-- TENANCY + AUTH
-- ─────────────────────────────────────────────────────────────

CREATE TABLE company (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    plan            TEXT NOT NULL DEFAULT 'trial',     -- trial | pro | enterprise
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    email           TEXT NOT NULL,
    role            TEXT NOT NULL DEFAULT 'member',     -- owner | admin | member
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (company_id, email)
);

-- ─────────────────────────────────────────────────────────────
-- CONNECTIONS (OAuth tokens — encrypted at rest)
-- ─────────────────────────────────────────────────────────────

CREATE TABLE connection (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    provider        TEXT NOT NULL,                      -- slack | google | playwright
    status          TEXT NOT NULL DEFAULT 'active',     -- active | expired | revoked | error
    scopes          TEXT[] NOT NULL DEFAULT '{}',
    access_token    BYTEA,                              -- pgcrypto encrypted, NEVER plaintext
    refresh_token   BYTEA,                              -- pgcrypto encrypted
    expires_at      TIMESTAMPTZ,
    last_sync_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (company_id, provider)
);

-- ─────────────────────────────────────────────────────────────
-- IDENTITY MAP (one human = many tool accounts)
-- glue slack U123 + google alice@co + erp emp_44 into one person
-- ─────────────────────────────────────────────────────────────

CREATE TABLE actor (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    display_name    TEXT,
    primary_email   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE actor_identity (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id        UUID NOT NULL REFERENCES actor(id) ON DELETE CASCADE,
    provider        TEXT NOT NULL,                      -- slack | google | erp ...
    external_id     TEXT NOT NULL,                      -- U123 / alice@co / emp_44
    UNIQUE (provider, external_id)
);

-- ─────────────────────────────────────────────────────────────
-- RAW EVENTS — the firehose. Everything lands here first.
-- Metadata-first: body_text NULLABLE, populated only when consented.
-- ─────────────────────────────────────────────────────────────

CREATE TABLE event (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    source          TEXT NOT NULL,                      -- slack | gmail | calendar | drive | playwright
    actor_id        UUID REFERENCES actor(id),          -- who (nullable until resolved)
    action          TEXT NOT NULL,                      -- message_sent | email_sent | file_edited | form_submitted | screen_viewed
    object_type     TEXT,                               -- message | invoice | doc | meeting | record
    object_ref      TEXT,                               -- external id of the thing
    tool            TEXT,                               -- human label: "Slack #finance", "NetSuite"
    occurred_at     TIMESTAMPTZ NOT NULL,               -- when it happened (not ingest time)
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB NOT NULL DEFAULT '{}',         -- provider-specific structured fields
    body_text       TEXT,                               -- content; NULL unless body-scope granted
    expires_at      TIMESTAMPTZ                         -- retention: raw events purged after graph built
);

CREATE INDEX idx_event_company_time ON event (company_id, occurred_at DESC);
CREATE INDEX idx_event_actor ON event (actor_id);
CREATE INDEX idx_event_action ON event (company_id, action);
CREATE INDEX idx_event_meta ON event USING GIN (metadata);

-- ─────────────────────────────────────────────────────────────
-- PROCESS GRAPH — Claude's output. The product.
-- ─────────────────────────────────────────────────────────────

CREATE TABLE process (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,                      -- "Invoice approval", "New-hire onboarding"
    confidence      REAL,                               -- 0..1 how sure Claude is
    built_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE process_step (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    process_id      UUID NOT NULL REFERENCES process(id) ON DELETE CASCADE,
    seq             INT NOT NULL,                       -- order in flow
    label           TEXT NOT NULL,                      -- "Manager reviews PO"
    owner_actor_id  UUID REFERENCES actor(id) ON DELETE SET NULL,  -- who does this step
    tool            TEXT,
    avg_duration_s  INT,                                -- avg time spent here
    volume          INT,                                -- how often it runs
    is_bottleneck   BOOLEAN NOT NULL DEFAULT false,
    UNIQUE (process_id, seq)
);

CREATE TABLE process_edge (                             -- handoffs between steps
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    process_id      UUID NOT NULL REFERENCES process(id) ON DELETE CASCADE,
    from_step       UUID NOT NULL REFERENCES process_step(id) ON DELETE CASCADE,
    to_step         UUID NOT NULL REFERENCES process_step(id) ON DELETE CASCADE,
    avg_wait_s      INT                                 -- delay on this handoff = stall signal
);

-- ─────────────────────────────────────────────────────────────
-- INSIGHTS — Claude's automation recommendations
-- ─────────────────────────────────────────────────────────────

CREATE TABLE automation_candidate (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    process_id      UUID NOT NULL REFERENCES process(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    rationale       TEXT,                               -- Claude's plain-English why
    hours_saved_wk  REAL,                               -- estimated weekly time saved
    effort          TEXT,                               -- low | medium | high
    rank            INT,                                -- 1 = top candidate
    status          TEXT NOT NULL DEFAULT 'suggested'   -- suggested | approved | building | live
);

-- ─────────────────────────────────────────────────────────────
-- OPS — agent run logs + cost (your admin view)
-- ─────────────────────────────────────────────────────────────

CREATE TABLE agent_run (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES company(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL,                      -- ingest | discovery | analysis
    status          TEXT NOT NULL,                      -- queued | running | done | failed
    events_processed INT DEFAULT 0,
    claude_tokens_in  INT DEFAULT 0,
    claude_tokens_out INT DEFAULT 0,
    cost_usd        NUMERIC(10,4) DEFAULT 0,            -- margin tracking
    error           TEXT,
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ
);

-- ─────────────────────────────────────────────────────────────
-- EXECUTION — the agent actually DOES the automatable work (Tier 4).
-- Each run takes real input, produces real output, gated by a human.
-- ─────────────────────────────────────────────────────────────

CREATE TABLE execution_run (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id    UUID REFERENCES company(id) ON DELETE CASCADE,
    automation    TEXT NOT NULL,                          -- which automation ran
    status        TEXT NOT NULL DEFAULT 'pending_approval', -- pending_approval | approved | rejected
    rows_in       INT,
    rows_flagged  INT,
    input         JSONB,                                  -- raw input artifact
    output        JSONB,                                  -- the delivered result
    cost_usd      NUMERIC(10,4) DEFAULT 0,
    approved_by   TEXT,                                   -- human gate
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at    TIMESTAMPTZ
);

-- ─────────────────────────────────────────────────────────────
-- ROW-LEVEL SECURITY — tenant isolation (enable per table)
-- ─────────────────────────────────────────────────────────────
-- ALTER TABLE event ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY tenant_isolation ON event
--   USING (company_id = current_setting('app.company_id')::uuid);
