"""UC006 Register Member (TC-UC006-01..07) and activation (UC005 support)."""
import pytest

from conftest import boom, login
from lms.common.errors import BusinessError
from lms.member.service import FieldErrors

DATA = {"full_name": "Võ Thị Hoa", "university_id": "20200123", "type": "Student",
        "faculty": "SoICT", "email": "hoa.vt@sis.hust.edu.vn", "phone": "0987654321"}


def test_TC_UC006_01_register_a_student(s, fx):
    reg = s.members.register(fx.lib_actor, DATA)
    m = s.repos.members.find(reg.member.member_id)
    assert m.status == "Active" and m.card_id.startswith("LIB") and reg.email_sent
    assert s.mail.to(DATA["email"]) and "/activate/" in s.mail.to(DATA["email"])[0].body


def test_TC_UC006_02_issue_card_later(client, s, fx):
    reg = s.members.register(fx.lib_actor, DATA)
    login(client, "lib@lms.test", "Librarian@123")
    r = client.get(f"/staff/members/{reg.member.member_id}/card")
    assert r.status_code == 200 and reg.member.card_id in r.get_data(as_text=True)


def test_TC_UC006_03_email_cannot_be_sent(s, fx):
    s.mail.fail = True
    reg = s.members.register(fx.lib_actor, DATA)
    assert not reg.email_sent and s.repos.members.find(reg.member.member_id) is not None


def test_TC_UC006_04_missing_required_field(s, fx):
    with pytest.raises(FieldErrors) as e:
        s.members.register(fx.lib_actor, {**DATA, "full_name": "", "phone": "abc"})
    assert set(e.value.fields) == {"full_name", "phone"}
    assert s.repos.members.find_by_university_id("20200123") is None


def test_TC_UC006_05_duplicate_university_id(s, fx):
    first = s.members.register(fx.lib_actor, DATA)
    with pytest.raises(BusinessError) as e:
        s.members.register(fx.lib_actor, {**DATA, "email": "other@x.vn"})
    assert e.value.code == "member.duplicate" and e.value.params["member_id"] == first.member.member_id


def test_TC_UC006_06_database_error(s, fx, monkeypatch):
    monkeypatch.setattr(s.repos.members, "add", boom)
    with pytest.raises(Exception):
        s.members.register(fx.lib_actor, DATA)
    assert s.repos.members.find_by_university_id("20200123") is None and not s.mail.messages


def test_TC_UC006_07_reader_cannot_register_others(client, s, fx):
    login(client, "m1@lms.test", "Reader@123")
    assert client.get("/staff/members/new").status_code == 403
    assert s.audit.recent(5, "ACCESS_DENIED")


def test_activation_sets_password_and_pin(client, s, fx):
    reg = s.members.register(fx.lib_actor, DATA)
    token = reg.activation_link.rsplit("/", 1)[1]
    r = client.post(f"/activate/{token}", data={"password": "Secret@123", "password2": "Secret@123", "pin": "4321"})
    assert r.status_code == 302
    assert login(client, DATA["email"], "Secret@123").headers["Location"].endswith("/my/loans")
