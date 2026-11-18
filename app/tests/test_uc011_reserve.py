"""UC011 Reserve Book (TC-UC011-01..07)."""
from datetime import date

import pytest

from conftest import boom, login
from lms.common.errors import BusinessError


def test_TC_UC011_01_reserve_title_with_no_available_copy(client, s, fx):
    login(client, "m1@lms.test", "Reader@123")
    assert "position in the queue: 2" in client.get(f"/titles/{fx.t2.title_id}/reserve").get_data(as_text=True)
    html = client.post(f"/titles/{fx.t2.title_id}/reserve", data={"action": "confirm"},
                       follow_redirects=True).get_data(as_text=True)
    assert "Reservation recorded" in html and "notified by email" in html
    assert s.repos.reservations.open_for(fx.m1.member_id, fx.t2.title_id).status == "Waiting"


def test_TC_UC011_02_cancel_at_confirmation(client, s, fx):
    login(client, "m1@lms.test", "Reader@123")
    client.post(f"/titles/{fx.t2.title_id}/reserve", data={"action": "cancel"})
    assert s.repos.reservations.open_for(fx.m1.member_id, fx.t2.title_id) is None


def test_TC_UC011_03_title_has_available_copy(s, fx):
    with pytest.raises(BusinessError) as e:
        s.circulation.preview_reserve(fx.m1.member_id, fx.t1.title_id)
    assert e.value.code == "reserve.available"


@pytest.mark.parametrize("who,reason", [("m3", "elig.suspended"), ("m4", "elig.unpaid_fines"),
                                        ("m5", "elig.reservation_limit")])
def test_TC_UC011_04_not_eligible(s, fx, who, reason):
    m = getattr(fx, who)
    t4 = s.catalog.add_title(fx.lib_actor, {"name": "Clean Code"})
    s.catalog.add_copy(fx.lib_actor, t4.title_id, "T4-C1")
    s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T4-C1")   # all copies out
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_reserve(fx.actor(m), m.member_id, t4.title_id)
    assert e.value.code == reason
    assert s.repos.reservations.open_for(m.member_id, t4.title_id) is None


def test_TC_UC011_05_duplicate_loan_or_reservation(s, fx):
    with pytest.raises(BusinessError) as e:                                 # M4 has an active loan of T2
        s.circulation.confirm_reserve(fx.actor(fx.m4), fx.m4.member_id, fx.t2.title_id)
    assert e.value.code in ("elig.unpaid_fines", "reserve.duplicate")
    s.circulation.confirm_reserve(fx.actor(fx.m1), fx.m1.member_id, fx.t2.title_id)
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_reserve(fx.actor(fx.m1), fx.m1.member_id, fx.t2.title_id)
    assert e.value.code == "reserve.duplicate"


def test_TC_UC011_06_database_error(s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.reservations, "add", boom)
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_reserve(fx.actor(fx.m1), fx.m1.member_id, fx.t2.title_id)
    assert e.value.code == "error.database"
    assert s.repos.reservations.open_for(fx.m1.member_id, fx.t2.title_id) is None


def test_TC_UC011_07_queue_order(s, fx):
    # M5 is already first for T2; M1 then a new member M6 queue behind (M4 is blocked by fines)
    _, p1 = s.circulation.confirm_reserve(fx.actor(fx.m1), fx.m1.member_id, fx.t2.title_id)
    with s.db.transaction():
        s.db.execute("UPDATE fine SET status='Paid' WHERE member_id=?", (fx.m4.member_id,))
    s.circulation.confirm_return(fx.lib_actor, "T2-C3")                     # M4 returns: copy -> M5
    assert s.repos.reservations.find(fx.res_t2.reservation_id).status == "Ready"
    _, p2 = s.circulation.confirm_reserve(fx.actor(fx.m4), fx.m4.member_id, fx.t2.title_id)
    assert (p1, p2) == (2, 3)
    s.circulation.confirm_return(fx.lib_actor, "T2-C1")                     # next copy -> M1 (first Waiting)
    assert s.repos.reservations.open_for(fx.m1.member_id, fx.t2.title_id).status == "Ready"
    assert s.repos.reservations.open_for(fx.m4.member_id, fx.t2.title_id).status == "Waiting"


def test_BR7_hold_expires_and_passes_to_next(s, fx):
    s.clock.fix_at(date(2026, 10, 11))                                      # M5's hold on T1-C3 ended 10/10
    assert s.circulation.expire_holds() == 1
    assert s.repos.reservations.find(fx.res_t1.reservation_id).status == "Expired"
    assert s.repos.copies.find_by_barcode("T1-C3").status == "Available"
