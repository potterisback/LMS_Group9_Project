"""UC010 Renew Loan (TC-UC010-01..09)."""
from datetime import date, timedelta

import pytest

from conftest import login
from lms.common.errors import BusinessError
from lms.finance.domain import Fine


@pytest.fixture
def m1_loan(s, fx):
    return s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")["loan_id"]


def test_TC_UC010_01_renew_eligible_loan(client, s, fx, m1_loan):
    login(client, "m1@lms.test", "Reader@123")
    assert "05/11/2026" in client.get(f"/my/loans/{m1_loan}/renew").get_data(as_text=True)
    client.post(f"/my/loans/{m1_loan}/renew", data={"action": "confirm"})
    loan = s.repos.loans.find(m1_loan)
    assert loan.due_date == date(2026, 11, 5) and loan.renew_count == 1


def test_TC_UC010_02_cancel_at_prompt(client, s, fx, m1_loan):
    login(client, "m1@lms.test", "Reader@123")
    client.post(f"/my/loans/{m1_loan}/renew", data={"action": "cancel"})
    assert s.repos.loans.find(m1_loan).renew_count == 0


def test_TC_UC010_03_already_renewed(s, fx, m1_loan):
    s.circulation.confirm_renew(fx.actor(fx.m1), fx.m1.member_id, m1_loan)
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_renew(fx.m1.member_id, m1_loan)
    assert e.value.code == "renew.already"


def test_TC_UC010_04_overdue_loan(s, fx, m1_loan):
    s.clock.fix_at(date(2026, 10, 23))
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_renew(fx.actor(fx.m1), fx.m1.member_id, m1_loan)
    assert e.value.code == "renew.overdue" and s.repos.loans.find(m1_loan).due_date == date(2026, 10, 22)


def test_TC_UC010_05_another_reader_waiting(s, fx):
    loan = s.repos.loans.active_for_copy(fx.c["T2-C1"].copy_id)            # M2's loan, M5 waits for T2
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_renew(fx.m2.member_id, loan.loan_id)
    assert e.value.code == "renew.reserved"


def test_TC_UC010_06_suspended_or_unpaid_fines(client, s, fx):
    loan4 = s.repos.loans.active_for_copy(fx.c["T2-C3"].copy_id)            # M4 has unpaid fines
    # T2 has a waiting reader: cancel it so that only the fines rule applies
    with s.db.transaction():
        s.db.execute("UPDATE reservation SET status='Cancelled' WHERE title_id=?", (fx.t2.title_id,))
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_renew(fx.m4.member_id, loan4.loan_id)
    assert e.value.code == "elig.unpaid_fines"
    login(client, "m4@lms.test", "Reader@123")
    client.get(f"/my/loans/{loan4.loan_id}/renew")
    assert "/my/fines" in client.get("/my/loans").get_data(as_text=True)    # link to online payment
    with s.db.transaction():
        s.db.execute("UPDATE member SET status='Suspended' WHERE member_id=?", (fx.m4.member_id,))
        s.db.execute("UPDATE fine SET status='Paid'")
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_renew(fx.m4.member_id, loan4.loan_id)
    assert e.value.code == "elig.suspended"


def test_TC_UC010_07_not_this_readers_loan(client, s, fx):
    other = s.repos.loans.active_for_copy(fx.c["T1-C4"].copy_id)            # M2's loan
    login(client, "m1@lms.test", "Reader@123")
    r = client.post(f"/my/loans/{other.loan_id}/renew", data={"action": "confirm"}, follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "Loan not found" in html and "Systems Analysis" not in html.split("Loan not found")[0][-300:]
    assert s.repos.loans.find(other.loan_id).renew_count == 0


def test_TC_UC010_08_already_returned_loan(s, fx, m1_loan):
    s.circulation.confirm_return(fx.lib_actor, "T1-C1")
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_renew(fx.m1.member_id, m1_loan)
    assert e.value.code == "loan.not_found"


def test_TC_UC010_09_reservation_placed_after_prompt(s, fx, m1_loan):
    s.circulation.preview_renew(fx.m1.member_id, m1_loan)                  # prompt shown
    # M5 collects the copy held for her, then places a new Waiting reservation for T1
    # before M1 confirms (simulated with a direct insert by the other session)
    s.circulation.confirm_borrow(fx.lib_actor, fx.m5.member_id, "T1-C3")
    with s.db.transaction():
        s.db.execute("INSERT INTO reservation (member_id, title_id, created_at, status) VALUES (?,?,?, 'Waiting')",
                     (fx.m5.member_id, fx.t1.title_id, s.clock.now().isoformat()))
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_renew(fx.actor(fx.m1), fx.m1.member_id, m1_loan)
    assert e.value.code == "renew.reserved" and s.repos.loans.find(m1_loan).renew_count == 0
