-- Library Management System - database schema, SQLite version of report Appendix A.
-- The PostgreSQL original is kept in sql/postgresql/schema.sql. Same tables, columns,
-- CHECK constraints and partial unique indexes; only the identity syntax and the
-- full-text index differ (SQLite has no GIN index; search uses indexed LIKE).
-- Money in whole VND (NFR-23). Text is UTF-8 (NFR-17).

CREATE TABLE title (
  title_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  isbn         VARCHAR(20),
  name         VARCHAR(300) NOT NULL,
  authors      VARCHAR(500),
  publisher    VARCHAR(200),
  year         SMALLINT CHECK (year BETWEEN 1000 AND 2200),
  category     VARCHAR(100),
  description  TEXT
);
CREATE INDEX ix_title_isbn ON title (isbn);
CREATE INDEX ix_title_name ON title (name COLLATE NOCASE);

CREATE TABLE copy (
  copy_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  title_id  INTEGER NOT NULL REFERENCES title (title_id),
  barcode   VARCHAR(30) NOT NULL UNIQUE,
  status    VARCHAR(12) NOT NULL DEFAULT 'Available'
            CHECK (status IN ('Available','Borrowed','Reserved','Lost','Withdrawn')),
  location  VARCHAR(100),
  version   INT NOT NULL DEFAULT 0
);
CREATE INDEX ix_copy_title_status ON copy (title_id, status);

CREATE TABLE member (
  member_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  university_id      VARCHAR(20)  NOT NULL UNIQUE,
  card_id            VARCHAR(30)  NOT NULL UNIQUE,
  full_name          VARCHAR(150) NOT NULL,
  type               VARCHAR(10)  NOT NULL CHECK (type IN ('Student','Lecturer')),
  faculty            VARCHAR(100),
  email              VARCHAR(200) NOT NULL UNIQUE,
  phone              VARCHAR(20),
  status             VARCHAR(10)  NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Suspended')),
  password_hash      VARCHAR(200),
  pin_hash           VARCHAR(200),
  failed_pin_count   SMALLINT NOT NULL DEFAULT 0,
  kiosk_locked       BOOLEAN  NOT NULL DEFAULT 0,
  failed_login_count SMALLINT NOT NULL DEFAULT 0,
  locked_until       TIMESTAMP
);

CREATE TABLE staff_account (
  staff_id           INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name          VARCHAR(150) NOT NULL,
  email              VARCHAR(200) NOT NULL UNIQUE,
  role               VARCHAR(15)  NOT NULL CHECK (role IN ('Librarian','Administrator')),
  password_hash      VARCHAR(200) NOT NULL,
  status             VARCHAR(10)  NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Disabled')),
  failed_login_count SMALLINT NOT NULL DEFAULT 0,
  locked_until       TIMESTAMP
);

CREATE TABLE loan (
  loan_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id    INTEGER NOT NULL REFERENCES member (member_id),
  copy_id      INTEGER NOT NULL REFERENCES copy (copy_id),
  borrow_date  DATE NOT NULL,
  due_date     DATE NOT NULL,
  return_date  DATE,
  renew_count  SMALLINT NOT NULL DEFAULT 0,
  channel      VARCHAR(6) NOT NULL CHECK (channel IN ('Desk','Kiosk')),
  status       VARCHAR(8) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Returned')),
  CHECK (due_date >= borrow_date),
  CHECK ((status = 'Returned') = (return_date IS NOT NULL))
);
CREATE UNIQUE INDEX ux_loan_one_active_per_copy ON loan (copy_id) WHERE status = 'Active';
CREATE INDEX ix_loan_member_status ON loan (member_id, status);
CREATE INDEX ix_loan_due ON loan (due_date) WHERE status = 'Active';

CREATE TABLE reservation (
  reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id      INTEGER NOT NULL REFERENCES member (member_id),
  title_id       INTEGER NOT NULL REFERENCES title (title_id),
  held_copy_id   INTEGER REFERENCES copy (copy_id),
  created_at     TIMESTAMP NOT NULL,
  status         VARCHAR(10) NOT NULL DEFAULT 'Waiting'
                 CHECK (status IN ('Waiting','Ready','Fulfilled','Cancelled','Expired')),
  hold_until     TIMESTAMP,
  CHECK ((status = 'Ready') = (held_copy_id IS NOT NULL AND hold_until IS NOT NULL))
);
CREATE UNIQUE INDEX ux_reservation_open ON reservation (member_id, title_id)
  WHERE status IN ('Waiting','Ready');
CREATE INDEX ix_reservation_queue ON reservation (title_id, status, created_at);

CREATE TABLE fine (
  fine_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id   INTEGER NOT NULL REFERENCES member (member_id),
  loan_id     INTEGER NOT NULL REFERENCES loan (loan_id),
  reason      VARCHAR(10) NOT NULL CHECK (reason IN ('Overdue','Damage','Lost')),
  amount      BIGINT NOT NULL CHECK (amount >= 0),
  status      VARCHAR(8) NOT NULL DEFAULT 'Unpaid' CHECK (status IN ('Unpaid','Paid')),
  created_at  TIMESTAMP NOT NULL
);
CREATE INDEX ix_fine_member_status ON fine (member_id, status);

CREATE TABLE payment (
  payment_id         INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id          INTEGER NOT NULL REFERENCES member (member_id),
  received_by        INTEGER REFERENCES staff_account (staff_id),
  method             VARCHAR(8)  NOT NULL CHECK (method IN ('Online','Cash')),
  amount             BIGINT      NOT NULL CHECK (amount > 0),
  gateway_reference  VARCHAR(64) UNIQUE,
  status             VARCHAR(10) NOT NULL CHECK (status IN ('Pending','Successful','Failed','Cancelled')),
  created_at         TIMESTAMP NOT NULL,
  completed_at       TIMESTAMP,
  CHECK (method <> 'Cash'   OR (received_by IS NOT NULL AND gateway_reference IS NULL AND status = 'Successful')),
  CHECK (method <> 'Online' OR (received_by IS NULL AND gateway_reference IS NOT NULL))
);
CREATE INDEX ix_payment_member ON payment (member_id, created_at);

CREATE TABLE payment_fine (
  payment_id  INTEGER NOT NULL REFERENCES payment (payment_id),
  fine_id     INTEGER NOT NULL REFERENCES fine (fine_id),
  PRIMARY KEY (payment_id, fine_id)
);
CREATE INDEX ix_payment_fine_fine ON payment_fine (fine_id);

CREATE TABLE setting (
  key    VARCHAR(50) PRIMARY KEY,
  value  VARCHAR(100) NOT NULL
);
INSERT INTO setting (key, value) VALUES
  ('loan_limit', '5'),
  ('loan_period_days', '14'),
  ('renewal_limit', '1'),
  ('fine_rate_vnd_per_day', '2000'),
  ('reservation_limit', '3'),
  ('hold_days', '3'),
  ('kiosk_timeout_seconds', '60'),
  ('kiosk_max_pin_attempts', '3');

CREATE TABLE audit_log (
  entry_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  user_type   VARCHAR(6) CHECK (user_type IN ('Member','Staff','System')),
  user_id     INTEGER,
  action      VARCHAR(50) NOT NULL,
  created_at  TIMESTAMP NOT NULL,
  details     TEXT
);
CREATE INDEX ix_audit_time ON audit_log (created_at);
