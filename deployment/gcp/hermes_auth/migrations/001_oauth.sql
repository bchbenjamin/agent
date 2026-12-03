BEGIN;
CREATE TABLE IF NOT EXISTS hermes_oidc_adapter (
  model_id TEXT PRIMARY KEY,
  model_name TEXT NOT NULL,
  payload JSONB NOT NULL,
  grant_id TEXT,
  user_code TEXT,
  uid TEXT,
  expires_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS hermes_oidc_grant_idx ON hermes_oidc_adapter(grant_id);
CREATE INDEX IF NOT EXISTS hermes_oidc_uid_idx ON hermes_oidc_adapter(uid);
CREATE INDEX IF NOT EXISTS hermes_oidc_user_code_idx ON hermes_oidc_adapter(user_code);
CREATE INDEX IF NOT EXISTS hermes_oidc_expiry_idx ON hermes_oidc_adapter(expires_at);
CREATE TABLE IF NOT EXISTS hermes_oauth_audit (
  event_id BIGSERIAL PRIMARY KEY,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  event TEXT NOT NULL,
  owner_id TEXT,
  client_id TEXT,
  outcome TEXT NOT NULL,
  request_id TEXT
);
CREATE INDEX IF NOT EXISTS hermes_oauth_audit_created_idx ON hermes_oauth_audit(created_at);
COMMIT;
