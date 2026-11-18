"""Test environment of report 6.1.2: a fresh database per test, the mock payment gateway, the
outbox instead of SMTP, and a fixed clock set to Thursday 08/10/2026.

Fixed test data: M1-M5 and titles T1, T2 exactly as in the report table, plus T3 so that
M2 can have 5 active loans and M5 3 active reservations.
"""
import sqlite3
from datetime import date, timedelta

import pytest
from werkzeug.security import generate_password_hash

from lms import create_app
from lms.catalog.domain import BORROWED, RESERVED, Copy, Title
from lms.circulation.domain import DESK, Loan, Reservation
from lms.common.actor import MEMBER, STAFF, Actor
from lms.finance.domain import DAMAGE, OVERDUE, Fine
from lms.member.domain import ADMINISTRATOR, LIBRARIAN, Member, StaffAccount

TODAY = date(2026, 10, 8)
PIN = "1234"
PASSWORD = "Reader@123"


@pytest.fixture
def app(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "test.sqlite3"), "TESTING": True,
                      "DEMO_DATA": False, "SCHEDULER": False, "CSRF_DISABLED": True,
                      "BASE_URL": "http://localhost"})
    app.extensions["lms"].clock.fix_at(TODAY)
    yield app
    app.extensions["lms"].db.close()


@pytest.fixture
def s(app):
    return app.extensions["lms"]


@pytest.fixture
def client(app):
    return app.test_client()


class Fixture:
    pass


@pytest.fixture
def fx(s):
    """Loads the fixed test data of report 6.1.2 and returns handles to it."""
    r, f = s.repos, Fixture()
    now = s.clock.now()
    pw, pin = generate_password_hash(PASSWORD), generate_password_hash(PIN)
    with s.db.transaction():
        f.librarian = r.staff.add(StaffAccount(None, "Thủ Thư Một", "lib@lms.test", LIBRARIAN,
                                               generate_password_hash("Librarian@123")))
        f.admin = r.staff.add(StaffAccount(None, "Quản Trị", "admin@lms.test", ADMINISTRATOR,
                                           generate_password_hash("Admin@12345")))

        def member(code, name, typ, status="Active"):
            return r.members.add(Member(None, f"U{code}", f"CARD{code}", name, typ,
                                        f"m{code}@lms.test", "SoICT", "0912345678", status, pw, pin))
        f.m1 = member(1, "Nguyễn Văn An", "Student")
        f.m2 = member(2, "Trần Thị Bích", "Student")
        f.m3 = member(3, "Lê Văn Cường", "Lecturer", "Suspended")
        f.m4 = member(4, "Phạm Thị Dung", "Student")
        f.m5 = member(5, "Hoàng Văn Em", "Student")

        f.t1 = r.titles.add(Title(None, "Systems Analysis and Design", "9780470074794", "Alan Dennis",
                                  "Wiley", 2012, "Software engineering", "SDLC and UML"))
        f.t2 = r.titles.add(Title(None, "Object-Oriented Analysis and Design", "9780201895513",
                                  "Grady Booch", "Addison-Wesley", 2007, "Software engineering"))
        f.t3 = r.titles.add(Title(None, "Design Patterns", "9780201633610", "Erich Gamma",
                                  "Addison-Wesley", 1994, "Software engineering"))
        f.c = {}
        for t, prefix, n in ((f.t1, "T1-C", 5), (f.t2, "T2-C", 3), (f.t3, "T3-C", 1)):
            for k in range(1, n + 1):
                f.c[f"{prefix}{k}"] = r.copies.add(Copy(None, t.title_id, f"{prefix}{k}"))

        def lend(m, bc, borrow=TODAY - timedelta(days=7)):
            c = f.c[bc]
            c.status = BORROWED
            r.copies.save(c)
            return r.loans.add(Loan(None, m.member_id, c.copy_id, borrow, borrow + timedelta(days=14), DESK))
        for bc in ("T1-C4", "T1-C5", "T2-C1", "T2-C2", "T3-C1"):
            lend(f.m2, bc)                                   # M2: 5 active loans
        f.m4_loan = lend(f.m4, "T2-C3")                      # T2: all 3 copies borrowed
        old = lend(f.m4, "T1-C2", TODAY - timedelta(days=30))
        old.close(TODAY - timedelta(days=13))
        r.loans.save(old)
        c = f.c["T1-C2"]; c.status = "Available"; r.copies.save(c)
        f.fine_6000 = r.fines.add(Fine(None, f.m4.member_id, old.loan_id, OVERDUE, 6000, now))
        f.fine_30000 = r.fines.add(Fine(None, f.m4.member_id, old.loan_id, DAMAGE, 30000, now))

        f.res_t2 = r.reservations.add(Reservation(None, f.m5.member_id, f.t2.title_id, now - timedelta(days=2)))
        f.res_t1 = r.reservations.add(Reservation(None, f.m5.member_id, f.t1.title_id, now - timedelta(days=3)))
        f.res_t1.make_ready(f.c["T1-C3"].copy_id, now + timedelta(days=2))
        r.reservations.save(f.res_t1)
        c = f.c["T1-C3"]; c.status = RESERVED; r.copies.save(c)
        f.res_t3 = r.reservations.add(Reservation(None, f.m5.member_id, f.t3.title_id, now - timedelta(days=1)))
    f.lib_actor = Actor(STAFF, f.librarian.staff_id, LIBRARIAN, "Thủ Thư Một")
    f.admin_actor = Actor(STAFF, f.admin.staff_id, ADMINISTRATOR, "Quản Trị")
    f.actor = lambda m: Actor(MEMBER, m.member_id, "Reader", m.full_name)
    return f


def login(client, email, password):
    return client.post("/login", data={"email": email, "password": password})


def copy_status(s, barcode):
    return s.repos.copies.find_by_barcode(barcode).status


def count(s, sql, params=()):
    return s.db.scalar(sql, params)


def boom(*_a, **_k):
    raise sqlite3.OperationalError("injected database failure")
