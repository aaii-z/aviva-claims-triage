ALTER TABLE assessments ADD COLUMN uncertain INTEGER NOT NULL DEFAULT 0;
ALTER TABLE assessments ADD COLUMN rationale TEXT;
ALTER TABLE assessments ADD COLUMN trace TEXT;   -- JSON list: one line per pipeline step
