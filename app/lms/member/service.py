"""Member Service facade: UC006 Register Member, UC007 Manage Member Account and the kiosk PIN
check of UC021 (BR10). UC005 Login is in security/auth.py."""
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from werkzeug.security import check_password_hash, generate_password_hash

from ..common.errors import BusinessError, NotFound
from .domain import ACTIVE, LECTURER, STUDENT, SUSPENDED, Member

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ]{8,15}$")
PIN_RE = re.compile(r"^\d{4,6}$")
ACTIVATION_DAYS = 7


@dataclass
class Registration:
    member: Member
    email_sent: bool
    activation_link: str


@dataclass
class KioskAuth:
    ok: bool
    member: Optional[Member] = None
    reason: Optional[str] = None
    attempts_left: Optional[int] = None


class FieldErrors(BusinessError):
    def __init__(self, fields):
        super().__init__("form.invalid")
        self.fields = fields


class MemberService:
    def __init__(self, db, repos, rules, audit, mail, clock, base_url):
        self.db, self.r, self.rules, self.audit = db, repos, rules, audit
        self.mail, self.clock, self.base_url = mail, clock, base_url

    # ---------------------------------------------------------------- UC006
    def _validate(self, data, require_uid=True):
        errors = {}
        clean = {k: (data.get(k) or "").strip() for k in
                 ("full_name", "university_id", "type", "faculty", "email", "phone")}
        if not clean["full_name"]:
            errors["full_name"] = "form.required"
        if require_uid and not clean["university_id"]:
            errors["university_id"] = "form.required"
        if clean["type"] not in (STUDENT, LECTURER):
            errors["type"] = "form.required"
        if not clean["email"]:
            errors["email"] = "form.required"
        elif not EMAIL_RE.match(clean["email"]):
            errors["email"] = "form.bad_email"
        if clean["phone"] and not PHONE_RE.match(clean["phone"]):
            errors["phone"] = "form.bad_phone"
        if errors:
            raise FieldErrors(errors)                                        # E1
        return clean

    def _new_card_id(self):
        while True:
            card = f"LIB{secrets.randbelow(10**6):06d}"
            if self.r.members.find_by_card(card) is None:
                return card

    def register(self, actor, data) -> Registration:
        clean = self._validate(data)
        with self.db.transaction():
            existing = (self.r.members.find_by_university_id(clean["university_id"])
                        or self.r.members.find_by_email(clean["email"]))
            if existing:
                raise BusinessError("member.duplicate", member_id=existing.member_id)  # E2
            token = secrets.token_urlsafe(24)
            m = Member(None, clean["university_id"], self._new_card_id(), clean["full_name"],
                       clean["type"], clean["email"], clean["faculty"] or None,
                       clean["phone"] or None, ACTIVE,
                       activation_token=token,
                       activation_expires=self.clock.now() + timedelta(days=ACTIVATION_DAYS))
            self.r.members.add(m)                                            # E3: rollback on error
            self.audit.log(actor, "MEMBER_REGISTERED", f"member={m.member_id} uid={m.university_id}")
        link = f"{self.base_url}/activate/{token}"
        return Registration(m, self._send_activation(m, link), link)

    def _send_activation(self, m: Member, link: str) -> bool:
        try:
            self.mail.send(m.email, "Activate your library account / Kích hoạt tài khoản thư viện",
                           f"Dear {m.full_name},\n\nYour library account has been created.\n"
                           f"Member ID: {m.member_id}   Card ID: {m.card_id}\n\n"
                           f"Set your password and kiosk PIN here (valid {ACTIVATION_DAYS} days):\n{link}\n")
            return True
        except Exception:
            return False                                                     # A2: member still created

    def resend_activation(self, actor, member_id) -> Registration:
        with self.db.transaction():
            m = self.get(member_id)
            m.activation_token = secrets.token_urlsafe(24)
            m.activation_expires = self.clock.now() + timedelta(days=ACTIVATION_DAYS)
            self.r.members.save(m)
            self.audit.log(actor, "ACTIVATION_RESENT", f"member={member_id}")
        link = f"{self.base_url}/activate/{m.activation_token}"
        return Registration(m, self._send_activation(m, link), link)

    def activation_member(self, token):
        m = self.r.members.find_by_token(token)
        if m is None or m.activation_expires is None or m.activation_expires < self.clock.now():
            raise BusinessError("activate.invalid")
        return m

    def activate(self, token, password, pin):
        if len(password or "") < 8:
            raise BusinessError("activate.weak_password")
        if not PIN_RE.match(pin or ""):
            raise BusinessError("activate.bad_pin")
        with self.db.transaction():
            m = self.activation_member(token)
            m.password_hash = generate_password_hash(password)      # salted hash (NFR-09)
            m.pin_hash = generate_password_hash(pin)
            m.activation_token = None
            m.activation_expires = None
            self.r.members.save(m)
            self.audit.log(None, "MEMBER_ACTIVATED", f"member={m.member_id}")
        return m

    # ---------------------------------------------------------------- UC007
    def get(self, member_id) -> Member:
        m = self.r.members.find(member_id)
        if m is None:
            raise NotFound("member.not_found")
        return m

    def lookup(self, key) -> Member:
        m = self.r.members.lookup(key)
        if m is None:
            raise NotFound("member.not_found")
        return m

    def search(self, text):
        return self.r.members.search(text)

    def update_contact(self, actor, member_id, data):
        clean = self._validate({**data, "university_id": "x"}, require_uid=False)
        with self.db.transaction():
            m = self.get(member_id)
            other = self.r.members.find_by_email(clean["email"])
            if other and other.member_id != member_id:
                raise BusinessError("member.duplicate", member_id=other.member_id)
            m.full_name, m.type = clean["full_name"], clean["type"]
            m.faculty, m.email, m.phone = clean["faculty"] or None, clean["email"], clean["phone"] or None
            self.r.members.save(m)
            self.audit.log(actor, "MEMBER_UPDATED", f"member={member_id}")
        return m

    def set_status(self, actor, member_id, status):
        if status not in (ACTIVE, SUSPENDED):
            raise BusinessError("form.invalid")
        with self.db.transaction():
            m = self.get(member_id)
            m.status = status
            self.r.members.save(m)
            self.audit.log(actor, "MEMBER_" + status.upper(), f"member={member_id}")

    def unlock_kiosk(self, actor, member_id):
        """BR10: only a Librarian unlocks kiosk access."""
        with self.db.transaction():
            m = self.get(member_id)
            m.kiosk_locked = False
            m.reset_pin_counter()
            self.r.members.save(m)
            self.audit.log(actor, "KIOSK_UNLOCKED", f"member={member_id}")

    def set_pin(self, actor, member_id, pin):
        if not PIN_RE.match(pin or ""):
            raise BusinessError("activate.bad_pin")
        with self.db.transaction():
            m = self.get(member_id)
            m.pin_hash = generate_password_hash(pin)
            m.kiosk_locked = False
            m.reset_pin_counter()
            self.r.members.save(m)
            self.audit.log(actor, "PIN_RESET", f"member={member_id}")

    # ---------------------------------------------------------------- UC021 steps 1-4
    def kiosk_authenticate(self, card_id, pin) -> KioskAuth:
        """Checks the card and PIN. Wrong PINs are counted and committed even though the login fails."""
        with self.db.transaction():
            m = self.r.members.find_by_card(card_id or "")
            if m is None:
                return KioskAuth(False, reason="kiosk.card_unknown")            # E2
            if not m.is_active() or m.pin_hash is None:
                return KioskAuth(False, m, reason="kiosk.see_librarian")       # E2
            if m.kiosk_locked:
                return KioskAuth(False, m, reason="kiosk.locked")              # BR10
            if not check_password_hash(m.pin_hash, pin or ""):
                left = m.register_wrong_pin(self.rules.kiosk_max_pin_attempts)  # E1
                self.r.members.save(m)
                if m.kiosk_locked:
                    self.audit.log(None, "KIOSK_LOCKED", f"member={m.member_id}")
                    return KioskAuth(False, m, reason="kiosk.locked", attempts_left=0)
                return KioskAuth(False, m, reason="kiosk.wrong_pin", attempts_left=left)
            m.reset_pin_counter()
            self.r.members.save(m)
        return KioskAuth(True, m)
