"""Catalog entities: Title and Copy (report 4.2.3, 4.4).

Copy follows the State pattern of 4.2.4 as a transition table: only the transitions of the
Copy state diagram are legal; anything else raises IllegalCopyTransition, which the
services report as "copy not available".
"""
from dataclasses import dataclass
from typing import Optional

AVAILABLE, BORROWED, RESERVED, LOST, WITHDRAWN = (
    "Available", "Borrowed", "Reserved", "Lost", "Withdrawn")
COPY_STATUSES = (AVAILABLE, BORROWED, RESERVED, LOST, WITHDRAWN)

# Copy state diagram (4.3): status -> statuses it may move to
TRANSITIONS = {
    AVAILABLE: {BORROWED, RESERVED, LOST, WITHDRAWN},
    BORROWED: {AVAILABLE, RESERVED, LOST, WITHDRAWN},
    RESERVED: {BORROWED, AVAILABLE, RESERVED, LOST, WITHDRAWN},  # Reserved->Reserved: hold passes to next reader
    LOST: {AVAILABLE, WITHDRAWN},
    WITHDRAWN: {AVAILABLE},
}


class IllegalCopyTransition(Exception):
    pass


@dataclass
class Title:
    title_id: Optional[int]
    name: str
    isbn: Optional[str] = None
    authors: Optional[str] = None
    publisher: Optional[str] = None
    year: Optional[int] = None
    category: Optional[str] = None
    description: Optional[str] = None


@dataclass
class Copy:
    copy_id: Optional[int]
    title_id: int
    barcode: str
    status: str = AVAILABLE
    location: Optional[str] = None
    version: int = 0

    def _move(self, new_status: str):
        if new_status not in TRANSITIONS[self.status]:
            raise IllegalCopyTransition(f"{self.status} -> {new_status}")
        self.status = new_status

    def is_available(self) -> bool:
        return self.status == AVAILABLE

    def mark_borrowed(self):
        self._move(BORROWED)

    def mark_available(self):
        self._move(AVAILABLE)

    def mark_reserved(self):
        self._move(RESERVED)

    def mark_withdrawn(self):
        self._move(WITHDRAWN)

    def mark_lost(self):
        self._move(LOST)
