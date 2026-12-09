CREATE TABLE IF NOT EXISTS configuration (
  key text PRIMARY KEY,
  value jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS patients (
  canonical_id uuid PRIMARY KEY,
  source text NOT NULL,
  logical_id text NOT NULL,
  raw jsonb NOT NULL,
  UNIQUE (source, logical_id)
);
CREATE TABLE IF NOT EXISTS syncs (
  id uuid PRIMARY KEY,
  source text NOT NULL,
  patient_id text NOT NULL,
  cycle_id text NOT NULL,
  status text NOT NULL DEFAULT 'retrieving',
  cursor text,
  pages integer NOT NULL DEFAULT 0,
  staged integer NOT NULL DEFAULT 0,
  settled integer NOT NULL DEFAULT 0,
  failures integer NOT NULL DEFAULT 0,
  last_error text,
  committed boolean NOT NULL DEFAULT false,
  UNIQUE (source, patient_id, cycle_id)
);
CREATE TABLE IF NOT EXISTS outbox (
  id uuid PRIMARY KEY,
  sync_id uuid NOT NULL REFERENCES syncs(id),
  payload jsonb NOT NULL,
  published boolean NOT NULL DEFAULT false,
  settled boolean NOT NULL DEFAULT false,
  attempts integer NOT NULL DEFAULT 0,
  last_error text,
  ingested_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS raw_versions (
  source text NOT NULL,
  resource_type text NOT NULL,
  logical_id text NOT NULL,
  version text NOT NULL,
  patient_id text NOT NULL,
  raw jsonb NOT NULL,
  raw_digest text NOT NULL,
  PRIMARY KEY (source, resource_type, logical_id, version)
);
CREATE TABLE IF NOT EXISTS canonical_records (
  canonical_id uuid PRIMARY KEY,
  source text NOT NULL,
  resource_type text NOT NULL,
  logical_id text NOT NULL,
  patient_id text NOT NULL,
  version text NOT NULL,
  authority_sequence bigint NOT NULL,
  raw jsonb NOT NULL,
  raw_digest text NOT NULL,
  source_url text NOT NULL,
  normalized_value text,
  normalized_unit text,
  disposition text NOT NULL,
  ingested_at timestamptz NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source, resource_type, logical_id),
  FOREIGN KEY (source, patient_id) REFERENCES patients(source, logical_id)
);
CREATE INDEX IF NOT EXISTS pending_outbox ON outbox(published) WHERE NOT published;
ALTER TABLE syncs ADD COLUMN IF NOT EXISTS last_error text;
