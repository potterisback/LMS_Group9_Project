"""UC015 Record Cash Payment (TC-UC015-01..10)."""
import pytest

from conftest import boom, login
from lms.common.errors import BusinessError


def test_TC_UC015_01_cash_payment_with_change(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    ids = [fx.fine_6000.fine_id, fx.fine_30000.fine_id]
    html = client.post("/staff/cash", data={"member": fx.m4.card_id, "fine_id": ids, "received": "50000",
                                            "action": "preview"}).get_data(as_text=True)
    assert "14,000 VND" in html                                                 # change shown
    html = client.post("/staff/cash", data={"member": fx.m4.card_id, "fine_id": ids, "received": "50000",
                                            "action": "confirm"}).get_data(as_text=True)
    assert "Receipt" in html and "36,000 VND" in html
    p = s.repos.payments.for_member(fx.m4.member_id)[0]
    assert (p.method, p.status, p.received_by, p.amount) == ("Cash", "Successful", fx.librarian.staff_id, 36000)
    assert not s.repos.fines.unpaid_for_member(fx.m4.member_id)


def test_TC_UC015_02_pay_selected_fines_only(s, fx):
    r = s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
    assert r.payment.amount == 6000 and r.change == 0
    assert [f.fine_id for f in s.repos.fines.unpaid_for_member(fx.m4.member_id)] == [fx.fine_30000.fine_id]


def test_TC_UC015_03_email_receipt(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    client.post("/staff/cash", data={"member": fx.m4.card_id, "fine_id": [fx.fine_6000.fine_id],
                                     "received": "6000", "action": "confirm", "email_receipt": "1"})
    assert any("receipt" in m.subject.lower() for m in s.mail.to(fx.m4.email))


def test_TC_UC015_04_member_not_found(client, fx):
    login(client, "lib@lms.test", "Librarian@123")
    assert "Member not found" in client.get("/staff/cash?member=NOPE").get_data(as_text=True)


def test_TC_UC015_05_no_unpaid_fines(client, fx):
    login(client, "lib@lms.test", "Librarian@123")
    assert "No fines to pay" in client.get(f"/staff/cash?member={fx.m1.card_id}").get_data(as_text=True)


def test_TC_UC015_06_amount_too_low(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    html = client.post("/staff/cash", data={"member": fx.m4.card_id, "received": "30000", "action": "confirm",
                                            "fine_id": [fx.fine_6000.fine_id, fx.fine_30000.fine_id]}).get_data(as_text=True)
    assert "6,000 VND missing" in html and not s.repos.payments.for_member(fx.m4.member_id)


def test_TC_UC015_07_librarian_cancels(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    client.post("/staff/cash", data={"member": fx.m4.card_id, "received": "50000", "action": "preview"})
    client.get("/staff/cash")                                                  # Cancel = leave the page
    assert not s.repos.payments.for_member(fx.m4.member_id)


def test_TC_UC015_08_database_error_records_nothing(s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.fines, "save", boom)
    with pytest.raises(BusinessError):
        s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 10000)
    assert not s.repos.payments.for_member(fx.m4.member_id) and len(s.repos.fines.unpaid_for_member(fx.m4.member_id)) == 2


def test_TC_UC015_09_receipt_can_be_reprinted(client, s, fx):
    r = s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
    login(client, "lib@lms.test", "Librarian@123")
    assert "Receipt" in client.get(f"/staff/payments/{r.payment.payment_id}").get_data(as_text=True)


def test_TC_UC015_10_borrowing_unblocked_after_last_fine(s, fx):
    s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id, fx.fine_30000.fine_id], 36000)
    s.circulation.confirm_borrow(fx.lib_actor, fx.m4.member_id, "T1-C1")
    assert s.repos.members.count_active_loans(fx.m4.member_id) == 2


def test_reader_cannot_record_cash(s, fx):
    with pytest.raises(BusinessError):
        s.finance.record_cash(fx.actor(fx.m4), fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
