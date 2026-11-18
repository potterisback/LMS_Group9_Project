"""Admin and Report Service facade: UC017 Manage Librarian Accounts, UC018 Configure Lending
Rules, UC019 Generate Reports (report 4.1.1)."""
import csv
import io
from datetime import timedelta

from werkzeug.security import generate_password_hash

from ..common.errors import BusinessError, NotFound
from ..common.formats import to_date
from ..member.domain import ADMINISTRATOR, LIBRARIAN, STAFF_ACTIVE, STAFF_DISABLED, StaffAccount
from ..member.service import EMAIL_RE
from ..rules.lending_rules import DEFAULTS, DESCRIPTIONS

MIN_VALUES = {"loan_limit": 1, "loan_period_days": 1, "renewal_limit": 0, "fine_rate_vnd_per_day": 0,
              "reservation_limit": 0, "hold_days": 1, "damage_fee_vnd": 0, "lost_fee_vnd": 0,
              "kiosk_timeout_seconds": 15, "kiosk_max_pin_attempts": 1}


class AccountService:
    def __init__(self, db, repos, audit):
        self.db, self.r, self.audit = db, repos, audit

    def all(self):
        return self.r.staff.all()

    def create(self, actor, full_name, email, role, password) -> StaffAccount:
        full_name, email = (full_name or "").strip(), (email or "").strip()
        if not full_name or not EMAIL_RE.match(email):
            raise BusinessError("form.invalid")
        if role not in (LIBRARIAN, ADMINISTRATOR):
            raise BusinessError("form.invalid")
        if len(password or "") < 8:
            raise BusinessError("activate.weak_password")
        with self.db.transaction():
            if self.r.staff.find_by_email(email) or self.r.members.find_by_email(email):
                raise BusinessError("account.email_taken")
            s = self.r.staff.add(StaffAccount(None, full_name, email, role,
                                              generate_password_hash(password)))
            self.audit.log(actor, "STAFF_CREATED", f"staff={s.staff_id} role={role}")
        return s

    def _get(self, staff_id):
        s = self.r.staff.find(staff_id)
        if s is None:
            raise NotFound("account.not_found")
        return s

    def set_status(self, actor, staff_id, status):
        if status not in (STAFF_ACTIVE, STAFF_DISABLED):
            raise BusinessError("form.invalid")
        with self.db.transaction():
            s = self._get(staff_id)
            if (status == STAFF_DISABLED and s.role == ADMINISTRATOR
                    and self.r.staff.count_active_admins() <= 1):
                raise BusinessError("account.last_admin")
            s.status = status
            s.failed_login_count, s.locked_until = 0, None
            self.r.staff.save(s)
            self.audit.log(actor, "STAFF_" + status.upper(), f"staff={staff_id}")

    def set_role(self, actor, staff_id, role):
        if role not in (LIBRARIAN, ADMINISTRATOR):
            raise BusinessError("form.invalid")
        with self.db.transaction():
            s = self._get(staff_id)
            if s.role == ADMINISTRATOR and role != ADMINISTRATOR and self.r.staff.count_active_admins() <= 1:
                raise BusinessError("account.last_admin")
            s.role = role
            self.r.staff.save(s)
            self.audit.log(actor, "STAFF_ROLE", f"staff={staff_id} role={role}")

    def reset_password(self, actor, staff_id, password):
        if len(password or "") < 8:
            raise BusinessError("activate.weak_password")
        with self.db.transaction():
            s = self._get(staff_id)
            s.password_hash = generate_password_hash(password)
            s.failed_login_count, s.locked_until = 0, None
            self.r.staff.save(s)
            self.audit.log(actor, "STAFF_PASSWORD_RESET", f"staff={staff_id}")


class SettingsService:
    def __init__(self, db, repos, audit):
        self.db, self.r, self.audit = db, repos, audit

    def all(self):
        current = self.r.settings.all()
        return [{"key": k, "value": current.get(k, str(v)), "description": DESCRIPTIONS[k],
                 "min": MIN_VALUES[k]} for k, v in DEFAULTS.items()]

    def update(self, actor, values: dict):
        """NFR-20: a change applies to new transactions without redeploying."""
        changes = {}
        for key in DEFAULTS:
            if key not in values:
                continue
            raw = str(values[key]).strip()
            if not raw.isdigit() or int(raw) < MIN_VALUES[key]:
                raise BusinessError("settings.invalid", key=key)
            changes[key] = int(raw)
        with self.db.transaction():
            current = self.r.settings.all()
            diff = []
            for key, value in changes.items():
                if current.get(key) != str(value):
                    self.r.settings.put(key, value)
                    diff.append(f"{key}: {current.get(key)} -> {value}")
            if diff:
                self.audit.log(actor, "SETTINGS_CHANGED", "; ".join(diff))
        return diff


class ReportService:
    def __init__(self, repos, clock):
        self.r, self.clock = repos, clock

    def period(self, since=None, until=None):
        until = until or self.clock.today()
        since = since or until - timedelta(days=30)
        return since, until

    def overdue(self):
        today = self.clock.today()
        rows = []
        for v in self.r.loans.overdue_views(today):
            d = dict(v)
            d["days_overdue"] = (today - to_date(v["due_date"])).days
            rows.append(d)
        return rows

    def popular(self, since, until):
        return [dict(r) for r in self.r.loans.popular_titles(since, until)]

    def member_activity(self, since, until, include_personal=False):
        """NFR-14: names leave the system only when the Librarian chooses to include them."""
        rows = []
        for r in self.r.loans.member_activity(since, until):
            d = dict(r)
            if not include_personal:
                d["full_name"] = f"Member #{d['member_id']}"
            rows.append(d)
        return rows

    @staticmethod
    def to_csv(rows, columns):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(columns)
        for r in rows:
            w.writerow([r.get(c, "") for c in columns])
        return "﻿" + buf.getvalue()      # BOM so Excel opens Vietnamese text correctly
