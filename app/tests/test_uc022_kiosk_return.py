"""UC022 Self-Service Return at the kiosk (TC-UC022-01..09)."""
from datetime import timedelta

from conftest import TODAY, boom, copy_status, count


def ret(client, barcode):
    return client.post("/kiosk/return", data={"barcode": barcode}, follow_redirects=True).get_data(as_text=True)


def lend(s, fx, member, barcode):
    s.circulation.confirm_borrow(fx.lib_actor, member.member_id, barcode)


def test_TC_UC022_01_on_time_return_without_login(client, s, fx):
    lend(s, fx, fx.m1, "T1-C1")
    html = ret(client, "T1-C1")
    assert "Returned. Thank you!" in html
    assert copy_status(s, "T1-C1") == "Available"
    assert s.repos.loans.active_for_copy(fx.c["T1-C1"].copy_id) is None
    slip = client.post("/kiosk/return/finish", data={"receipt": "print"}).get_data(as_text=True)
    assert "Return receipt" in slip


def test_TC_UC022_02_overdue_return_creates_fine(client, s, fx):
    lend(s, fx, fx.m1, "T1-C1")
    s.clock.fix_at(TODAY + timedelta(days=17))                                # due 22/10, back 25/10
    html = ret(client, "T1-C1")
    assert "6,000 VND" in html and "Pay it online" in html
    assert [f.amount for f in s.repos.fines.unpaid_for_member(fx.m1.member_id)] == [6000]
    assert count(s, "SELECT COUNT(*) FROM payment") == 0                      # no payment at the kiosk


def test_TC_UC022_03_return_with_waiting_reservation(client, s, fx):
    ret(client, "T2-C3")                                                      # M5 waits for T2
    res = s.repos.reservations.find(fx.res_t2.reservation_id)
    assert res.status == "Ready" and copy_status(s, "T2-C3") == "Reserved"
    assert res.hold_until.date() == TODAY + timedelta(days=3)
    assert any("ready" in m.subject.lower() for m in s.mail.to(fx.m5.email))


def test_TC_UC022_04_return_several_books_one_receipt(client, s, fx):
    ret(client, "T1-C4")
    ret(client, "T1-C5")
    html = client.post("/kiosk/return/finish", data={"receipt": "email"}).get_data(as_text=True)
    assert html.count("Systems Analysis and Design") >= 2
    assert len([m for m in s.mail.to(fx.m2.email) if "return receipt" in m.subject.lower()]) == 1
    assert s.repos.members.count_active_loans(fx.m2.member_id) == 3


def test_TC_UC022_05_unreadable_barcode(client, s):
    assert "Barcode not recognized" in ret(client, "???")


def test_TC_UC022_06_copy_not_on_loan(client, s, fx):
    assert "not on loan" in ret(client, "T1-C1")
    assert copy_status(s, "T1-C1") == "Available"


def test_TC_UC022_07_inactivity_after_a_return(client, s, fx):
    ret(client, "T1-C4")
    s.clock.advance(timedelta(seconds=61))
    html = ret(client, "T1-C5")
    assert "without activity" in html
    assert copy_status(s, "T1-C4") == "Available"                             # completed return stays
    assert copy_status(s, "T1-C5") == "Borrowed"


def test_TC_UC022_08_database_error_keeps_loan_open(client, s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.copies, "save", boom)
    html = ret(client, "T2-C3")
    assert "Nothing was saved" in html and "give the book to a librarian" in html
    assert s.repos.loans.active_for_copy(fx.c["T2-C3"].copy_id) is not None


def test_TC_UC022_09_no_damage_fee_at_the_kiosk(client, s, fx):
    lend(s, fx, fx.m1, "T1-C1")
    ret(client, "T1-C1")
    assert s.repos.fines.unpaid_for_member(fx.m1.member_id) == []             # Unchecked: no damage fee
    assert "condition=Unchecked" in s.db.scalar(
        "SELECT details FROM audit_log WHERE action='LOAN_RETURNED' ORDER BY entry_id DESC LIMIT 1")
