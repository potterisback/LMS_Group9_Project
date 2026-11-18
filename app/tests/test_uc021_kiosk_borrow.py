"""UC021 Self-Service Borrow at the kiosk (TC-UC021-01..12), driven through the kiosk pages."""
from datetime import timedelta

from conftest import TODAY, boom, copy_status, count

CONFIRM_FORM = 'action="/kiosk/borrow/confirm"'


def start(client, card, pin="1234"):
    client.get("/kiosk/borrow")
    client.post("/kiosk/borrow", data={"card": card})
    return client.post("/kiosk/borrow/pin", data={"pin": pin}, follow_redirects=True)


def scan(client, barcode):
    return client.post("/kiosk/borrow/scan", data={"barcode": barcode}).get_data(as_text=True)


def borrow(client, barcode):
    scan(client, barcode)
    return client.post("/kiosk/borrow/confirm", follow_redirects=True).get_data(as_text=True)


def loans_of(s, m):
    return s.repos.members.count_active_loans(m.member_id)


def test_TC_UC021_01_basic_kiosk_borrow(client, s, fx):
    assert "Hello, Nguyễn Văn An" in start(client, "CARD1").get_data(as_text=True)
    html = scan(client, "T1-C1")
    assert CONFIRM_FORM in html and "22/10/2026" in html                     # due +14 days
    borrow_html = client.post("/kiosk/borrow/confirm", follow_redirects=True).get_data(as_text=True)
    assert "Loan recorded" in borrow_html
    slip = client.post("/kiosk/borrow/finish", data={"receipt": "print"}).get_data(as_text=True)
    assert "Loan slip" in slip and "Systems Analysis and Design" in slip
    loan = s.db.one("SELECT * FROM loan WHERE member_id=?", (fx.m1.member_id,))
    assert loan["channel"] == "Kiosk" and loan["due_date"] == "2026-10-22"
    with client.session_transaction() as sess:
        assert "kiosk" not in sess                                             # session closed


def test_TC_UC021_02_borrow_a_second_copy(client, s, fx):
    start(client, "CARD1")
    borrow(client, "T1-C1")
    html = borrow(client, "T1-C2")
    assert html.count("✔ Systems Analysis and Design") == 2 and loans_of(s, fx.m1) == 2


def test_TC_UC021_03_copy_reserved_for_this_reader(client, s, fx):
    # Fixture: T1-C3 is held (Ready) for M5, so M5 plays the reader of the report's scenario.
    start(client, "CARD5")
    borrow(client, "T1-C3")
    assert s.repos.reservations.find(fx.res_t1.reservation_id).status == "Fulfilled"
    assert copy_status(s, "T1-C3") == "Borrowed"


def test_TC_UC021_04_email_slip(client, s, fx):
    start(client, "CARD1")
    borrow(client, "T1-C1")
    html = client.post("/kiosk/borrow/finish", data={"receipt": "email"}).get_data(as_text=True)
    assert "sent to your email" in html
    assert any("Systems Analysis and Design" in m.body for m in s.mail.to(fx.m1.email))


def test_TC_UC021_05_three_wrong_pins_lock_the_kiosk(client, s, fx):
    client.get("/kiosk/borrow")
    client.post("/kiosk/borrow", data={"card": "CARD1"})
    assert "2 attempt(s) left" in client.post("/kiosk/borrow/pin", data={"pin": "0000"},
                                               follow_redirects=True).get_data(as_text=True)
    client.post("/kiosk/borrow/pin", data={"pin": "0000"})
    html = client.post("/kiosk/borrow/pin", data={"pin": "0000"}, follow_redirects=True).get_data(as_text=True)
    assert "locked" in html and "librarian" in html
    assert s.repos.members.find(fx.m1.member_id).kiosk_locked
    assert "locked" in start(client, "CARD1", "1234").get_data(as_text=True)   # correct PIN still refused
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action='KIOSK_LOCKED'") == 1
    s.members.unlock_kiosk(fx.lib_actor, fx.m1.member_id)                       # Librarian unlocks
    assert "Hello" in start(client, "CARD1").get_data(as_text=True)


def test_TC_UC021_06_counter_reset_after_correct_pin(client, s, fx):
    client.get("/kiosk/borrow")
    client.post("/kiosk/borrow", data={"card": "CARD1"})
    client.post("/kiosk/borrow/pin", data={"pin": "0000"})
    client.post("/kiosk/borrow/pin", data={"pin": "9999"})
    assert "Hello" in client.post("/kiosk/borrow/pin", data={"pin": "1234"},
                                  follow_redirects=True).get_data(as_text=True)
    assert s.repos.members.find(fx.m1.member_id).failed_pin_count == 0


def test_TC_UC021_07_unknown_or_suspended_card(client, fx):
    assert "could not be read" in start(client, "NOPE").get_data(as_text=True)
    assert "see a librarian" in start(client, "CARD3").get_data(as_text=True)  # M3 suspended
    with client.session_transaction() as sess:
        assert "kiosk" not in sess


def test_TC_UC021_08_not_eligible(client, s, fx):
    html = start(client, "CARD4").get_data(as_text=True)                       # M4 unpaid fines
    assert "unpaid fines" in html and "pay your fines online" in html
    html = start(client, "CARD2").get_data(as_text=True)                       # M2 five loans
    assert "loan limit" in html
    assert loans_of(s, fx.m4) == 1 and loans_of(s, fx.m2) == 5


def test_TC_UC021_09_unreadable_barcode(client, fx):
    start(client, "CARD1")
    html = scan(client, "???")
    assert "Barcode not recognized" in html and CONFIRM_FORM not in html


def test_TC_UC021_10_copy_not_available_or_held_for_another(client, s, fx):
    start(client, "CARD1")
    html = scan(client, "T2-C3")
    assert "cannot be lent" in html and CONFIRM_FORM not in html
    html = scan(client, "T1-C3")                                               # held for M5
    assert "held for another reader" in html and CONFIRM_FORM not in html
    assert "Scan the book barcode" in html                                     # back at the scan step


def test_TC_UC021_11_inactivity_discards_unconfirmed_loan(client, s, fx):
    start(client, "CARD1")
    borrow(client, "T1-C1")
    scan(client, "T1-C2")                                                      # not confirmed
    s.clock.advance(timedelta(seconds=61))
    html = client.post("/kiosk/borrow/confirm", follow_redirects=True).get_data(as_text=True)
    assert "without activity" in html
    assert copy_status(s, "T1-C1") == "Borrowed" and copy_status(s, "T1-C2") == "Available"
    assert loans_of(s, fx.m1) == 1


def test_TC_UC021_12_database_error(client, s, fx, monkeypatch):
    start(client, "CARD1")
    scan(client, "T1-C1")
    monkeypatch.setattr(s.repos.loans, "add", boom)
    html = client.post("/kiosk/borrow/confirm", follow_redirects=True).get_data(as_text=True)
    assert "Nothing was saved" in html
    assert loans_of(s, fx.m1) == 0 and copy_status(s, "T1-C1") == "Available"
