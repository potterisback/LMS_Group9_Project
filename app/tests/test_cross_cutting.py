"""Cross-cutting checks TC-Cross-01..04 plus the automatable parts of 6.1.4
(NFR-07, NFR-09, NFR-10, NFR-11, NFR-12, NFR-13, NFR-14, NFR-17, NFR-20, NFR-23)."""
from datetime import timedelta

import pytest

from conftest import count, login
from lms.common.errors import BusinessError
from lms.integration.payment import SUCCESS


def test_TC_Cross_01_login_lock_after_five_wrong_passwords(client, s, fx):
    for _ in range(5):
        login(client, "lib@lms.test", "wrong-password")
    html = login(client, "lib@lms.test", "Librarian@123")
    assert "locked for 15 minutes" in client.get("/login").get_data(as_text=True) or \
        "locked" in html.get_data(as_text=True)
    with pytest.raises(BusinessError) as e:
        s.auth.authenticate("lib@lms.test", "Librarian@123")
    assert e.value.code == "auth.locked"
    s.clock.advance(timedelta(minutes=16))
    assert s.auth.authenticate("lib@lms.test", "Librarian@123").role == "Librarian"
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action='LOGIN_LOCKED'") == 1


def test_NFR_09_only_salted_hashes_are_stored(s, fx):
    for table, col in (("member", "password_hash"), ("member", "pin_hash"), ("staff_account", "password_hash")):
        for (h,) in s.db.query(f"SELECT {col} FROM {table} WHERE {col} IS NOT NULL"):
            assert h.startswith(("scrypt:", "pbkdf2:")) and "Reader@123" not in h and "1234" != h


def test_TC_Cross_02_role_checks_are_enforced_and_logged(client, s, fx):
    login(client, "m1@lms.test", "Reader@123")
    for url in ("/staff/", "/staff/borrow", "/staff/cash", "/admin/settings", "/admin/accounts"):
        assert client.get(url).status_code == 403
    client.get("/logout")
    login(client, "lib@lms.test", "Librarian@123")
    assert client.get("/staff/borrow").status_code == 200
    assert client.get("/admin/settings").status_code == 403
    client.get("/logout")
    login(client, "admin@lms.test", "Admin@12345")
    assert client.get("/admin/settings").status_code == 200
    assert client.get("/staff/borrow").status_code == 200                     # Administrator ⊇ Librarian
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action='ACCESS_DENIED'") == 6


def test_anonymous_user_is_sent_to_login(client, fx):
    r = client.get("/staff/borrow")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.get("/search?q=design").status_code == 200                 # search needs no login
    assert client.get("/kiosk/").status_code == 200


def test_TC_Cross_03_web_session_expires_after_30_minutes(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    assert client.get("/staff/").status_code == 200
    s.clock.advance(timedelta(minutes=29))
    assert client.get("/staff/").status_code == 200                           # activity renews it
    s.clock.advance(timedelta(minutes=31))
    r = client.get("/staff/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert "30 minutes" in client.get("/login").get_data(as_text=True)


def test_TC_Cross_03_kiosk_session_expires_after_60_seconds(client, s, fx):
    client.get("/kiosk/borrow")
    client.post("/kiosk/borrow", data={"card": "CARD1"})
    client.post("/kiosk/borrow/pin", data={"pin": "1234"})
    s.clock.advance(timedelta(seconds=61))
    r = client.get("/kiosk/borrow/scan", follow_redirects=True)
    assert "without activity" in r.get_data(as_text=True)


def test_TC_Cross_04_audit_log_one_entry_per_action(s, fx):
    s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")
    s.circulation.confirm_return(fx.lib_actor, "T1-C1")
    s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
    s.settings.update(fx.admin_actor, {"fine_rate_vnd_per_day": "3000"})
    rows = {r["action"]: r for r in s.db.query("SELECT * FROM audit_log")}
    for action, user in (("LOAN_CREATED", fx.librarian.staff_id), ("LOAN_RETURNED", fx.librarian.staff_id),
                         ("PAYMENT_CASH", fx.librarian.staff_id), ("SETTINGS_CHANGED", fx.admin.staff_id)):
        assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action=?", (action,)) == 1
        assert rows[action]["user_id"] == user and rows[action]["created_at"].startswith("2026-10-08")


def test_NFR_07_replayed_gateway_result_counts_once(s, fx):
    p, _ = s.finance.start_online_payment(fx.actor(fx.m4), fx.m4.member_id,
                                          [fx.fine_6000.fine_id], "http://localhost/payments/return")
    result = s.gateway.result(p.gateway_reference, SUCCESS)
    for _ in range(5):
        s.finance.handle_gateway_result(result)
    assert count(s, "SELECT COUNT(*) FROM fine WHERE status='Paid'") == 1
    assert count(s, "SELECT COUNT(*) FROM payment WHERE status='Successful'") == 1


def test_NFR_12_no_card_data_reaches_the_library(client, s, fx):
    login(client, "m4@lms.test", "Reader@123")
    r = client.post("/my/fines/pay", data={"fine_id": [fx.fine_6000.fine_id]})
    assert r.headers["Location"].startswith("/mock-gateway/")                 # card entered at the gateway
    cols = {c["name"] for c in s.db.query("PRAGMA table_info(payment)")}
    assert not cols & {"card_number", "pan", "cvv", "card"}


def test_NFR_14_member_cannot_open_another_members_data(client, s, fx):
    r = s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
    loan = s.repos.loans.active_for_copy(fx.c["T2-C3"].copy_id)
    login(client, "m1@lms.test", "Reader@123")
    assert client.get(f"/my/payments/{r.payment.payment_id}").status_code == 404
    html = client.get(f"/my/loans/{loan.loan_id}/renew", follow_redirects=True).get_data(as_text=True)
    assert "Phạm Thị Dung" not in html and s.repos.loans.find(loan.loan_id).renew_count == 0
    with pytest.raises(BusinessError):
        s.circulation.cancel_reservation(fx.actor(fx.m1), fx.m1.member_id, fx.res_t2.reservation_id)


def test_NFR_17_language_switch_and_vietnamese_names(client, fx):
    login(client, "m1@lms.test", "Reader@123")
    client.get("/lang/vi")
    html = client.get("/my/loans").get_data(as_text=True)
    assert "Nguyễn Văn An" in html and 'lang="vi"' in html
    client.get("/lang/en")
    assert 'lang="en"' in client.get("/my/loans").get_data(as_text=True)


def test_NFR_20_rule_change_applies_without_redeploy(s, fx):
    s.settings.update(fx.admin_actor, {"loan_limit": "1"})
    s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")
    with pytest.raises(BusinessError) as e:
        s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C2")
    assert e.value.code == "elig.loan_limit"


def test_NFR_23_local_formats(client, s, fx):
    r = s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id, fx.fine_30000.fine_id], 40000)
    login(client, "lib@lms.test", "Librarian@123")
    html = client.get(f"/staff/payments/{r.payment.payment_id}").get_data(as_text=True)
    assert "36,000 VND" in html and "08/10/2026" in html and ".00" not in html
    assert s.clock.now().utcoffset() == timedelta(hours=7)                    # Asia/Ho_Chi_Minh


def test_csrf_token_is_required_when_enabled(app, client, fx):
    app.config["CSRF_DISABLED"] = False
    assert client.post("/login", data={"email": "x", "password": "y"}).status_code == 400
    client.get("/login")
    with client.session_transaction() as sess:
        token = sess["csrf"]
    assert client.post("/login", data={"email": "lib@lms.test", "password": "Librarian@123",
                                       "_csrf": token}).status_code == 302


def test_security_headers_and_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json()["status"] == "UP"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors" in r.headers.get("Content-Security-Policy", "") or r.headers.get("X-Frame-Options")
