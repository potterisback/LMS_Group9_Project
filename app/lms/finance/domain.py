"""Fine and Payment entities (report 4.2.3, 4.4) and the Payment state machine."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

OVERDUE, DAMAGE, LOST = "Overdue", "Damage", "Lost"
UNPAID, PAID = "Unpaid", "Paid"
ONLINE, CASH = "Online", "Cash"
PENDING, SUCCESSFUL, FAILED, CANCELLED = "Pending", "Successful", "Failed", "Cancelled"


@dataclass
class Fine:
    fine_id: Optional[int]
    member_id: int
    loan_id: int
    reason: str
    amount: int
    created_at: datetime
    status: str = UNPAID

    def is_unpaid(self) -> bool:
        return self.status == UNPAID

    def mark_paid(self):
        self.status = PAID


class IllegalPaymentTransition(Exception):
    pass


@dataclass
class Payment:
    payment_id: Optional[int]
    member_id: int
    method: str
    amount: int
    status: str
    created_at: datetime
    gateway_reference: Optional[str] = None
    received_by: Optional[int] = None
    completed_at: Optional[datetime] = None
    fine_ids: List[int] = field(default_factory=list)

    # Payment state diagram: Pending -> Successful | Failed | Cancelled; final states never change.
    def _finish(self, status: str, at: datetime):
        if self.status != PENDING:
            raise IllegalPaymentTransition(f"{self.status} -> {status}")
        self.status = status
        self.completed_at = at

    def is_pending(self) -> bool:
        return self.status == PENDING

    def mark_successful(self, at: datetime):
        self._finish(SUCCESSFUL, at)

    def mark_failed(self, at: datetime):
        self._finish(FAILED, at)

    def mark_cancelled(self, at: datetime):
        self._finish(CANCELLED, at)
