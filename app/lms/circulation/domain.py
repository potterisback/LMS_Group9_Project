"""Loan and Reservation entities (report 4.2.3, 4.4)."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

LOAN_ACTIVE, LOAN_RETURNED = "Active", "Returned"
DESK, KIOSK = "Desk", "Kiosk"
WAITING, READY, FULFILLED, CANCELLED, EXPIRED = "Waiting", "Ready", "Fulfilled", "Cancelled", "Expired"
OPEN_RESERVATION = (WAITING, READY)


@dataclass
class Loan:
    loan_id: Optional[int]
    member_id: int
    copy_id: int
    borrow_date: date
    due_date: date
    channel: str
    return_date: Optional[date] = None
    renew_count: int = 0
    status: str = LOAN_ACTIVE

    def is_active(self) -> bool:
        return self.status == LOAN_ACTIVE

    def is_overdue(self, today: date) -> bool:
        return self.is_active() and self.due_date < today

    def overdue_days(self, on: date) -> int:
        return max(0, (on - self.due_date).days)

    def renew(self, period_days: int):
        """BR3: the renewal extends the due date by one loan period from the current due date."""
        self.due_date = self.due_date + timedelta(days=period_days)
        self.renew_count += 1

    def close(self, on: date):
        self.return_date = on
        self.status = LOAN_RETURNED


@dataclass
class Reservation:
    reservation_id: Optional[int]
    member_id: int
    title_id: int
    created_at: datetime
    status: str = WAITING
    held_copy_id: Optional[int] = None
    hold_until: Optional[datetime] = None

    def is_open(self) -> bool:
        return self.status in OPEN_RESERVATION

    def make_ready(self, copy_id: int, hold_until: datetime):
        self.status = READY
        self.held_copy_id = copy_id
        self.hold_until = hold_until

    def _close(self, status: str):
        self.status = status
        self.held_copy_id = None
        self.hold_until = None

    def fulfil(self):
        self._close(FULFILLED)

    def cancel(self):
        self._close(CANCELLED)

    def expire(self):
        self._close(EXPIRED)
