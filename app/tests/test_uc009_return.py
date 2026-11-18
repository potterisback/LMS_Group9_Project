"""UC009 Return Book at the desk (TC-UC009-01..08)."""
from datetime import date, timedelta

import pytest

from conftest import boom, copy_status, login
from lms.common.errors import BusinessError


def borrow_then_move(s, fx, member, barcode, days):
    s.circulation.confirm_borrow(fx.lib_actor, member.member_id, barcode)
    s.clock.fix_at(date(2026, 10, 8) + timedelta(days=days))


def test_TC_UC009_01_return_on_time(client, s, fx):
    borrow_then_move(s, fx, fx.m1, "T1-C1", 14)                          # returned on the due date
    login(client, "lib@lms.test", "Librarian@123")
    html = client.post("/staff/return", data={"barcode": "T1-C1", "condition": "Good"}).get_data(as_text=True)
    assert "Return recorded" in html and "No fine is due" in html
    assert copy_status(s, "T1-C1") == "Available"
    loan = s.repos.loans.find(s.db.scalar("SELECT MAX(loan_id) FROM loan"))
    assert loan.status == "Returned" and loan.return_date == date(2026, 10, 22)


def test_TC_UC009_02_return_three_days_late(s, fx):
    borrow_then_move(s, fx, fx.m1, "T1-C1", 17)                          # due 22/10, returned 25/10
    res = s.circulation.confirm_return(fx.lib_actor, "T1-C1")
    assert [(f.reason, f.amount, f.status) for f in res.fines] == [("Overdue", 6000, "Unpaid")]


def test_TC_UC009_03_another_reader_waiting(s, fx):
    # M5 is first in the T2 queue; M4 returns T2-C3
    res = s.circulation.confirm_return(fx.lib_actor, "T2-C3")
    r = s.repos.reservations.find(fx.res_t2.reservation_id)
    assert res.new_status == "Reserved" and r.status == "Ready"
    assert r.hold_until.date() == date(2026, 10, 11)                       # BR7: 3 days
    assert any("ready" in m.subject for m in s.mail.to(fx.m5.email))     # after commit


def test_TC_UC009_04_damaged_copy(s, fx):
    s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")
    res = s.circulation.confirm_return(fx.lib_actor, "T1-C1", "Damaged")
    assert [(f.reason, f.amount) for f in res.fines] == [("Damage", 30000)]
    assert copy_status(s, "T1-C1") == "Withdrawn"


def test_TC_UC009_05_unknown_barcode(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_return("XXXX")
    assert e.value.code == "copy.not_found"


def test_TC_UC009_06_copy_not_on_loan(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_return(fx.lib_actor, "T1-C1")
    assert e.value.code == "loan.not_on_loan" and copy_status(s, "T1-C1") == "Available"


def test_TC_UC009_07_database_error_keeps_loan_open(s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.copies, "save", boom)
    with pytest.raises(BusinessError):
        s.circulation.confirm_return(fx.lib_actor, "T2-C3")
    assert s.repos.loans.active_for_copy(fx.c["T2-C3"].copy_id) is not None
    assert copy_status(s, "T2-C3") == "Borrowed"


def test_TC_UC009_08_notification_failure_does_not_undo_return(s, fx):
    s.mail.fail = True
    s.clock.fix_at(date(2026, 10, 25))                                    # also overdue: fine
    res = s.circulation.confirm_return(fx.lib_actor, "T2-C3")
    assert res.new_status == "Reserved" and res.fines
    assert s.repos.reservations.find(fx.res_t2.reservation_id).status == "Ready"
    assert s.audit.recent(5, "MAIL_FAILED")
