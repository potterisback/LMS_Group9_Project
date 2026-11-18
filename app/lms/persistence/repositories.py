"""Repository pattern (report 4.2.3): all SQL of the application lives here.

Services depend on these classes only; entities contain no SQL. Each repository maps rows to
the entity dataclasses of the business packages. Copy uses optimistic locking: an update that
finds a changed version updates no row and raises StaleCopy.
"""
from datetime import date, datetime

from ..catalog.domain import Copy, Title
from ..circulation.domain import Loan, Reservation
from ..common.formats import to_date, to_datetime
from ..finance.domain import Fine, Payment
from ..member.domain import Member, StaffAccount


class StaleCopy(Exception):
    """Another transaction changed the copy first (optimistic lock, 4.2.3 rule 2)."""


def _iso(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


class _Repo:
    def __init__(self, db):
        self.db = db


# ----------------------------------------------------------------------------- catalog
class TitleRepository(_Repo):
    def _map(self, r):
        return Title(r["title_id"], r["name"], r["isbn"], r["authors"], r["publisher"],
                     r["year"], r["category"], r["description"]) if r else None

    def find(self, title_id):
        return self._map(self.db.one("SELECT * FROM title WHERE title_id = ?", (title_id,)))

    def add(self, t: Title) -> Title:
        cur = self.db.execute(
            "INSERT INTO title (isbn, name, authors, publisher, year, category, description) "
            "VALUES (?,?,?,?,?,?,?)",
            (t.isbn, t.name, t.authors, t.publisher, t.year, t.category, t.description))
        t.title_id = cur.lastrowid
        return t

    def update(self, t: Title):
        self.db.execute(
            "UPDATE title SET isbn=?, name=?, authors=?, publisher=?, year=?, category=?, "
            "description=? WHERE title_id=?",
            (t.isbn, t.name, t.authors, t.publisher, t.year, t.category, t.description, t.title_id))

    def delete(self, title_id):
        self.db.execute("DELETE FROM title WHERE title_id = ?", (title_id,))

    def categories(self):
        return [r[0] for r in self.db.query(
            "SELECT DISTINCT category FROM title WHERE category IS NOT NULL ORDER BY category")]

    def search(self, keyword, criterion, category=None, available_only=False,
               sort="name", page=1, page_size=10):
        """UC001: title, author, subject (category/description) or ISBN; returns (rows, total)."""
        where, params = ["1=1"], []
        if keyword:
            like = f"%{keyword.lower()}%"
            if criterion == "author":
                where.append("lower(t.authors) LIKE ?"); params.append(like)
            elif criterion == "subject":
                where.append("(lower(t.category) LIKE ? OR lower(t.description) LIKE ?)")
                params += [like, like]
            elif criterion == "isbn":
                where.append("replace(t.isbn, '-', '') = ?")
                params.append(keyword.replace("-", "").replace(" ", ""))
            else:
                where.append("lower(t.name) LIKE ?"); params.append(like)
        if category:
            where.append("t.category = ?"); params.append(category)
        order = {"name": "name COLLATE NOCASE", "year": "year DESC",
                 "author": "authors COLLATE NOCASE"}.get(sort, "name COLLATE NOCASE")
        base = (
            "SELECT * FROM (SELECT t.*, "
            "  (SELECT COUNT(*) FROM copy c WHERE c.title_id = t.title_id "
            "     AND c.status NOT IN ('Lost','Withdrawn')) AS total, "
            "  (SELECT COUNT(*) FROM copy c WHERE c.title_id = t.title_id "
            "     AND c.status = 'Available') AS available "
            f"FROM title t WHERE {' AND '.join(where)})"
            + (" WHERE available > 0" if available_only else ""))
        total = self.db.scalar(f"SELECT COUNT(*) FROM ({base})", params)
        rows = self.db.query(f"{base} ORDER BY {order} LIMIT ? OFFSET ?",
                             params + [page_size, (page - 1) * page_size])
        return rows, total

    def count_waiting_reservations(self, title_id, exclude_member_id=None):
        """BR11: Waiting reservations of this title, excluding the renewing member."""
        return self.db.scalar(
            "SELECT COUNT(*) FROM reservation WHERE title_id = ? AND status = 'Waiting' "
            "AND member_id <> ?", (title_id, exclude_member_id or -1))


class CopyRepository(_Repo):
    def _map(self, r):
        return Copy(r["copy_id"], r["title_id"], r["barcode"], r["status"], r["location"],
                    r["version"]) if r else None

    def find(self, copy_id):
        return self._map(self.db.one("SELECT * FROM copy WHERE copy_id = ?", (copy_id,)))

    def find_by_barcode(self, barcode):
        return self._map(self.db.one("SELECT * FROM copy WHERE barcode = ?", (barcode.strip(),)))

    def for_title(self, title_id):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM copy WHERE title_id = ? ORDER BY barcode", (title_id,))]

    def count_available(self, title_id):
        return self.db.scalar(
            "SELECT COUNT(*) FROM copy WHERE title_id = ? AND status = 'Available'", (title_id,))

    def add(self, c: Copy) -> Copy:
        cur = self.db.execute(
            "INSERT INTO copy (title_id, barcode, status, location) VALUES (?,?,?,?)",
            (c.title_id, c.barcode, c.status, c.location))
        c.copy_id = cur.lastrowid
        return c

    def save(self, c: Copy):
        """Optimistic locking: succeeds only if nobody changed the copy since it was read."""
        cur = self.db.execute(
            "UPDATE copy SET status = ?, location = ?, barcode = ?, version = version + 1 "
            "WHERE copy_id = ? AND version = ?",
            (c.status, c.location, c.barcode, c.copy_id, c.version))
        if cur.rowcount != 1:
            raise StaleCopy(c.barcode)
        c.version += 1

    def delete(self, copy_id):
        self.db.execute("DELETE FROM copy WHERE copy_id = ?", (copy_id,))

    def has_history(self, copy_id):
        return self.db.scalar("SELECT COUNT(*) FROM loan WHERE copy_id = ?", (copy_id,)) > 0


# ----------------------------------------------------------------------------- members
class MemberRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        return Member(r["member_id"], r["university_id"], r["card_id"], r["full_name"], r["type"],
                      r["email"], r["faculty"], r["phone"], r["status"], r["password_hash"],
                      r["pin_hash"], r["failed_pin_count"], bool(r["kiosk_locked"]),
                      r["failed_login_count"], to_datetime(r["locked_until"]),
                      r["activation_token"], to_datetime(r["activation_expires"]))

    def find(self, member_id):
        return self._map(self.db.one("SELECT * FROM member WHERE member_id = ?", (member_id,)))

    def find_by_email(self, email):
        return self._map(self.db.one(
            "SELECT * FROM member WHERE lower(email) = lower(?)", (email.strip(),)))

    def find_by_card(self, card_id):
        return self._map(self.db.one("SELECT * FROM member WHERE card_id = ?", (card_id.strip(),)))

    def find_by_university_id(self, uid):
        return self._map(self.db.one("SELECT * FROM member WHERE university_id = ?", (uid.strip(),)))

    def find_by_token(self, token):
        return self._map(self.db.one("SELECT * FROM member WHERE activation_token = ?", (token,)))

    def lookup(self, key):
        """Member ID, card ID or university ID, as typed or scanned at the desk."""
        key = (key or "").strip()
        if not key:
            return None
        r = self.db.one("SELECT * FROM member WHERE card_id = ? OR university_id = ?", (key, key))
        if r is None and key.isdigit():
            r = self.db.one("SELECT * FROM member WHERE member_id = ?", (int(key),))
        return self._map(r)

    def search(self, text, limit=50):
        like = f"%{(text or '').lower()}%"
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM member WHERE lower(full_name) LIKE ? OR lower(email) LIKE ? "
            "OR university_id LIKE ? OR card_id LIKE ? ORDER BY full_name LIMIT ?",
            (like, like, like, like, limit))]

    def add(self, m: Member) -> Member:
        cur = self.db.execute(
            "INSERT INTO member (university_id, card_id, full_name, type, faculty, email, phone, "
            "status, password_hash, pin_hash, activation_token, activation_expires) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (m.university_id, m.card_id, m.full_name, m.type, m.faculty, m.email, m.phone,
             m.status, m.password_hash, m.pin_hash, m.activation_token, _iso(m.activation_expires)))
        m.member_id = cur.lastrowid
        return m

    def save(self, m: Member):
        self.db.execute(
            "UPDATE member SET full_name=?, type=?, faculty=?, email=?, phone=?, status=?, "
            "password_hash=?, pin_hash=?, failed_pin_count=?, kiosk_locked=?, failed_login_count=?, "
            "locked_until=?, activation_token=?, activation_expires=? WHERE member_id=?",
            (m.full_name, m.type, m.faculty, m.email, m.phone, m.status, m.password_hash,
             m.pin_hash, m.failed_pin_count, int(m.kiosk_locked), m.failed_login_count,
             _iso(m.locked_until), m.activation_token, _iso(m.activation_expires), m.member_id))

    def count_active_loans(self, member_id):
        return self.db.scalar(
            "SELECT COUNT(*) FROM loan WHERE member_id = ? AND status = 'Active'", (member_id,))

    def count_active_reservations(self, member_id):
        return self.db.scalar(
            "SELECT COUNT(*) FROM reservation WHERE member_id = ? AND status IN ('Waiting','Ready')",
            (member_id,))

    def has_unpaid_fines(self, member_id):
        return self.db.scalar(
            "SELECT EXISTS (SELECT 1 FROM fine WHERE member_id = ? AND status = 'Unpaid')",
            (member_id,)) == 1


class StaffRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        return StaffAccount(r["staff_id"], r["full_name"], r["email"], r["role"],
                            r["password_hash"], r["status"], r["failed_login_count"],
                            to_datetime(r["locked_until"]))

    def find(self, staff_id):
        return self._map(self.db.one("SELECT * FROM staff_account WHERE staff_id = ?", (staff_id,)))

    def find_by_email(self, email):
        return self._map(self.db.one(
            "SELECT * FROM staff_account WHERE lower(email) = lower(?)", (email.strip(),)))

    def all(self):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM staff_account ORDER BY role, full_name")]

    def add(self, s: StaffAccount) -> StaffAccount:
        cur = self.db.execute(
            "INSERT INTO staff_account (full_name, email, role, password_hash, status) "
            "VALUES (?,?,?,?,?)", (s.full_name, s.email, s.role, s.password_hash, s.status))
        s.staff_id = cur.lastrowid
        return s

    def save(self, s: StaffAccount):
        self.db.execute(
            "UPDATE staff_account SET full_name=?, email=?, role=?, password_hash=?, status=?, "
            "failed_login_count=?, locked_until=? WHERE staff_id=?",
            (s.full_name, s.email, s.role, s.password_hash, s.status, s.failed_login_count,
             _iso(s.locked_until), s.staff_id))

    def count_active_admins(self):
        return self.db.scalar("SELECT COUNT(*) FROM staff_account "
                              "WHERE role = 'Administrator' AND status = 'Active'")


# ----------------------------------------------------------------------------- circulation
class LoanRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        return Loan(r["loan_id"], r["member_id"], r["copy_id"], to_date(r["borrow_date"]),
                    to_date(r["due_date"]), r["channel"], to_date(r["return_date"]),
                    r["renew_count"], r["status"])

    def find(self, loan_id):
        return self._map(self.db.one("SELECT * FROM loan WHERE loan_id = ?", (loan_id,)))

    def active_for_copy(self, copy_id):
        return self._map(self.db.one(
            "SELECT * FROM loan WHERE copy_id = ? AND status = 'Active'", (copy_id,)))

    def add(self, l: Loan) -> Loan:
        cur = self.db.execute(
            "INSERT INTO loan (member_id, copy_id, borrow_date, due_date, channel, status, "
            "renew_count) VALUES (?,?,?,?,?,?,?)",
            (l.member_id, l.copy_id, _iso(l.borrow_date), _iso(l.due_date), l.channel,
             l.status, l.renew_count))
        l.loan_id = cur.lastrowid
        return l

    def save(self, l: Loan):
        self.db.execute(
            "UPDATE loan SET due_date=?, return_date=?, renew_count=?, status=? WHERE loan_id=?",
            (_iso(l.due_date), _iso(l.return_date), l.renew_count, l.status, l.loan_id))

    def member_has_active_loan_for_title(self, member_id, title_id):
        return self.db.scalar(
            "SELECT COUNT(*) FROM loan l JOIN copy c ON c.copy_id = l.copy_id "
            "WHERE l.member_id = ? AND c.title_id = ? AND l.status = 'Active'",
            (member_id, title_id)) > 0

    _VIEW = ("SELECT l.*, c.barcode, c.title_id, t.name AS title_name, t.authors, "
             "m.full_name AS member_name, m.card_id, m.university_id "
             "FROM loan l JOIN copy c ON c.copy_id = l.copy_id "
             "JOIN title t ON t.title_id = c.title_id JOIN member m ON m.member_id = l.member_id ")

    def view(self, loan_id):
        return self.db.one(self._VIEW + "WHERE l.loan_id = ?", (loan_id,))

    def views_for_member(self, member_id, active_only=False):
        cond = "AND l.status = 'Active' " if active_only else ""
        return self.db.query(self._VIEW + f"WHERE l.member_id = ? {cond}"
                             "ORDER BY l.status, l.due_date DESC, l.loan_id DESC", (member_id,))

    def overdue_views(self, today):
        return self.db.query(self._VIEW + "WHERE l.status = 'Active' AND l.due_date < ? "
                             "ORDER BY l.due_date", (_iso(today),))

    def popular_titles(self, since, until, limit=20):
        return self.db.query(
            "SELECT t.title_id, t.name, t.authors, COUNT(*) AS loans FROM loan l "
            "JOIN copy c ON c.copy_id = l.copy_id JOIN title t ON t.title_id = c.title_id "
            "WHERE l.borrow_date BETWEEN ? AND ? GROUP BY t.title_id ORDER BY loans DESC, t.name "
            "LIMIT ?", (_iso(since), _iso(until), limit))

    def member_activity(self, since, until):
        return self.db.query(
            "SELECT m.member_id, m.full_name, m.type, m.faculty, COUNT(l.loan_id) AS loans, "
            "SUM(CASE WHEN l.return_date > l.due_date THEN 1 ELSE 0 END) AS late_returns "
            "FROM member m JOIN loan l ON l.member_id = m.member_id "
            "WHERE l.borrow_date BETWEEN ? AND ? GROUP BY m.member_id ORDER BY loans DESC",
            (_iso(since), _iso(until)))


class ReservationRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        return Reservation(r["reservation_id"], r["member_id"], r["title_id"],
                           to_datetime(r["created_at"]), r["status"], r["held_copy_id"],
                           to_datetime(r["hold_until"]))

    def find(self, reservation_id):
        return self._map(self.db.one(
            "SELECT * FROM reservation WHERE reservation_id = ?", (reservation_id,)))

    def add(self, res: Reservation) -> Reservation:
        cur = self.db.execute(
            "INSERT INTO reservation (member_id, title_id, created_at, status) VALUES (?,?,?,?)",
            (res.member_id, res.title_id, _iso(res.created_at), res.status))
        res.reservation_id = cur.lastrowid
        return res

    def save(self, res: Reservation):
        self.db.execute(
            "UPDATE reservation SET status=?, held_copy_id=?, hold_until=? WHERE reservation_id=?",
            (res.status, res.held_copy_id, _iso(res.hold_until), res.reservation_id))

    def first_waiting(self, title_id):
        return self._map(self.db.one(
            "SELECT * FROM reservation WHERE title_id = ? AND status = 'Waiting' "
            "ORDER BY created_at, reservation_id LIMIT 1", (title_id,)))

    def ready_for_copy(self, copy_id):
        return self._map(self.db.one(
            "SELECT * FROM reservation WHERE held_copy_id = ? AND status = 'Ready'", (copy_id,)))

    def open_for(self, member_id, title_id):
        return self._map(self.db.one(
            "SELECT * FROM reservation WHERE member_id = ? AND title_id = ? "
            "AND status IN ('Waiting','Ready')", (member_id, title_id)))

    def count_open_for_title(self, title_id):
        return self.db.scalar("SELECT COUNT(*) FROM reservation WHERE title_id = ? "
                              "AND status IN ('Waiting','Ready')", (title_id,))

    def queue_position(self, res: Reservation):
        """Number of open reservations of the title created earlier, plus 1 (4.4.2)."""
        return self.db.scalar(
            "SELECT COUNT(*) FROM reservation WHERE title_id = ? AND status IN ('Waiting','Ready') "
            "AND (created_at < ? OR (created_at = ? AND reservation_id < ?))",
            (res.title_id, _iso(res.created_at), _iso(res.created_at), res.reservation_id)) + 1

    def expired_holds(self, now):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM reservation WHERE status = 'Ready' AND hold_until < ?", (_iso(now),))]

    def views_for_member(self, member_id):
        return self.db.query(
            "SELECT r.*, t.name AS title_name, c.barcode AS held_barcode FROM reservation r "
            "JOIN title t ON t.title_id = r.title_id LEFT JOIN copy c ON c.copy_id = r.held_copy_id "
            "WHERE r.member_id = ? ORDER BY CASE WHEN r.status IN ('Waiting','Ready') THEN 0 ELSE 1 END, "
            "r.created_at DESC", (member_id,))


# ----------------------------------------------------------------------------- finance
class FineRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        return Fine(r["fine_id"], r["member_id"], r["loan_id"], r["reason"], r["amount"],
                    to_datetime(r["created_at"]), r["status"])

    def add(self, f: Fine) -> Fine:
        cur = self.db.execute(
            "INSERT INTO fine (member_id, loan_id, reason, amount, status, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (f.member_id, f.loan_id, f.reason, f.amount, f.status, _iso(f.created_at)))
        f.fine_id = cur.lastrowid
        return f

    def save(self, f: Fine):
        self.db.execute("UPDATE fine SET status = ?, amount = ? WHERE fine_id = ?",
                        (f.status, f.amount, f.fine_id))

    def find(self, fine_id):
        return self._map(self.db.one("SELECT * FROM fine WHERE fine_id = ?", (fine_id,)))

    def unpaid_for_member(self, member_id):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM fine WHERE member_id = ? AND status = 'Unpaid' ORDER BY created_at, fine_id",
            (member_id,))]

    def views(self, fine_ids):
        if not fine_ids:
            return []
        marks = ",".join("?" * len(fine_ids))
        return self.db.query(
            "SELECT f.*, t.name AS title_name, c.barcode, l.due_date, l.return_date "
            "FROM fine f JOIN loan l ON l.loan_id = f.loan_id JOIN copy c ON c.copy_id = l.copy_id "
            f"JOIN title t ON t.title_id = c.title_id WHERE f.fine_id IN ({marks}) "
            "ORDER BY f.created_at, f.fine_id", list(fine_ids))

    def for_loan(self, loan_id):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM fine WHERE loan_id = ? ORDER BY fine_id", (loan_id,))]


class PaymentRepository(_Repo):
    def _map(self, r):
        if not r:
            return None
        p = Payment(r["payment_id"], r["member_id"], r["method"], r["amount"], r["status"],
                    to_datetime(r["created_at"]), r["gateway_reference"], r["received_by"],
                    to_datetime(r["completed_at"]))
        p.fine_ids = [x[0] for x in self.db.query(
            "SELECT fine_id FROM payment_fine WHERE payment_id = ? ORDER BY fine_id", (p.payment_id,))]
        return p

    def add(self, p: Payment) -> Payment:
        cur = self.db.execute(
            "INSERT INTO payment (member_id, received_by, method, amount, gateway_reference, status, "
            "created_at, completed_at) VALUES (?,?,?,?,?,?,?,?)",
            (p.member_id, p.received_by, p.method, p.amount, p.gateway_reference, p.status,
             _iso(p.created_at), _iso(p.completed_at)))
        p.payment_id = cur.lastrowid
        for fid in p.fine_ids:
            self.db.execute("INSERT INTO payment_fine (payment_id, fine_id) VALUES (?, ?)",
                            (p.payment_id, fid))
        return p

    def save(self, p: Payment):
        self.db.execute("UPDATE payment SET status = ?, completed_at = ? WHERE payment_id = ?",
                        (p.status, _iso(p.completed_at), p.payment_id))

    def find(self, payment_id):
        return self._map(self.db.one("SELECT * FROM payment WHERE payment_id = ?", (payment_id,)))

    def find_by_reference(self, reference):
        return self._map(self.db.one(
            "SELECT * FROM payment WHERE gateway_reference = ?", (reference,)))

    def pending_online(self):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM payment WHERE method = 'Online' AND status = 'Pending' ORDER BY created_at")]

    def for_member(self, member_id):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM payment WHERE member_id = ? ORDER BY created_at DESC, payment_id DESC",
            (member_id,))]

    def recent(self, limit=50):
        return [self._map(r) for r in self.db.query(
            "SELECT * FROM payment ORDER BY created_at DESC, payment_id DESC LIMIT ?", (limit,))]

    def fine_already_paid_by_other(self, fine_id, payment_id):
        """A fine may belong to at most one Successful payment (4.4.4, checked by the business layer)."""
        return self.db.scalar(
            "SELECT COUNT(*) FROM payment_fine pf JOIN payment p ON p.payment_id = pf.payment_id "
            "WHERE pf.fine_id = ? AND p.status = 'Successful' AND p.payment_id <> ?",
            (fine_id, payment_id)) > 0


# ----------------------------------------------------------------------------- settings, audit
class SettingRepository(_Repo):
    def get(self, key):
        return self.db.scalar("SELECT value FROM setting WHERE key = ?", (key,))

    def all(self):
        return {r["key"]: r["value"] for r in self.db.query("SELECT key, value FROM setting ORDER BY key")}

    def put(self, key, value):
        self.db.execute("INSERT INTO setting (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


class AuditRepository(_Repo):
    def add(self, user_type, user_id, action, details, at):
        self.db.execute(
            "INSERT INTO audit_log (user_type, user_id, action, created_at, details) VALUES (?,?,?,?,?)",
            (user_type, user_id, action, _iso(at), details))

    def recent(self, limit=200, action=None):
        if action:
            return self.db.query("SELECT * FROM audit_log WHERE action = ? "
                                 "ORDER BY entry_id DESC LIMIT ?", (action, limit))
        return self.db.query("SELECT * FROM audit_log ORDER BY entry_id DESC LIMIT ?", (limit,))


class Repositories:
    """All repositories over one Database, handed to the services."""

    def __init__(self, db):
        self.titles = TitleRepository(db)
        self.copies = CopyRepository(db)
        self.members = MemberRepository(db)
        self.staff = StaffRepository(db)
        self.loans = LoanRepository(db)
        self.reservations = ReservationRepository(db)
        self.fines = FineRepository(db)
        self.payments = PaymentRepository(db)
        self.settings = SettingRepository(db)
        self.audit = AuditRepository(db)
