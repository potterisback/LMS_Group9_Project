"""Member and StaffAccount entities (report 4.2.3, 4.4)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

STUDENT, LECTURER = "Student", "Lecturer"
ACTIVE, SUSPENDED = "Active", "Suspended"
LIBRARIAN, ADMINISTRATOR = "Librarian", "Administrator"
STAFF_ACTIVE, STAFF_DISABLED = "Active", "Disabled"


@dataclass
class Member:
    member_id: Optional[int]
    university_id: str
    card_id: str
    full_name: str
    type: str
    email: str
    faculty: Optional[str] = None
    phone: Optional[str] = None
    status: str = ACTIVE
    password_hash: Optional[str] = None
    pin_hash: Optional[str] = None
    failed_pin_count: int = 0
    kiosk_locked: bool = False
    failed_login_count: int = 0
    locked_until: Optional[datetime] = None
    activation_token: Optional[str] = None
    activation_expires: Optional[datetime] = None

    def is_active(self) -> bool:
        return self.status == ACTIVE

    def is_activated(self) -> bool:
        return self.password_hash is not None

    def register_wrong_pin(self, max_attempts: int) -> int:
        """BR10: returns the attempts left; locks kiosk access when none are left."""
        self.failed_pin_count += 1
        if self.failed_pin_count >= max_attempts:
            self.kiosk_locked = True
        return max(0, max_attempts - self.failed_pin_count)

    def reset_pin_counter(self):
        self.failed_pin_count = 0


@dataclass
class StaffAccount:
    staff_id: Optional[int]
    full_name: str
    email: str
    role: str
    password_hash: str
    status: str = STAFF_ACTIVE
    failed_login_count: int = 0
    locked_until: Optional[datetime] = None

    def is_admin(self) -> bool:
        return self.role == ADMINISTRATOR
