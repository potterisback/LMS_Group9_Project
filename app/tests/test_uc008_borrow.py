"""UC008 Borrow Book at the desk and UC020 eligibility (TC-UC008-01..13)."""
import threading
from datetime import date

import pytest

from conftest import boom, copy_status, count, login
from lms.common.errors import BusinessError


def test_TC_UC008_01_borrow_one_available_copy(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    client.get(f"/staff/borrow?member={fx.m1.card_id}")
    html = client.post("/staff/borrow/check", data={"barcode": "T1-C1"}).get_data(as_text=True)
    assert "22/10/2026" in html                                    # due = 08/10 + 14 days
    client.post("/staff/borrow/confirm", data={"barcode": "T1-C1"})
    slip = client.post("/staff/borrow/finish").get_data(as_text=True)
    assert "Loan slip" in slip and "Systems Analysis and Design" in slip and "22/10/2026" in slip
    assert copy_status(s, "T1-C1") == "Borrowed"
    assert s.repos.members.count_active_loans(fx.m1.member_id) == 1


def test_TC_UC008_02_borrow_several_copies_one_session(s, fx):
    for bc in ("T1-C1", "T1-C2"):
        s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, bc)
    assert s.repos.members.count_active_loans(fx.m1.member_id) == 2
    assert copy_status(s, "T1-C1") == copy_status(s, "T1-C2") == "Borrowed"


def test_TC_UC008_03_loan_limit_reached_by_last_copy(s, fx):
    loan = s.repos.loans.active_for_copy(fx.c["T3-C1"].copy_id)      # M2 returns one: 4 loans
    s.circulation.confirm_return(fx.lib_actor, "T3-C1")
    s.circulation.confirm_borrow(fx.lib_actor, fx.m2.member_id, "T1-C1")   # 5th accepted
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_borrow(fx.lib_actor, fx.m2.member_id, "T1-C2")
    assert e.value.code == "elig.loan_limit" and loan is not None


def test_TC_UC008_04_copy_reserved_for_this_member(s, fx):
    s.circulation.confirm_borrow(fx.lib_actor, fx.m5.member_id, "T1-C3")
    assert s.repos.reservations.find(fx.res_t1.reservation_id).status == "Fulfilled"
    assert copy_status(s, "T1-C3") == "Borrowed"


def test_TC_UC008_05_member_not_found(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.start_borrow("99999999")
    assert e.value.code == "member.not_found"


def test_TC_UC008_06_suspended_member(s, fx):
    start = s.circulation.start_borrow(fx.m3.card_id)
    assert start["eligibility"].reason == "elig.suspended"
    with pytest.raises(BusinessError):
        s.circulation.confirm_borrow(fx.lib_actor, fx.m3.member_id, "T1-C1")


def test_TC_UC008_07_member_with_unpaid_fine(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    client.get(f"/staff/borrow?member={fx.m4.card_id}")
    html = client.get("/staff/borrow").get_data(as_text=True)
    assert "unpaid fines" in html and "/staff/cash?member=" in html      # offer UC015
    assert count(s, "SELECT COUNT(*) FROM loan WHERE member_id = ? AND status='Active'", (fx.m4.member_id,)) == 1


def test_TC_UC008_08_member_at_5_loans(s, fx):
    assert s.circulation.start_borrow(fx.m2.card_id)["eligibility"].reason == "elig.loan_limit"


def test_TC_UC008_09_copy_already_borrowed(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.check_copy(fx.m1.member_id, "T1-C4")
    assert e.value.code == "copy.not_available" and e.value.params["status"] == "Borrowed"


def test_TC_UC008_10_copy_lost_or_withdrawn(s, fx):
    s.catalog.withdraw_copy(fx.lib_actor, fx.c["T1-C1"].copy_id)
    s.circulation.declare_lost(fx.lib_actor, "T1-C2")
    for bc, st in (("T1-C1", "Withdrawn"), ("T1-C2", "Lost")):
        with pytest.raises(BusinessError) as e:
            s.circulation.check_copy(fx.m1.member_id, bc)
        assert e.value.params["status"] == st


def test_TC_UC008_11_copy_reserved_for_another_member(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C3")
    assert e.value.code == "copy.reserved_other" and copy_status(s, "T1-C3") == "Reserved"


def test_TC_UC008_12_database_error_rolls_back(s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.loans, "add", boom)
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")
    assert e.value.code == "error.database"
    assert copy_status(s, "T1-C1") == "Available"                         # NFR-06
    assert s.repos.members.count_active_loans(fx.m1.member_id) == 0


def test_TC_UC008_13_two_librarians_borrow_same_copy(s, fx):
    results = []

    def borrow(member_id):
        try:
            s.circulation.confirm_borrow(fx.lib_actor, member_id, "T1-C1")
            results.append("ok")
        except BusinessError as e:
            results.append(e.code)
        finally:
            s.db.close()
    threads = [threading.Thread(target=borrow, args=(m.member_id,)) for m in (fx.m1, fx.m5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["copy.not_available", "ok"]
    assert count(s, "SELECT COUNT(*) FROM loan WHERE copy_id = ?", (fx.c["T1-C1"].copy_id,)) == 1
