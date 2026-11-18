"""Events published by the business layer (Observer, report 4.2.4)."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CopyReadyEvent:
    """A reserved copy is held for the first reader in the queue (UC009 A2, UC022 A2, BR7)."""
    reservation_id: int
    member_id: int
    title_id: int
    copy_id: int
    hold_until: datetime


@dataclass(frozen=True)
class PaymentCompletedEvent:
    """A payment became Successful: the receipt is emailed after the commit (UC014 step 9)."""
    payment_id: int
