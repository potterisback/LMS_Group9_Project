"""Use cases that the report lists but does not specify in full (6.2.1): UC002-UC005, UC007,
UC012, UC016-UC020. One test per main flow and the main refusal, written against the
implemented behaviour. IDs use the form TC-UCxxx-Ix (I = implementation test)."""
from datetime import timedelta

import pytest

from conftest import TODAY, copy_status, count, login
from lms.common.errors import BusinessError


# ---------------------------------------------------------------- UC002 View Book Details
def test_TC_UC002_I1_title_details_with_copies(client, fx):
    html = client.get(f"/titles/{fx.t1.title_id}").get_data(as_text=True)
    assert "Systems Analysis and Design" in html and "9780470074794" in html and "T1-C1" in html


def test_TC_UC002_I2_unknown_title(client, fx):
    assert client.get("/titles/9999").status_code == 404


# ---------------------------------------------------------------- UC003 Manage Titles
def test_TC_UC003_I1_add_update_title(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    r = client.post("/staff/titles/new", data={"name": "Clean Code", "isbn": "9780132350884",
                                               "authors": "Robert C. Martin", "year": "2008"})
    title_id = int(r.headers["Location"].rsplit("/", 1)[1])
    client.post(f"/staff/titles/{title_id}", data={"action": "update", "name": "Clean Code (2nd)",
                                                   "isbn": "9780132350884", "year": "2008"})
    assert s.repos.titles.find(title_id).name == "Clean Code (2nd)"
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action IN ('TITLE_ADDED','TITLE_UPDATED')") == 2


def test_TC_UC003_I2_invalid_title_refused(s, fx):
    for data, code in (({"name": ""}, "title.name_required"), ({"name": "X", "isbn": "123"}, "search.invalid_isbn"),
                       ({"name": "X", "year": "99"}, "title.bad_year")):
        with pytest.raises(BusinessError) as e:
            s.catalog.add_title(fx.lib_actor, data)
        assert e.value.code == code


def test_TC_UC003_I3_title_with_copies_cannot_be_deleted(s, fx):
    with pytest.raises(BusinessError) as e:
        s.catalog.delete_title(fx.lib_actor, fx.t1.title_id)
    assert e.value.code == "title.has_copies"


# ---------------------------------------------------------------- UC004 Manage Copies
def test_TC_UC004_I1_add_withdraw_restore_copy(s, fx):
    c = s.catalog.add_copy(fx.lib_actor, fx.t3.title_id, "T3-C2", "Shelf A3")
    assert copy_status(s, "T3-C2") == "Available"
    s.catalog.withdraw_copy(fx.lib_actor, c.copy_id)
    assert copy_status(s, "T3-C2") == "Withdrawn"
    s.catalog.restore_copy(fx.lib_actor, c.copy_id)
    assert copy_status(s, "T3-C2") == "Available"
    with pytest.raises(BusinessError) as e:
        s.catalog.add_copy(fx.lib_actor, fx.t3.title_id, "T3-C2")
    assert e.value.code == "copy.barcode_taken"


def test_TC_UC004_I2_borrowed_copy_cannot_be_withdrawn(s, fx):
    with pytest.raises(BusinessError) as e:
        s.catalog.withdraw_copy(fx.lib_actor, fx.c["T2-C3"].copy_id)
    assert e.value.code == "copy.not_on_shelf"


def test_TC_UC004_I3_lost_copy_closes_loan_with_fee(s, fx):
    s.circulation.declare_lost(fx.lib_actor, "T2-C3")
    assert copy_status(s, "T2-C3") == "Lost"
    reasons = {f.reason: f.amount for f in s.repos.fines.unpaid_for_member(fx.m4.member_id)}
    assert reasons.get("Lost") == 150000                                     # BR8 lost-copy fee


# ---------------------------------------------------------------- UC005 Login
def test_TC_UC005_I1_reader_and_staff_login(client, fx):
    r = login(client, "m1@lms.test", "Reader@123")
    assert r.status_code == 302
    assert client.get("/my/loans").status_code == 200
    client.get("/logout")
    assert login(client, "lib@lms.test", "Librarian@123").headers["Location"].endswith("/staff/")


def test_TC_UC005_I2_wrong_password_and_disabled_account(client, s, fx):
    assert "Wrong email or password" in login(client, "m1@lms.test", "nope").get_data(as_text=True) or \
        "Wrong email or password" in client.get("/login").get_data(as_text=True)
    s.accounts.set_status(fx.admin_actor, fx.librarian.staff_id, "Disabled")
    with pytest.raises(BusinessError) as e:
        s.auth.authenticate("lib@lms.test", "Librarian@123")
    assert e.value.code == "auth.disabled"


# ---------------------------------------------------------------- UC007 Manage Member Account
def test_TC_UC007_I1_update_suspend_reactivate(client, s, fx):
    login(client, "lib@lms.test", "Librarian@123")
    client.post(f"/staff/members/{fx.m1.member_id}", data={
        "action": "update", "full_name": "Nguyễn Văn An", "type": "Lecturer", "email": "an.new@lms.test",
        "faculty": "SoICT", "phone": "0987654321"})
    m = s.repos.members.find(fx.m1.member_id)
    assert (m.type, m.email) == ("Lecturer", "an.new@lms.test")
    client.post(f"/staff/members/{fx.m1.member_id}", data={"action": "suspend"})
    assert s.circulation.check_eligibility(s.repos.members.find(fx.m1.member_id)).reason == "elig.suspended"
    client.post(f"/staff/members/{fx.m1.member_id}", data={"action": "reactivate"})
    assert s.circulation.check_eligibility(s.repos.members.find(fx.m1.member_id)).ok


def test_TC_UC007_I2_duplicate_email_refused(s, fx):
    with pytest.raises(BusinessError) as e:
        s.members.update_contact(fx.lib_actor, fx.m1.member_id, {
            "full_name": "Nguyễn Văn An", "type": "Student", "email": "m2@lms.test"})
    assert e.value.code in ("member.duplicate", "form.fields")


def test_TC_UC007_I3_new_pin_and_card_page(client, s, fx):
    s.members.set_pin(fx.lib_actor, fx.m1.member_id, "5678")
    assert s.members.kiosk_authenticate("CARD1", "5678").ok
    login(client, "lib@lms.test", "Librarian@123")
    assert "CARD1" in client.get(f"/staff/members/{fx.m1.member_id}/card").get_data(as_text=True)


# ---------------------------------------------------------------- UC012 View Loan History
def test_TC_UC012_I1_reader_sees_own_loans_and_history(client, fx):
    login(client, "m4@lms.test", "Reader@123")
    html = client.get("/my/loans").get_data(as_text=True)
    assert "Object-Oriented Analysis and Design" in html                     # active loan
    assert "Systems Analysis and Design" in html                             # returned loan in history


# ---------------------------------------------------------------- UC016 View Payment History
def test_TC_UC016_I1_payment_history_and_receipt(client, s, fx):
    r = s.finance.record_cash(fx.lib_actor, fx.m4.member_id, [fx.fine_6000.fine_id], 6000)
    login(client, "m4@lms.test", "Reader@123")
    assert "6,000 VND" in client.get("/my/payments").get_data(as_text=True)
    assert "Receipt" in client.get(f"/my/payments/{r.payment.payment_id}").get_data(as_text=True)


# ---------------------------------------------------------------- UC017 Manage Librarian Accounts
def test_TC_UC017_I1_create_and_disable_librarian(client, s, fx):
    login(client, "admin@lms.test", "Admin@12345")
    client.post("/admin/accounts", data={"action": "create", "full_name": "Thủ Thư Hai",
                                         "email": "lib2@lms.test", "role": "Librarian", "password": "Secret@123"})
    new = s.repos.staff.find_by_email("lib2@lms.test")
    assert new and new.role == "Librarian"
    assert s.auth.authenticate("lib2@lms.test", "Secret@123").role == "Librarian"
    client.post("/admin/accounts", data={"action": "disable", "staff_id": new.staff_id})
    assert s.repos.staff.find(new.staff_id).status == "Disabled"


def test_TC_UC017_I2_last_administrator_is_protected(s, fx):
    with pytest.raises(BusinessError) as e:
        s.accounts.set_status(fx.admin_actor, fx.admin.staff_id, "Disabled")
    assert e.value.code == "account.last_admin"
    with pytest.raises(BusinessError):
        s.accounts.create(fx.admin_actor, "X", "m1@lms.test", "Librarian", "Secret@123")


# ---------------------------------------------------------------- UC018 Configure Lending Rules
def test_TC_UC018_I1_change_rules_through_the_page(client, s, fx):
    login(client, "admin@lms.test", "Admin@12345")
    client.post("/admin/settings", data={"loan_period_days": "21"})
    assert s.rules.loan_period_days == 21
    loan = s.circulation.confirm_borrow(fx.lib_actor, fx.m1.member_id, "T1-C1")
    assert str(loan["due_date"]).startswith(str(TODAY + timedelta(days=21)))


def test_TC_UC018_I2_invalid_value_refused(s, fx):
    with pytest.raises(BusinessError) as e:
        s.settings.update(fx.admin_actor, {"loan_limit": "0"})
    assert e.value.code == "settings.invalid" and s.rules.loan_limit == 5


# ---------------------------------------------------------------- UC019 Generate Reports
def test_TC_UC019_I1_overdue_report_and_csv(client, s, fx):
    s.clock.fix_at(TODAY + timedelta(days=10))                               # fixture loans due 15/10
    assert len(s.reports.overdue()) == 6
    login(client, "lib@lms.test", "Librarian@123")
    r = client.get("/staff/reports/overdue.csv")
    body = r.get_data(as_text=True)
    assert r.mimetype == "text/csv" and body.startswith("﻿") and "Trần Thị Bích" not in body
    assert "Trần Thị Bích" in client.get("/staff/reports/overdue.csv?personal=1").get_data(as_text=True)


def test_TC_UC019_I2_popular_titles_and_anonymous_activity(s, fx):
    since, until = s.reports.period()
    assert s.reports.popular(since, until)[0]["loans"] >= 1
    assert all(r["full_name"].startswith("Member #") for r in s.reports.member_activity(since, until))


# ---------------------------------------------------------------- UC020 Verify Borrowing Eligibility
@pytest.mark.parametrize("member, reason", [("m1", None), ("m2", "elig.loan_limit"),
                                            ("m3", "elig.suspended"), ("m4", "elig.unpaid_fines")])
def test_TC_UC020_I1_eligibility_rules(s, fx, member, reason):
    e = s.circulation.check_eligibility(s.repos.members.find(getattr(fx, member).member_id))
    assert e.ok == (reason is None) and (reason is None or e.reason == reason)
