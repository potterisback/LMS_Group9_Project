"""Circulation Service facade (report 4.1.1, 4.3).

UC008 Borrow Book, UC009 Return Book, UC010 Renew Loan, UC011 Reserve Book, UC012 View Loan
History, UC020 Verify Borrowing Eligibility, UC021 Self-Service Borrow, UC022 Self-Service
Return. The desk and the kiosk share this one design (4.3.2): only the channel differs.

Every method that changes data runs in one transaction (NFR-06) and re-checks the rules inside
it, so a check made at the "preview" step cannot be bypassed.
"""
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta
from typing import List, Optional

from ..catalog.domain import AVAILABLE, RESERVED, IllegalCopyTransition
from ..common.errors import BusinessError, NotFound
from ..common.events_types import CopyReadyEvent
from ..finance.domain import Fine
from ..finance.fine_calculator import DAMAGED, GOOD, LOST_COPY, UNCHECKED, FineInput
from ..member.domain import Member
from ..persistence.repositories import StaleCopy
from .domain import DESK, KIOSK, Loan, Reservation

BORROW, RESERVE = "borrow", "reserve"


@dataclass
class Eligibility:
    ok: bool
    reason: Optional[str] = None


@dataclass
class CopyCheck:
    copy_id: int
    barcode: str
    title_id: int
    title_name: str
    authors: Optional[str]
    due_date: object
    fulfils_reservation: bool = False


@dataclass
class ReturnPreview:
    loan: dict
    overdue_days: int
    estimated_fine: int


@dataclass
class ReturnResult:
    loan: dict
    fines: List[Fine] = field(default_factory=list)
    total_fine: int = 0
    new_status: str = AVAILABLE
    reserved_for: Optional[str] = None
    hold_until: object = None


class CirculationService:
    def __init__(self, db, repos, rules, calculator, audit, clock):
        self.db, self.r, self.rules = db, repos, rules
        self.calc, self.audit, self.clock = calculator, audit, clock

    # ---------------------------------------------------------------- UC020
    def check_eligibility(self, member: Member, purpose=BORROW) -> Eligibility:
        if not member.is_active():
            return Eligibility(False, "elig.suspended")
        if self.r.members.has_unpaid_fines(member.member_id):
            return Eligibility(False, "elig.unpaid_fines")
        if purpose == BORROW and self.r.members.count_active_loans(member.member_id) >= self.rules.loan_limit:
            return Eligibility(False, "elig.loan_limit")
        if purpose == RESERVE and (self.r.members.count_active_reservations(member.member_id)
                                   >= self.rules.reservation_limit):
            return Eligibility(False, "elig.reservation_limit")
        return Eligibility(True)

    def _member(self, member_id) -> Member:
        m = self.r.members.find(member_id)
        if m is None:
            raise NotFound("member.not_found")
        return m

    # ---------------------------------------------------------------- UC008 / UC021
    def start_borrow(self, member_key):
        """Steps 1-3: find the member and check eligibility before any copy is scanned."""
        m = self.r.members.lookup(member_key)
        if m is None:
            raise NotFound("member.not_found")                                   # E1
        return {"member": m,
                "loans": self.r.loans.views_for_member(m.member_id, active_only=True),
                "eligibility": self.check_eligibility(m, BORROW)}

    def _copy_for_borrow(self, member: Member, barcode: str):
        copy = self.r.copies.find_by_barcode(barcode or "")
        if copy is None:
            raise NotFound("copy.not_found")
        fulfils = None
        if copy.status == RESERVED:
            res = self.r.reservations.ready_for_copy(copy.copy_id)
            if res is None or res.member_id != member.member_id:
                raise BusinessError("copy.reserved_other")                        # E4
            fulfils = res                                                       # A2
        elif copy.status != AVAILABLE:
            raise BusinessError("copy.not_available", status=copy.status)       # E3
        return copy, fulfils

    def check_copy(self, member_id, barcode) -> CopyCheck:
        """Steps 4-6: the copy can be lent; shows the title and the due date (BR2)."""
        m = self._member(member_id)
        elig = self.check_eligibility(m, BORROW)
        if not elig.ok:
            raise BusinessError(elig.reason)
        copy, fulfils = self._copy_for_borrow(m, barcode)
        title = self.r.titles.find(copy.title_id)
        return CopyCheck(copy.copy_id, copy.barcode, title.title_id, title.name, title.authors,
                         self.clock.today() + timedelta(days=self.rules.loan_period_days),
                         fulfils is not None)

    def confirm_borrow(self, actor, member_id, barcode, channel=DESK) -> dict:
        """Steps 7-8: create the loan, mark the copy Borrowed, fulfil the reservation."""
        try:
            with self.db.transaction():
                m = self._member(member_id)
                elig = self.check_eligibility(m, BORROW)                         # re-check (BR1, BR5)
                if not elig.ok:
                    raise BusinessError(elig.reason)
                copy, fulfils = self._copy_for_borrow(m, barcode)
                today = self.clock.today()
                copy.mark_borrowed()
                self.r.copies.save(copy)                                         # optimistic lock
                loan = self.r.loans.add(Loan(None, m.member_id, copy.copy_id, today,
                                             today + timedelta(days=self.rules.loan_period_days),
                                             channel))
                if fulfils is None:
                    fulfils = self.r.reservations.open_for(m.member_id, copy.title_id)
                if fulfils is not None:
                    fulfils.fulfil()
                    self.r.reservations.save(fulfils)
                self.audit.log(actor, "LOAN_CREATED",
                               f"loan={loan.loan_id} member={m.member_id} copy={copy.barcode} "
                               f"channel={channel} due={loan.due_date.isoformat()}")
        except (StaleCopy, IllegalCopyTransition, sqlite3.IntegrityError):
            raise BusinessError("copy.not_available", status="Borrowed")       # concurrency
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc                     # E5
        return self.r.loans.view(loan.loan_id)

    # ---------------------------------------------------------------- UC009 / UC022
    def _active_loan_for(self, barcode):
        copy = self.r.copies.find_by_barcode(barcode or "")
        if copy is None:
            raise NotFound("copy.not_found")                                   # E1
        loan = self.r.loans.active_for_copy(copy.copy_id)
        if loan is None:
            raise BusinessError("loan.not_on_loan")                            # E2
        return copy, loan

    def preview_return(self, barcode) -> ReturnPreview:
        copy, loan = self._active_loan_for(barcode)
        today = self.clock.today()
        return ReturnPreview(dict(self.r.loans.view(loan.loan_id)), loan.overdue_days(today),
                             self.calc.total(FineInput(loan.due_date, today, GOOD)))

    def confirm_return(self, actor, barcode, condition=GOOD, channel=DESK) -> ReturnResult:
        if channel == KIOSK:
            condition = UNCHECKED            # the kiosk cannot judge damage (UC022 note, TC-UC022-09)
        if condition not in (GOOD, DAMAGED, UNCHECKED):
            raise BusinessError("form.invalid")
        try:
            with self.db.transaction():
                copy, loan = self._active_loan_for(barcode)
                today, now = self.clock.today(), self.clock.now()
                loan.close(today)                                               # step 4
                self.r.loans.save(loan)
                fines = []
                for item in self.calc.calculate(FineInput(loan.due_date, today, condition)):  # UC013
                    fines.append(self.r.fines.add(
                        Fine(None, loan.member_id, loan.loan_id, item.reason, item.amount, now)))
                reserved_for, hold_until = None, None
                if condition == DAMAGED:
                    copy.mark_withdrawn()                                       # A3
                else:
                    res = self._release_copy(copy, now)                          # A2 or step 6
                    if res is not None:
                        reserved_for = self.r.members.find(res.member_id).full_name
                        hold_until = res.hold_until
                self.r.copies.save(copy)
                self.audit.log(actor, "LOAN_RETURNED",
                               f"loan={loan.loan_id} copy={copy.barcode} channel={channel} "
                               f"condition={condition} fines={sum(f.amount for f in fines)}")
                for f in fines:
                    self.audit.log(actor, "FINE_CREATED",
                                   f"fine={f.fine_id} loan={loan.loan_id} {f.reason} {f.amount}")
        except (StaleCopy, IllegalCopyTransition) as exc:
            raise BusinessError("error.concurrent") from exc
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc                     # E3 / E4
        return ReturnResult(dict(self.r.loans.view(loan.loan_id)), fines,
                            sum(f.amount for f in fines), copy.status, reserved_for, hold_until)

    def _release_copy(self, copy, now) -> Optional[Reservation]:
        """The copy is free: hold it for the first Waiting reader (BR7) or put it back on the shelf."""
        res = self.r.reservations.first_waiting(copy.title_id)
        if res is None:
            copy.mark_available()
            return None
        res.make_ready(copy.copy_id, now + timedelta(days=self.rules.hold_days))
        copy.mark_reserved()
        self.r.reservations.save(res)
        self.db.publish(CopyReadyEvent(res.reservation_id, res.member_id, res.title_id,
                                       copy.copy_id, res.hold_until))
        return res

    def declare_lost(self, actor, barcode):
        """UC004 (Librarian): a copy on loan is reported lost; the loan is closed and BR8 applies."""
        with self.db.transaction():
            copy = self.r.copies.find_by_barcode(barcode or "")
            if copy is None:
                raise NotFound("copy.not_found")
            loan = self.r.loans.active_for_copy(copy.copy_id)
            fines = []
            if loan is not None:
                today, now = self.clock.today(), self.clock.now()
                loan.close(today)
                self.r.loans.save(loan)
                for item in self.calc.calculate(FineInput(loan.due_date, today, LOST_COPY)):
                    fines.append(self.r.fines.add(
                        Fine(None, loan.member_id, loan.loan_id, item.reason, item.amount, now)))
            elif copy.status == RESERVED:
                res = self.r.reservations.ready_for_copy(copy.copy_id)
                if res:
                    res.status = "Waiting"
                    res.held_copy_id = None
                    res.hold_until = None
                    self.r.reservations.save(res)
            copy.mark_lost()
            self.r.copies.save(copy)
            self.audit.log(actor, "COPY_LOST", f"copy={copy.barcode} fines={sum(f.amount for f in fines)}")
        return fines

    # ---------------------------------------------------------------- UC012 / UC010
    def loans_for_member(self, member_id):
        today = self.clock.today()
        result = []
        for v in self.r.loans.views_for_member(member_id):
            d = dict(v)
            loan = self.r.loans._map(v)
            d["overdue"] = loan.is_overdue(today)
            d["accruing_fine"] = (self.calc.total(FineInput(loan.due_date, today, GOOD))
                                  if loan.is_overdue(today) else 0)
            d["can_renew_hint"] = (loan.is_active() and loan.renew_count < self.rules.renewal_limit
                                   and not loan.is_overdue(today))
            result.append(d)
        return result

    def _check_renew(self, member_id, loan_id):
        loan = self.r.loans.find(loan_id)
        if loan is None or loan.member_id != member_id or not loan.is_active():
            raise NotFound("loan.not_found")                                    # E5 (NFR-14)
        m = self._member(member_id)
        if loan.renew_count >= self.rules.renewal_limit:
            raise BusinessError("renew.already")                                # E1 (BR3)
        if loan.is_overdue(self.clock.today()):
            raise BusinessError("renew.overdue")                                # E2
        copy = self.r.copies.find(loan.copy_id)
        if self.r.titles.count_waiting_reservations(copy.title_id, member_id) > 0:
            raise BusinessError("renew.reserved")                               # E3 (BR11)
        if not m.is_active():
            raise BusinessError("elig.suspended")                               # E4 (BR5)
        if self.r.members.has_unpaid_fines(member_id):
            raise BusinessError("elig.unpaid_fines")
        return loan

    def preview_renew(self, member_id, loan_id):
        loan = self._check_renew(member_id, loan_id)
        return {"loan": dict(self.r.loans.view(loan_id)), "old_due": loan.due_date,
                "new_due": loan.due_date + timedelta(days=self.rules.loan_period_days)}

    def confirm_renew(self, actor, member_id, loan_id):
        try:
            with self.db.transaction():
                loan = self._check_renew(member_id, loan_id)                     # step 6: re-check (E6)
                old = loan.due_date
                loan.renew(self.rules.loan_period_days)
                self.r.loans.save(loan)
                self.audit.log(actor, "LOAN_RENEWED",
                               f"loan={loan_id} due {old.isoformat()} -> {loan.due_date.isoformat()}")
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc
        return loan

    # ---------------------------------------------------------------- UC011
    def _check_reserve(self, member_id, title_id):
        title = self.r.titles.find(title_id)
        if title is None:
            raise NotFound("title.not_found")
        copies = [c for c in self.r.copies.for_title(title_id) if c.status not in ("Lost", "Withdrawn")]
        if not copies:
            raise BusinessError("reserve.no_copies")
        if any(c.status == AVAILABLE for c in copies):
            raise BusinessError("reserve.available")                            # E1
        m = self._member(member_id)
        elig = self.check_eligibility(m, RESERVE)
        if not elig.ok:
            raise BusinessError(elig.reason)                                    # E2
        if (self.r.loans.member_has_active_loan_for_title(member_id, title_id)
                or self.r.reservations.open_for(member_id, title_id)):
            raise BusinessError("reserve.duplicate")                            # E3
        return title

    def preview_reserve(self, member_id, title_id):
        title = self._check_reserve(member_id, title_id)
        return {"title": title, "position": self.r.reservations.count_open_for_title(title_id) + 1,
                "hold_days": self.rules.hold_days}

    def confirm_reserve(self, actor, member_id, title_id):
        try:
            with self.db.transaction():
                self._check_reserve(member_id, title_id)
                res = self.r.reservations.add(Reservation(None, member_id, title_id, self.clock.now()))
                position = self.r.reservations.queue_position(res)
                self.audit.log(actor, "RESERVATION_CREATED",
                               f"reservation={res.reservation_id} title={title_id} position={position}")
        except sqlite3.IntegrityError:
            raise BusinessError("reserve.duplicate")
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc                     # E4
        return res, position

    def reservations_for_member(self, member_id):
        out = []
        for v in self.r.reservations.views_for_member(member_id):
            d = dict(v)
            res = self.r.reservations._map(v)
            d["position"] = self.r.reservations.queue_position(res) if res.status == "Waiting" else None
            out.append(d)
        return out

    def cancel_reservation(self, actor, member_id, reservation_id):
        with self.db.transaction():
            res = self.r.reservations.find(reservation_id)
            if res is None or (member_id is not None and res.member_id != member_id) or not res.is_open():
                raise NotFound("reservation.not_found")
            held = res.held_copy_id
            res.cancel()
            self.r.reservations.save(res)
            if held:
                copy = self.r.copies.find(held)
                self._release_copy(copy, self.clock.now())
                self.r.copies.save(copy)
            self.audit.log(actor, "RESERVATION_CANCELLED", f"reservation={reservation_id}")

    def expire_holds(self, actor=None):
        """BR7 job: a Ready reservation not collected within the hold period expires and the copy
        passes to the next reader. Runs on a schedule and from the admin page."""
        count = 0
        with self.db.transaction():
            now = self.clock.now()
            for res in self.r.reservations.expired_holds(now):
                copy = self.r.copies.find(res.held_copy_id)
                res.expire()
                self.r.reservations.save(res)
                self._release_copy(copy, now)
                self.r.copies.save(copy)
                self.audit.log(actor, "RESERVATION_EXPIRED", f"reservation={res.reservation_id}")
                count += 1
        return count

    def loan_view(self, loan_id):
        return self.r.loans.view(loan_id)

    def overdue_loans(self):
        return self.r.loans.overdue_views(self.clock.today())
