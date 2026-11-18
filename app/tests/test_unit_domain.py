"""Unit tests of entity rules: Copy state diagram (State pattern), Loan, Payment state machine, BR10."""
from datetime import date, datetime

import pytest

from lms.catalog.domain import Copy, IllegalCopyTransition
from lms.circulation.domain import Loan
from lms.finance.domain import IllegalPaymentTransition, Payment
from lms.member.domain import Member


def test_copy_legal_transitions():
    c = Copy(1, 1, "X")
    c.mark_borrowed(); c.mark_reserved(); c.mark_borrowed(); c.mark_available()
    c.mark_withdrawn(); c.mark_available(); c.mark_lost()
    assert c.status == "Lost"


def test_copy_cannot_be_borrowed_twice():
    c = Copy(1, 1, "X", "Borrowed")
    with pytest.raises(IllegalCopyTransition):
        c.mark_borrowed()


def test_withdrawn_copy_cannot_be_borrowed():
    with pytest.raises(IllegalCopyTransition):
        Copy(1, 1, "X", "Withdrawn").mark_borrowed()


def test_loan_overdue_and_renew_BR3():
    loan = Loan(1, 1, 1, date(2026, 10, 8), date(2026, 10, 22), "Desk")
    assert not loan.is_overdue(date(2026, 10, 22)) and loan.is_overdue(date(2026, 10, 23))
    loan.renew(14)
    assert loan.due_date == date(2026, 11, 5) and loan.renew_count == 1


def test_payment_final_states_never_change():
    p = Payment(1, 1, "Online", 1000, "Pending", datetime(2026, 10, 8), "REF")
    p.mark_successful(datetime(2026, 10, 8))
    with pytest.raises(IllegalPaymentTransition):
        p.mark_failed(datetime(2026, 10, 8))


def test_wrong_pin_locks_after_max_attempts_BR10():
    m = Member(1, "U", "C", "N", "Student", "e@x.y")
    assert m.register_wrong_pin(3) == 2 and m.register_wrong_pin(3) == 1
    assert m.register_wrong_pin(3) == 0 and m.kiosk_locked
