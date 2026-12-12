-- Claims as received. payload is the full record (evidence); the other columns are copies
-- of the fields we filter and sort on.
CREATE TABLE claims (
    claim_id            TEXT PRIMARY KEY,
    received_at         TEXT NOT NULL,          -- enol_timestamp, ISO-8601 UTC
    ingested_at         TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'triaged', 'decided')),
    location            TEXT NOT NULL,
    vulnerable          INTEGER NOT NULL,
    injury              INTEGER NOT NULL,
    represented         INTEGER NOT NULL,
    drivable            INTEGER NOT NULL,
    commercial          INTEGER NOT NULL,
    tp_insurer          TEXT,
    estimated_cost_gbp  INTEGER,
    payload             TEXT NOT NULL
);
CREATE INDEX idx_claims_status ON claims (status);
CREATE INDEX idx_claims_received_at ON claims (received_at);

-- What the system suggested. One row per run; never updated.
CREATE TABLE assessments (
    id                INTEGER PRIMARY KEY,
    claim_id          TEXT NOT NULL REFERENCES claims (claim_id),
    created_at        TEXT NOT NULL,
    priority_score    INTEGER NOT NULL,
    priority_band     TEXT NOT NULL,
    priority_reasons  TEXT NOT NULL,            -- JSON list
    cause_code        TEXT,
    liability         TEXT,
    confidence        REAL,
    evidence          TEXT,                     -- JSON list of quotes from the claim
    flags             TEXT NOT NULL,            -- JSON list of data-quality flags
    source            TEXT NOT NULL,            -- 'llm' or 'rules_fallback'
    model             TEXT,
    prompt_version    TEXT
);
CREATE INDEX idx_assessments_claim ON assessments (claim_id);

-- What a handler decided.
CREATE TABLE decisions (
    id              INTEGER PRIMARY KEY,
    claim_id        TEXT NOT NULL REFERENCES claims (claim_id),
    assessment_id   INTEGER REFERENCES assessments (id),
    decided_at      TEXT NOT NULL,
    handler         TEXT NOT NULL,
    cause_code      TEXT NOT NULL,
    liability       TEXT NOT NULL,
    agreed          INTEGER NOT NULL,           -- 1 = confirmed the suggestion, 0 = override
    reason          TEXT
);
CREATE INDEX idx_decisions_claim ON decisions (claim_id);

-- Every step, in order. Append-only (enforced by the triggers below).
CREATE TABLE audit_events (
    id          INTEGER PRIMARY KEY,
    claim_id    TEXT NOT NULL REFERENCES claims (claim_id),
    at          TEXT NOT NULL,
    actor       TEXT NOT NULL,                  -- 'system', 'llm' or a handler id
    event_type  TEXT NOT NULL,
    details     TEXT NOT NULL                   -- JSON
);
CREATE INDEX idx_audit_claim ON audit_events (claim_id);

CREATE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

-- One row per model call: for cost, latency and failure monitoring.
CREATE TABLE llm_calls (
    id              INTEGER PRIMARY KEY,
    claim_id        TEXT,                       -- null for question-box calls
    at              TEXT NOT NULL,
    purpose         TEXT NOT NULL,              -- 'classify' or 'question'
    model           TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    cost_usd        REAL,
    latency_ms      INTEGER NOT NULL,
    outcome         TEXT NOT NULL,              -- 'ok', 'invalid_output', 'error'
    error           TEXT
);
