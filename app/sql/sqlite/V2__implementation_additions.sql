-- Additions made during implementation (closes open points of report Appendix B.3).

-- B.3.1: the activation token of UC006 is stored on the member row.
ALTER TABLE member ADD COLUMN activation_token VARCHAR(64);
ALTER TABLE member ADD COLUMN activation_expires TIMESTAMP;
CREATE UNIQUE INDEX ux_member_activation_token ON member (activation_token);

-- BR8: replacement and damage fees are configurable settings (UC018).
INSERT INTO setting (key, value) VALUES
  ('damage_fee_vnd', '30000'),
  ('lost_fee_vnd', '150000');

-- UC014 E5: tampered gateway results are flagged for Librarian review (action PAYMENT_FLAGGED).
CREATE INDEX ix_audit_action ON audit_log (action, created_at);
