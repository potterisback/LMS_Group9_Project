"""UC014 Pay Fine Online with the mock gateway (TC-UC014-01..09)."""
import sqlite3
from urllib.parse import parse_qs, urlparse

import pytest

from conftest import count, login
from lms.common.errors import BusinessError
from lms.integration.payment import CANCELLED, DECLINED, PENDING, SUCCESS, GatewayResult


def start(s, fx, fine_ids):
    return s.finance.start_online_payment(fx.actor(fx.m4), fx.m4.member_id, fine_ids, "http://localhost/payments/return")


def unpaid(s, fx):
    return [f.fine_id for f in s.repos.fines.unpaid_for_member(fx.m4.member_id)]


def test_TC_UC014_01_pay_all_fines_through_the_web(client, s, fx):
    login(client, "m4@lms.test", "Reader@123")
    html = client.get("/my/fines").get_data(as_text=True)
    assert "36,000 VND" in html
    r = client.post("/my/fines/pay", data={"fine_id": [fx.fine_6000.fine_id, fx.fine_30000.fine_id]})
    gw_url = r.headers["Location"]
    assert gw_url.startswith("/mock-gateway/pay")                              # NFR-12: card entered there
    ref = parse_qs(urlparse(gw_url).query)["ref"][0]
    assert s.repos.payments.find_by_reference(ref).status == "Pending"          # step 5
    back = client.post("/mock-gateway/pay", data={"ref": ref, "outcome": "success"}).headers["Location"]
    html = client.get(back).get_data(as_text=True)
    assert "Payment successful" in html
    assert unpaid(s, fx) == [] and s.repos.payments.find_by_reference(ref).status == "Successful"
    assert any("receipt" in m.subject.lower() for m in s.mail.to(fx.m4.email))
    assert s.circulation.check_eligibility(s.repos.members.find(fx.m4.member_id)).ok   # block lifted


def test_TC_UC014_02_pay_only_some_fines(s, fx):
    p, _ = start(s, fx, [fx.fine_6000.fine_id])
    s.finance.handle_gateway_result(s.gateway.result(p.gateway_reference, SUCCESS))
    assert p.amount == 6000 and unpaid(s, fx) == [fx.fine_30000.fine_id]
    assert s.circulation.check_eligibility(s.repos.members.find(fx.m4.member_id)).reason == "elig.unpaid_fines"


def test_TC_UC014_03_no_unpaid_fines(client, s, fx):
    login(client, "m1@lms.test", "Reader@123")
    assert "No fines to pay" in client.get("/my/fines").get_data(as_text=True)
    with pytest.raises(BusinessError) as e:
        s.finance.start_online_payment(fx.actor(fx.m1), fx.m1.member_id, [1], "x")
    assert e.value.code == "pay.no_fines"


def test_TC_UC014_04_cancel_at_gateway(s, fx):
    p, _ = start(s, fx, unpaid(s, fx))
    assert s.finance.handle_gateway_result(s.gateway.result(p.gateway_reference, CANCELLED)).status == "Cancelled"
    assert len(unpaid(s, fx)) == 2


def test_TC_UC014_05_declined_payment(client, s, fx):
    login(client, "m4@lms.test", "Reader@123")
    r = client.post("/my/fines/pay", data={"fine_id": unpaid(s, fx)})
    ref = parse_qs(urlparse(r.headers["Location"]).query)["ref"][0]
    back = client.post("/mock-gateway/pay", data={"ref": ref, "outcome": "decline"}).headers["Location"]
    html = client.get(back).get_data(as_text=True)
    assert "Payment failed" in html and "Try again" in html
    assert s.repos.payments.find_by_reference(ref).status == "Failed" and len(unpaid(s, fx)) == 2


def test_TC_UC014_06_gateway_timeout_then_status_check(client, s, fx):
    login(client, "m4@lms.test", "Reader@123")
    r = client.post("/my/fines/pay", data={"fine_id": unpaid(s, fx)})
    ref = parse_qs(urlparse(r.headers["Location"]).query)["ref"][0]
    back = client.post("/mock-gateway/pay", data={"ref": ref, "outcome": "timeout"}).headers["Location"]
    assert "Result not known yet" in client.get(back).get_data(as_text=True)
    assert s.repos.payments.find_by_reference(ref).status == "Pending" and len(unpaid(s, fx)) == 2
    assert s.run_jobs()["payments"] == 1                                       # later status check
    assert s.repos.payments.find_by_reference(ref).status == "Successful" and unpaid(s, fx) == []


def test_TC_UC014_07_tampered_result(s, fx):
    p, _ = start(s, fx, unpaid(s, fx))
    forged = GatewayResult(p.gateway_reference, p.amount - 1000, SUCCESS,
                           s.gateway.result(p.gateway_reference, SUCCESS).signature)
    assert s.finance.handle_gateway_result(forged).status == "Failed"
    wrong_sig = GatewayResult(p.gateway_reference, p.amount, SUCCESS, "00" * 32)
    p2, _ = start(s, fx, unpaid(s, fx))
    assert s.finance.handle_gateway_result(
        GatewayResult(p2.gateway_reference, p2.amount, SUCCESS, "00" * 32)).status == "Failed"
    assert len(unpaid(s, fx)) == 2 and len(s.finance.flagged()) == 2 and wrong_sig


def test_TC_UC014_08_same_result_delivered_twice(s, fx):
    p, _ = start(s, fx, unpaid(s, fx))
    result = s.gateway.result(p.gateway_reference, SUCCESS)
    s.finance.handle_gateway_result(result)
    s.finance.handle_gateway_result(result)                                    # replay
    assert count(s, "SELECT COUNT(*) FROM payment") == 1
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action='PAYMENT_SUCCESSFUL'") == 1


def test_TC_UC014_09_duplicate_gateway_reference(s, fx):
    p, _ = start(s, fx, [fx.fine_6000.fine_id])
    with pytest.raises(sqlite3.IntegrityError):
        with s.db.transaction():
            s.db.execute("INSERT INTO payment (member_id, method, amount, gateway_reference, status, created_at) "
                         "VALUES (?, 'Online', 6000, ?, 'Pending', '2026-10-08')", (fx.m4.member_id, p.gateway_reference))


def test_unknown_gateway_reference_is_flagged_and_refused(s, fx):
    with pytest.raises(BusinessError):
        s.finance.handle_gateway_result(GatewayResult("NO-SUCH-REF", 1000, SUCCESS, "00"))
    assert count(s, "SELECT COUNT(*) FROM audit_log WHERE action='PAYMENT_FLAGGED'") == 1
