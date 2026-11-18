-- Additions made during implementation (PostgreSQL version of migration V2).
-- Closes open points of report Appendix B.3. Run after 01_schema.sql.

-- B.3.1: the activation token of UC006 is stored on the member row.
ALTER TABLE member ADD COLUMN activation_token VARCHAR(64);
ALTER TABLE member ADD COLUMN activation_expires TIMESTAMPTZ;
CREATE UNIQUE INDEX ux_member_activation_token ON member (activation_token);

-- werkzeug salted hashes (scrypt) are longer than the 100 characters planned in 4.4.
ALTER TABLE member ALTER COLUMN password_hash TYPE VARCHAR(200);
ALTER TABLE member ALTER COLUMN pin_hash TYPE VARCHAR(200);
ALTER TABLE staff_account ALTER COLUMN password_hash TYPE VARCHAR(200);

-- BR8: replacement and damage fees are configurable settings (UC018).
INSERT INTO setting (key, value) VALUES
  ('damage_fee_vnd', '30000'),
  ('lost_fee_vnd', '150000');

-- UC014 E5: flagged gateway results are listed for Librarian review (action PAYMENT_FLAGGED).
CREATE INDEX ix_audit_action ON audit_log (action, created_at);

-- Schema version table used by the application's migration runner.
CREATE TABLE IF NOT EXISTS schema_version (version INT PRIMARY KEY, script TEXT NOT NULL DEFAULT '', applied_at TIMESTAMPTZ NOT NULL DEFAULT now());
INSERT INTO schema_version (version, script) VALUES (1, 'V1__schema.sql'), (2, 'V2__implementation_additions.sql');
