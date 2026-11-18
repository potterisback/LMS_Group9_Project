# Library Management System (IT3120E · Group 9)

Working implementation of the design in **LMS_Full_Report.pdf** (Chapters 3–4). It is a Python/Flask
web application with:
- a reader portal;
- a librarian desk;
- a self-service kiosk;
- administration pages;
- a sandbox payment gateway.

Every one of the 103 test cases in Chapter 6 of the report is automated and passes.

| | |
|---|---|
| Language / framework | Python 3.13 · Flask 3.1 · Jinja2 (server-rendered MVC) |
| Database | SQLite (built in, file `instance/lms.sqlite3`). PostgreSQL 16 scripts are in `sql/postgresql/` |
| Tests | pytest: 211 tests, including all 103 report test cases (TC-UC001-01 … TC-Cross-04) |
| Languages | English / Tiếng Việt (switch in the header) |

## 1. Run it (Windows, macOS, Linux)

You need **Python 3.10 or newer**.

```bash
cd app                                # this folder (contains README.md)
python -m venv .venv                  # optional
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m flask --app lms run         # → http://localhost:5000
```

Shortcuts: `run.bat` on Windows, `./run.sh` on macOS/Linux.

On the first start the app does three things:
1. creates `instance/lms.sqlite3`;
2. applies the migrations in `lms/persistence/migrations/`;
3. loads demo data.

To start again from a clean database, delete the `instance/` folder.

### Demo accounts

| Who | Login | Password / PIN | State |
|---|---|---|---|
| Administrator | admin@lms.local | Admin@12345 | — |
| Librarian | librarian@lms.local | Librarian@123 | — |
| M1 Nguyễn Văn An | an.nv@sis.hust.edu.vn · card LIB000001 | Reader@123 · PIN 1234 | 2 loans, one overdue |
| M2 Trần Thị Bích | bich.tt@sis.hust.edu.vn · LIB000002 | same | 5 loans (limit reached) |
| M3 Lê Văn Cường | cuong.lv@hust.edu.vn · LIB000003 | same | Suspended |
| M4 Phạm Thị Dung | dung.pt@sis.hust.edu.vn · LIB000004 | same | unpaid fines 6,000 + 30,000 VND |
| M5 Hoàng Văn Em | em.hv@sis.hust.edu.vn · LIB000005 | same | 3 reservations, one Ready (T01-C3) |

Copy barcodes look like `T01-C1` (title 1, copy 1). Here is where each one stands:
- `T01-C1`, `T01-C2` and `T05-C1` are Available;
- `T02-C3` is lent to M1 and overdue;
- `T01-C3` is held for M5.

### 10-minute demo walkthrough

1. **Search (UC001, UC002).** Open `/search?q=design` without logging in, then open a title.
2. **Desk borrow (UC008).** Log in as the librarian and go to **Borrow**:
   - scan `LIB000001`, then `T01-C1`, and confirm;
   - try `LIB000002`: refused, loan limit (BR1);
   - try `LIB000004`: refused, unpaid fines (BR5).
3. **Desk return with fine (UC009, UC013).** Go to **Return** and scan `T02-C3`. It is 6 days overdue, so a 12,000 VND fine is created. M5 is waiting for this title, so the copy becomes *Reserved* for M5 and an email goes to the outbox (BR7).
4. **Cash (UC015).** Go to **Fines** and enter `LIB000004`. Received 50,000 → change 14,000 → receipt.
5. **Online payment (UC014).** Log out and log in as M1 (who now has a fine). Go to **My fines → Pay online**. The sandbox gateway lets you pick *success / decline / cancel / timeout / tampered result*.
6. **Kiosk (UC021, UC022).** Open `/kiosk/` and borrow:
   - card `LIB000005`, PIN `1234`, book `T01-C3` (M5's held copy);
   - three wrong PINs lock the kiosk (BR10);
   - 60 s without input ends the session (BR9).
   Return a book without logging in.
7. **Renew / reserve (UC010, UC011).** As a reader, go to **My loans → Renew**. On a title with no free copy, click **Reserve**.
8. **Admin (UC017, UC018).** Log in as the administrator:
   - **Settings**: change the fine rate. It applies at once (NFR-20).
   - **Accounts**, **Audit log**.
   - **Tools**: move the demo date forward so loans become overdue, or run the jobs (pending payments, expired holds).
9. **Emails.** All emails go to the outbox, readable at **/staff/outbox**. The activation link of a newly registered member (UC006) is there.

## 2. Run the tests

```bash
pip install pytest
python -m pytest -q tests                 # 211 passed
python tools/test_report.py               # also writes docs/test-results/lms_test_cases.csv + junit.xml
python tools/perf_search.py               # NFR-01/02 single-machine timing with 50,000 copies
```

The test names carry the report IDs, so `test_TC_UC014_07_tampered_result` is TC-UC014-07. The tests use:
- a fresh database per test;
- the fixed test data M1–M5 / T1–T3 of report 6.1.2;
- a fixed clock at 08/10/2026;
- the mock gateway and the mail outbox.

## 3. Project layout

```
lms/                     application package (create_app in __init__.py)
  web/                   Presentation: reader.py, staff.py, kiosk.py, admin.py (Flask blueprints = controllers)
  templates/, static/    Views (Jinja2), CSS, JS
  catalog/ member/ circulation/ finance/ admin/   Business: <pkg>/service.py = Facade, <pkg>/domain.py = entities
  rules/                 LendingRules (BR1–BR12 read from the setting table)
  persistence/           Repositories + SQL migrations (V1 = report Appendix A, V2 = additions)
  integration/           Payment gateway adapter (HMAC), mail adapter, NotificationService (Observer)
  security/ common/ i18n/  cross-cutting: auth/roles/CSRF/session timeout, DB transactions, event bus, clock, EN/VI texts
  services.py            composition root (wires everything)
tests/                   pytest suite (one file per use case + cross-cutting, DB, architecture, i18n)
sql/postgresql/          01_schema.sql (Appendix A) · 02_implementation_additions.sql · 03_sample_data.sql
sql/sqlite/              the migrations used by the app + sample data
docs/diagrams/           Mermaid / Graphviz sources (src/) rendered to png/ and svg/
docs/screenshots/        screens of the running application
docs/test-results/       lms_test_cases.csv, junit.xml
tools/                   test report, performance check, sample-data export
```

## 4. Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `LMS_DB` | `instance/lms.sqlite3` | database file |
| `LMS_DEMO_DATA` | `1` | load demo data into an empty database |
| `LMS_PROFILE` | `dev` | `prod` hides demo tools and sets secure cookies |
| `LMS_SECRET_KEY` | dev value | **set in production** |
| `LMS_GATEWAY` / `LMS_GATEWAY_KEY` / `LMS_GATEWAY_URL` | `mock` | payment gateway adapter |
| `LMS_MAIL_MODE` | `outbox` | `smtp` with `LMS_SMTP_HOST/PORT/USER/PASSWORD` |
| `LMS_SCHEDULER` | `1` | background jobs every 60 s |

Production (report 5.2) runs behind gunicorn and nginx (HTTPS):

```bash
LMS_PROFILE=prod LMS_DEMO_DATA=0 gunicorn "lms:create_app()"
flask --app lms create-admin
```

## 5. Known limits (honest list)

- **PostgreSQL.** The application runs on SQLite. The PostgreSQL scripts were loaded and checked on PostgreSQL 16, but there is no PostgreSQL driver or adapter in the code.
- **Payment gateway.** The real gateway adapter is a template (`GatewayAdapter`). Every UC014 flow is tested against the mock gateway.
- **Not done.** These parts of 6.1.4 were not performed:
  - JMeter load tests with 100 users;
  - OWASP ZAP scan;
  - WCAG audit;
  - usability tests with real users.
  `tools/perf_search.py` gives single-user timings only.
- **Not built.** Password self-reset (UC005) and a managed category list (UC003).
