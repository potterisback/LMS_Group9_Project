"""NotificationService: subscriber of the business events (Observer, report 4.2.4).

It runs after the commit, so a mail failure cannot undo a return or a payment (TC-UC009-08);
the failure is written to the audit log instead.
"""
from ..common.events_types import CopyReadyEvent, PaymentCompletedEvent
from ..common.formats import fdate, fdatetime, vnd


class NotificationService:
    def __init__(self, db, repos, mail, audit):
        self.db, self.r, self.mail, self.audit = db, repos, mail, audit

    def register(self, bus):
        bus.subscribe(CopyReadyEvent, self.on_copy_ready)
        bus.subscribe(PaymentCompletedEvent, self.on_payment_completed)

    def _safe_send(self, to, subject, body, what):
        try:
            self.mail.send(to, subject, body)
            return True
        except Exception as exc:
            with self.db.transaction():
                self.audit.log(None, "MAIL_FAILED", f"{what}: {exc}")
            return False

    def on_copy_ready(self, e: CopyReadyEvent):
        m = self.r.members.find(e.member_id)
        t = self.r.titles.find(e.title_id)
        c = self.r.copies.find(e.copy_id)
        self._safe_send(m.email, f"Your reserved book is ready: {t.name}",
                        f"Dear {m.full_name},\n\n'{t.name}' (copy {c.barcode}) is held for you at the "
                        f"library desk until {fdatetime(e.hold_until)}.\n", f"reservation {e.reservation_id}")

    def on_payment_completed(self, e: PaymentCompletedEvent):
        self.send_receipt(e.payment_id)

    def send_receipt(self, payment_id) -> bool:
        p = self.r.payments.find(payment_id)
        m = self.r.members.find(p.member_id)
        lines = [f"- {v['title_name']} ({v['barcode']}): {v['reason']} {vnd(v['amount'])}"
                 for v in self.r.fines.views(p.fine_ids)]
        body = (f"Receipt / Biên lai #{p.payment_id}\nMember: {m.full_name} ({m.card_id})\n"
                f"Method: {p.method}   Status: {p.status}\nDate: {fdatetime(p.completed_at or p.created_at)}\n"
                + (f"Gateway reference: {p.gateway_reference}\n" if p.gateway_reference else "")
                + "\n".join(lines) + f"\nTotal: {vnd(p.amount)}\n")
        return self._safe_send(m.email, f"Library receipt #{p.payment_id}", body, f"receipt {payment_id}")

    def send_loan_slip(self, member_id, loans, kind="Loan slip"):
        m = self.r.members.find(member_id)
        body = f"{kind} for {m.full_name} ({m.card_id})\n" + "\n".join(
            f"- {l['title_name']} ({l['barcode']}) due {fdate(l['due_date'])}"
            if l.get("due_date") and l.get("status") == "Active"
            else f"- {l['title_name']} ({l['barcode']}) returned {fdate(l.get('return_date'))}"
            for l in loans)
        return self._safe_send(m.email, f"Library {kind.lower()}", body, kind)

    def send_return_receipt(self, results):
        if not results:
            return False
        member_id = results[0].loan["member_id"]
        return self.send_loan_slip(member_id, [r.loan for r in results], "Return receipt")
