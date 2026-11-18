"""Who performs an action: used for role checks (NFR-10) and the audit log (NFR-13)."""
from dataclasses import dataclass
from typing import Optional

MEMBER, STAFF, SYSTEM = "Member", "Staff", "System"


@dataclass(frozen=True)
class Actor:
    type: str                 # Member, Staff or System
    id: Optional[int] = None
    role: Optional[str] = None  # Reader, Librarian, Administrator
    name: str = ""

    @property
    def is_staff(self):
        return self.type == STAFF

    @property
    def is_admin(self):
        return self.role == "Administrator"


SYSTEM_ACTOR = Actor(SYSTEM, None, None, "system")
