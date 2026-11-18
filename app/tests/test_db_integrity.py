"""6.1.5 Database integrity checks, rerun against the SQLite migrations the application uses.
(The report ran the same ten checks against the PostgreSQL script of Appendix A.)"""
import sqlite3

import pytest

NOW = "2026-10-08 08:00:00"


@pytest.fixture
def db(s):
    c = s.db.conn
    c.execute("INSERT INTO title (name) VALUES ('T')")
    c.execute("INSERT INTO copy (title_id, barcode) VALUES (1, 'B1')")
    c.execute("INSERT INTO member (university_id, card_id, full_name, type, email) "
              "VALUES ('U1', 'C1', 'Nguyễn Văn An', 'Student', 'a@x.vn')")
    c.execute("INSERT INTO staff_account (full_name, email, role, password_hash) "
              "VALUES ('L', 'l@x.vn', 'Librarian', 'h')")
    return c


def loan(db, status="Active", ret=None):
    db.execute("INSERT INTO loan (member_id, copy_id, borrow_date, due_date, return_date, channel, status) "
               "VALUES (1, 1, '2026-10-08', '2026-10-22', ?, 'Desk', ?)", (ret, status))


def test_check_01_schema_and_settings_load(s):
    tables = {r[0] for r in s.db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"title", "copy", "member", "staff_account", "loan", "reservation", "fine", "payment",
            "payment_fine", "setting", "audit_log", "schema_version"} <= tables
    assert s.db.scalar("SELECT COUNT(*) FROM setting") >= 10
    assert [r[0] for r in s.db.query("SELECT version FROM schema_version ORDER BY version")] == [1, 2]


def test_check_02_second_active_loan_for_same_copy_refused(db):
    loan(db)
    with pytest.raises(sqlite3.IntegrityError):
        loan(db)


def test_check_03_returned_loan_needs_return_date(db):
    with pytest.raises(sqlite3.IntegrityError):
        loan(db, "Returned", None)


def test_check_04_closed_loan_then_borrow_again(db):
    loan(db)
    db.execute("UPDATE loan SET status='Returned', return_date='2026-10-10'")
    loan(db)
    assert db.execute("SELECT COUNT(*) FROM loan").fetchone()[0] == 2


def test_check_05_duplicate_open_reservation_refused(db):
    db.execute("INSERT INTO reservation (member_id, title_id, created_at) VALUES (1, 1, ?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO reservation (member_id, title_id, created_at) VALUES (1, 1, ?)", (NOW,))


def test_check_06_ready_reservation_needs_held_copy(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO reservation (member_id, title_id, created_at, status, hold_until) "
                   "VALUES (1, 1, ?, 'Ready', ?)", (NOW, NOW))


def test_check_07_cash_payment_needs_librarian(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO payment (member_id, method, amount, status, created_at) "
                   "VALUES (1, 'Cash', 6000, 'Successful', ?)", (NOW,))


def test_check_08_online_payment_needs_gateway_reference(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO payment (member_id, method, amount, status, created_at) "
                   "VALUES (1, 'Online', 6000, 'Pending', ?)", (NOW,))


def test_check_09_cash_payment_pays_fine(db):
    loan(db, "Returned", "2026-10-10")
    db.execute("INSERT INTO fine (member_id, loan_id, reason, amount, created_at) VALUES (1, 1, 'Overdue', 6000, ?)", (NOW,))
    db.execute("INSERT INTO payment (member_id, received_by, method, amount, status, created_at) "
               "VALUES (1, 1, 'Cash', 6000, 'Successful', ?)", (NOW,))
    db.execute("INSERT INTO payment_fine VALUES (1, 1)")
    db.execute("UPDATE fine SET status='Paid' WHERE fine_id=1")
    assert db.execute("SELECT COUNT(*) FROM fine WHERE member_id=1 AND status='Unpaid'").fetchone()[0] == 0


def test_check_10_duplicate_gateway_reference_refused(db):
    sql = ("INSERT INTO payment (member_id, method, amount, gateway_reference, status, created_at) "
           "VALUES (1, 'Online', 6000, 'GW-1', 'Pending', ?)")
    db.execute(sql, (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, (NOW,))


def test_extra_foreign_keys_are_enforced(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO copy (title_id, barcode) VALUES (999, 'B2')")


def test_extra_copy_status_and_negative_fine_refused(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE copy SET status='Missing'")
    loan(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO fine (member_id, loan_id, reason, amount, created_at) VALUES (1, 1, 'Overdue', -1, ?)", (NOW,))
