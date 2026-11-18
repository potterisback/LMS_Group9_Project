"""Fine and Payment Service facade (report 4.1.1).

UC013 Calculate Fine (through FineCalculator), UC014 Pay Fine Online, UC015 Record Cash Payment,
UC016 View Payment History.

* All money changes are one transaction (NFR-06).
* handle_gateway_result checks the unique payment reference first, so a repeated gateway
  result changes nothing (NFR-07), and verifies the signature and the amount before any fine
  is marked Paid (NFR-12). A mismatch fails the payment and flags it for Librarian review (E5).
* Fines are paid in full (BR12): a payment covers whole fines only.
"""
import secrets
import sqlite3
from dataclasses import dataclass
from typing import List

from ..common.errors import BusinessError, NotFound
from ..common.events_types import PaymentCompletedEvent
from ..integration.payment import CANCELLED as GW_CANCELLED
from ..integration.payment import DECLINED as GW_DECLINED
from ..integration.payment import PENDING as GW_PENDING
from ..integration.payment import SUCCESS as GW_SUCCESS
from ..integration.payment import GatewayResult
from .domain import CASH, ONLINE, PENDING, SUCCESSFUL, Payment


@dataclass
class FineList:
    items: List[dict]
    total: int


@dataclass
class CashResult:
    payment: Payment
    change: int


class FinePaymentService:
    def __init__(self, db, repos, gateway, audit, clock):
        self.db, self.r, self.gateway, self.audit, self.clock = db, repos, gateway, audit, clock

    # ---------------------------------------------------------------- UC013 / lists
    def unpaid_fines(self, member_id) -> FineList:
        """Step 2: unpaid fines with their amounts. Fine amounts were calculated when the copy was
        returned, so they are stable (overdue days count up to the return date, TC-UC013-05)."""
        fines = self.r.fines.unpaid_for_member(member_id)
        items = [dict(v) for v in self.r.fines.views([f.fine_id for f in fines])]
        return FineList(items, sum(i["amount"] for i in items))

    def _selected(self, member_id, fine_ids):
        unpaid = {f.fine_id: f for f in self.r.fines.unpaid_for_member(member_id)}
        if not unpaid:
            raise BusinessError("pay.no_fines")                                # E1 / E2
        ids = sorted({int(i) for i in (fine_ids or [])})
        if not ids:
            raise BusinessError("pay.nothing_selected")
        if any(i not in unpaid for i in ids):
            raise BusinessError("pay.invalid_selection")
        return [unpaid[i] for i in ids]

    # ---------------------------------------------------------------- UC014
    def start_online_payment(self, actor, member_id, fine_ids, return_url):
        """Steps 4-5: create a Pending payment with a unique reference and go to the gateway."""
        with self.db.transaction():
            fines = self._selected(member_id, fine_ids)                        # A1: some or all
            reference = f"LMS{self.clock.now():%Y%m%d}{secrets.token_hex(6).upper()}"
            payment = self.r.payments.add(Payment(
                None, member_id, ONLINE, sum(f.amount for f in fines), PENDING, self.clock.now(),
                gateway_reference=reference, fine_ids=[f.fine_id for f in fines]))
            self.audit.log(actor, "PAYMENT_STARTED",
                           f"payment={payment.payment_id} ref={reference} amount={payment.amount}")
        url = self.gateway.create_payment(reference, payment.amount,
                                          f"Library fines member {member_id}", return_url)
        return payment, url

    def handle_gateway_return(self, params) -> Payment:
        """Adapter entry for the browser redirect from the gateway (UC014 steps 7-8): the raw
        query parameters are turned into a GatewayResult here, so the web layer does not depend
        on the integration layer (report 4.2.1)."""
        try:
            amount = int(params.get("amount", "0"))
        except (TypeError, ValueError):
            amount = -1
        return self.handle_gateway_result(GatewayResult(params.get("ref", ""), amount,
                                                        params.get("status", GW_PENDING),
                                                        params.get("sig", "")))

    def handle_gateway_result(self, result: GatewayResult) -> Payment:
        """Steps 7-8 and E2-E5. Idempotent: a result for a payment that is no longer Pending
        changes nothing (NFR-07)."""
        if self.r.payments.find_by_reference(result.reference) is None:
            with self.db.transaction():
                self.audit.log(None, "PAYMENT_FLAGGED", f"unknown reference {result.reference}")
            raise NotFound("pay.unknown")
        with self.db.transaction():
            payment = self.r.payments.find_by_reference(result.reference)
            if not payment.is_pending():
                return payment                                                  # replay: no change
            now = self.clock.now()
            if result.status == GW_PENDING:
                return payment                                                  # E4: still unknown
            if not self.gateway.verify_result(result) or result.amount != payment.amount:
                payment.mark_failed(now)                                       # E5
                self.r.payments.save(payment)
                self.audit.log(None, "PAYMENT_FLAGGED",
                               f"payment={payment.payment_id} ref={payment.gateway_reference} "
                               f"returned amount={result.amount} status={result.status}: "
                               "signature or amount mismatch, review needed")
                return payment
            if result.status == GW_SUCCESS:
                fines = [self.r.fines.find(i) for i in payment.fine_ids]
                if any((not f.is_unpaid()) or self.r.payments.fine_already_paid_by_other(
                        f.fine_id, payment.payment_id) for f in fines):
                    payment.mark_failed(now)
                    self.r.payments.save(payment)
                    self.audit.log(None, "PAYMENT_FLAGGED",
                                   f"payment={payment.payment_id}: fine already paid, refund needed")
                    return payment
                for f in fines:
                    f.mark_paid()
                    self.r.fines.save(f)
                payment.mark_successful(now)
                self.r.payments.save(payment)
                self.audit.log(None, "PAYMENT_SUCCESSFUL",
                               f"payment={payment.payment_id} amount={payment.amount} "
                               f"fines={','.join(map(str, payment.fine_ids))}")
                self.db.publish(PaymentCompletedEvent(payment.payment_id))       # step 9 after commit
            elif result.status == GW_DECLINED:
                payment.mark_failed(now)                                        # E3
                self.r.payments.save(payment)
                self.audit.log(None, "PAYMENT_FAILED", f"payment={payment.payment_id} declined")
            elif result.status == GW_CANCELLED:
                payment.mark_cancelled(now)                                     # E2
                self.r.payments.save(payment)
                self.audit.log(None, "PAYMENT_CANCELLED", f"payment={payment.payment_id}")
            else:
                raise BusinessError("pay.unknown")
        return payment

    def check_payment_status(self, reference) -> Payment:
        """E4: ask the gateway for the final status of a Pending payment."""
        payment = self.r.payments.find_by_reference(reference)
        if payment is None:
            raise NotFound("pay.unknown")
        if payment.is_pending():
            result = self.gateway.query_status(reference)
            if result is not None and result.status != GW_PENDING:
                return self.handle_gateway_result(result)
        return payment

    def check_pending_payments(self):
        """Scheduled job for payments left Pending by a gateway timeout."""
        done = 0
        for p in self.r.payments.pending_online():
            if not self.check_payment_status(p.gateway_reference).is_pending():
                done += 1
        return done

    # ---------------------------------------------------------------- UC015
    def cash_preview(self, member_id, fine_ids=None):
        fl = self.unpaid_fines(member_id)
        if not fl.items:
            raise BusinessError("pay.no_fines")                                # E2
        if fine_ids is None:
            return fl, fl.total                                                 # step 4: all selected
        selected = self._selected(member_id, fine_ids)                         # A1 (BR12)
        return fl, sum(f.amount for f in selected)

    def record_cash(self, actor, member_id, fine_ids, cash_received) -> CashResult:
        if not actor or not actor.is_staff:
            raise BusinessError("auth.forbidden")
        try:
            cash = int(str(cash_received).replace(",", "").replace(".", "").strip())
        except ValueError:
            raise BusinessError("cash.bad_amount")
        try:
            with self.db.transaction():
                fines = self._selected(member_id, fine_ids)
                total = sum(f.amount for f in fines)
                if cash < total:
                    raise BusinessError("cash.insufficient", missing=total - cash)  # E3
                now = self.clock.now()
                payment = self.r.payments.add(Payment(
                    None, member_id, CASH, total, SUCCESSFUL, now, received_by=actor.id,
                    completed_at=now, fine_ids=[f.fine_id for f in fines]))
                for f in fines:
                    f.mark_paid()
                    self.r.fines.save(f)
                self.audit.log(actor, "PAYMENT_CASH",
                               f"payment={payment.payment_id} member={member_id} amount={total} "
                               f"received={cash}")
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc                     # E5: nothing recorded
        return CashResult(payment, cash - total)

    # ---------------------------------------------------------------- UC016
    def payment_history(self, member_id):
        return self.r.payments.for_member(member_id)

    def receipt(self, payment_id, member_id=None):
        p = self.r.payments.find(payment_id)
        if p is None or (member_id is not None and p.member_id != member_id):
            raise NotFound("payment.not_found")                                 # NFR-14
        member = self.r.members.find(p.member_id)
        staff = self.r.staff.find(p.received_by) if p.received_by else None
        return {"payment": p, "member": member, "staff": staff,
                "fines": [dict(v) for v in self.r.fines.views(p.fine_ids)]}

    def recent_payments(self, limit=50):
        return self.r.payments.recent(limit)

    def flagged(self):
        return self.audit.recent(100, "PAYMENT_FLAGGED")
