"""UC005 Login and the login lockout of NFR-09.

Staff accounts and members share one login form (email + password). Passwords are stored only
as salted hashes. After 5 wrong passwords the account is locked for 15 minutes.
"""
from datetime import timedelta

from werkzeug.security import check_password_hash

from ..common.actor import MEMBER, STAFF, Actor
from ..common.errors import BusinessError

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
READER = "Reader"


class AuthService:
    def __init__(self, db, repos, audit, clock):
        self.db, self.r, self.audit, self.clock = db, repos, audit, clock

    def authenticate(self, email, password) -> Actor:
        email = (email or "").strip()
        with self.db.transaction():
            account = self.r.staff.find_by_email(email)
            kind = STAFF
            if account is None:
                account = self.r.members.find_by_email(email)
                kind = MEMBER
            if account is None:
                raise BusinessError("auth.bad_credentials")
            now = self.clock.now()
            if account.locked_until and account.locked_until > now:
                raise BusinessError("auth.locked")
            if kind == STAFF and account.status != "Active":
                raise BusinessError("auth.disabled")
            if kind == MEMBER and not account.password_hash:
                raise BusinessError("auth.not_activated")
            if not check_password_hash(account.password_hash, password or ""):
                account.failed_login_count += 1
                if account.failed_login_count >= MAX_FAILED_LOGINS:
                    account.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                    account.failed_login_count = 0
                    self.audit.log(None, "LOGIN_LOCKED", f"{kind} {email}")
                self._save(kind, account)
                wrong_password = True           # committed below; raising here would roll it back
            else:
                wrong_password = False
        if wrong_password:
            raise BusinessError("auth.bad_credentials")
        with self.db.transaction():
            account.failed_login_count, account.locked_until = 0, None
            self._save(kind, account)
            if kind == STAFF:
                actor = Actor(STAFF, account.staff_id, account.role, account.full_name)
            else:
                actor = Actor(MEMBER, account.member_id, READER, account.full_name)
            self.audit.log(actor, "LOGIN", "")
        return actor

    def _save(self, kind, account):
        (self.r.staff if kind == STAFF else self.r.members).save(account)
