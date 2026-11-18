"""Demonstration data (development profile only). It follows the fixed test data of report
6.1.2 (members M1-M5, titles T1 and T2) and adds a small catalog for searching.

Accounts (password / kiosk PIN):
  admin@lms.local        Admin@12345        Administrator
  librarian@lms.local    Librarian@123      Librarian
  an.nv@sis.hust.edu.vn  Reader@123 / 1234  M1 Nguyen Van An, card LIB000001
  bich.tt@sis.hust.edu.vn                   M2 Tran Thi Bich (5 active loans), card LIB000002
  cuong.lv@hust.edu.vn                      M3 Le Van Cuong (Suspended), card LIB000003
  dung.pt@sis.hust.edu.vn                   M4 Pham Thi Dung (unpaid fines 6,000 + 30,000), card LIB000004
  em.hv@sis.hust.edu.vn                     M5 Hoang Van Em (3 reservations), card LIB000005
All readers use password Reader@123 and PIN 1234.
"""
from datetime import timedelta

from werkzeug.security import generate_password_hash

from .catalog.domain import BORROWED, Copy, Title
from .circulation.domain import DESK, Loan, Reservation
from .finance.domain import DAMAGE, OVERDUE, Fine
from .member.domain import ADMINISTRATOR, LIBRARIAN, Member, StaffAccount

TITLES = [
    ("9780470074794", "Systems Analysis and Design", "Alan Dennis, Barbara Haley Wixom, Roberta M. Roth",
     "Wiley", 2012, "Software engineering", "Classic textbook on the SDLC, UML and object-oriented analysis."),
    ("9780201895513", "Object-Oriented Analysis and Design with Applications", "Grady Booch",
     "Addison-Wesley", 2007, "Software engineering", "Object-oriented methods and UML."),
    ("9780201633610", "Design Patterns: Elements of Reusable Object-Oriented Software",
     "Erich Gamma, Richard Helm, Ralph Johnson, John Vlissides", "Addison-Wesley", 1994,
     "Software engineering", "The Gang of Four catalogue of design patterns."),
    ("9780321125217", "Domain-Driven Design", "Eric Evans", "Addison-Wesley", 2003, "Software engineering",
     "Tackling complexity in the heart of software."),
    ("9780132350884", "Clean Code", "Robert C. Martin", "Prentice Hall", 2008, "Software engineering",
     "A handbook of agile software craftsmanship."),
    ("9780262033848", "Introduction to Algorithms", "Thomas H. Cormen, Charles E. Leiserson", "MIT Press",
     2009, "Computer science", "Algorithms and data structures."),
    ("9781449373320", "Designing Data-Intensive Applications", "Martin Kleppmann", "O'Reilly", 2017,
     "Databases", "Reliable, scalable and maintainable systems."),
    ("9780073523323", "Database System Concepts", "Abraham Silberschatz, Henry F. Korth, S. Sudarshan",
     "McGraw-Hill", 2010, "Databases", "Relational databases, SQL and transactions."),
    ("9780134685991", "Effective Java", "Joshua Bloch", "Addison-Wesley", 2018, "Programming",
     "Best practices for the Java platform."),
    ("9781593279288", "Python Crash Course", "Eric Matthes", "No Starch Press", 2019, "Programming",
     "A hands-on introduction to programming."),
    ("9786046789123", "Giáo trình Cấu trúc dữ liệu và Giải thuật", "Nguyễn Đức Nghĩa",
     "NXB Bách Khoa Hà Nội", 2013, "Computer science", "Giáo trình tiếng Việt (UTF-8, NFR-17)."),
    ("9786049876543", "Vi sinh vật học thực phẩm", "Trần Liên Hà", "NXB Khoa học và Kỹ thuật", 2007,
     "Food technology", "Vi sinh vật trong công nghệ thực phẩm."),
]


def load_demo_data(s):
    db, r = s.db, s.repos
    if db.scalar("SELECT COUNT(*) FROM staff_account") > 0:
        return
    today, now = s.clock.today(), s.clock.now()
    pw_reader, pin = generate_password_hash("Reader@123"), generate_password_hash("1234")
    with db.transaction():
        r.staff.add(StaffAccount(None, "Đỗ Minh Quản Trị", "admin@lms.local", ADMINISTRATOR,
                                 generate_password_hash("Admin@12345")))
        lib = r.staff.add(StaffAccount(None, "Nguyễn Thị Thủ Thư", "librarian@lms.local", LIBRARIAN,
                                       generate_password_hash("Librarian@123")))
        titles = [r.titles.add(Title(None, n, i, a, p, y, c, d)) for i, n, a, p, y, c, d in TITLES]
        t1, t2 = titles[0], titles[1]
        copies = {}
        for idx, t in enumerate(titles):
            n = 5 if idx == 0 else 3 if idx == 1 else 2
            for k in range(1, n + 1):
                bc = f"T{idx + 1:02d}-C{k}"
                copies[bc] = r.copies.add(Copy(None, t.title_id, bc, "Available", f"Shelf {chr(65 + idx % 6)}{k}"))

        def member(uid, name, typ, email, faculty, status="Active", card=None):
            return r.members.add(Member(None, uid, card, name, typ, email, faculty, "0912345678", status,
                                        pw_reader, pin))
        m1 = member("20200001", "Nguyễn Văn An", "Student", "an.nv@sis.hust.edu.vn", "SoICT", card="LIB000001")
        m2 = member("20200002", "Trần Thị Bích", "Student", "bich.tt@sis.hust.edu.vn", "SoICT", card="LIB000002")
        m3 = member("GV0003", "Lê Văn Cường", "Lecturer", "cuong.lv@hust.edu.vn", "SoICT", "Suspended", "LIB000003")
        m4 = member("20200004", "Phạm Thị Dung", "Student", "dung.pt@sis.hust.edu.vn", "SBFT", card="LIB000004")
        m5 = member("20200005", "Hoàng Văn Em", "Student", "em.hv@sis.hust.edu.vn", "SBFT", card="LIB000005")

        def lend(m, bc, days_ago, due_in=None):
            c = copies[bc]
            c.status = BORROWED
            r.copies.save(c)
            borrow = today - timedelta(days=days_ago)
            due = borrow + timedelta(days=14) if due_in is None else today + timedelta(days=due_in)
            return r.loans.add(Loan(None, m.member_id, c.copy_id, borrow, due, DESK))

        # T2: all 3 copies borrowed -> can be reserved; T1 copy C3 is held for M5
        lend(m2, "T02-C1", 5); lend(m2, "T02-C2", 6); lend(m1, "T02-C3", 20)        # M1 loan overdue by 6 days
        lend(m1, "T03-C2", 2)
        for bc in ("T01-C4", "T01-C5", "T03-C1"):
            lend(m2, bc, 3)
        # M4: a returned overdue loan with two unpaid fines (6,000 + 30,000)
        old = lend(m4, "T04-C1", 30)
        old.close(today - timedelta(days=13))
        r.loans.save(old)
        c = copies["T04-C1"]; c.status = "Available"; r.copies.save(c)
        r.fines.add(Fine(None, m4.member_id, old.loan_id, OVERDUE, 6000, now - timedelta(days=13)))
        r.fines.add(Fine(None, m4.member_id, old.loan_id, DAMAGE, 30000, now - timedelta(days=13)))
        # M5: 3 active reservations, first in the queue for T2, and a Ready hold on T1 copy C3
        r.reservations.add(Reservation(None, m5.member_id, t2.title_id, now - timedelta(days=2)))
        held = r.reservations.add(Reservation(None, m5.member_id, t1.title_id, now - timedelta(days=4)))
        held.make_ready(copies["T01-C3"].copy_id, now + timedelta(days=2))
        r.reservations.save(held)
        c = copies["T01-C3"]; c.status = "Reserved"; r.copies.save(c)
        r.reservations.add(Reservation(None, m5.member_id, titles[2].title_id, now - timedelta(days=1)))
        s.audit.log(None, "DEMO_DATA", "demonstration data loaded")
