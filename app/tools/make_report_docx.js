// Generates LMS_Report_Update_Ch5-6.docx: revised Chapters 5 and 6 of LMS_Full_Report.pdf.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, HeadingLevel,
  AlignmentType, WidthType, ShadingType, BorderStyle, LevelFormat, PageBreak, Footer, PageNumber,
  TableOfContents, Header,
} = require("docx");

const ROOT = process.argv[2];               // build/lms
const OUT = process.argv[3];
const IMG = (p) => fs.readFileSync(path.join(ROOT, p));

const FONT = "Arial";
const W = 9026;                              // A4 content width with 1-inch margins (DXA)

// ---------------------------------------------------------------- helpers
const run = (t, o = {}) => new TextRun({ text: t, font: FONT, ...o });
function rich(text, o = {}) {
  // **bold** and `code` inline markup
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean);
  return parts.map((s) => s.startsWith("**") ? run(s.slice(2, -2), { bold: true, ...o })
    : s.startsWith("`") ? new TextRun({ text: s.slice(1, -1), font: "Consolas", size: 19, ...o })
      : run(s, o));
}
const P = (text, o = {}) => new Paragraph({ children: rich(text), spacing: { after: 120, line: 276 }, ...o });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t)] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [run(t)] });
const bullet = (t, level = 0) => new Paragraph({ numbering: { reference: "bullets", level }, children: rich(t), spacing: { after: 60 } });
const num = (t, ref = "nums") => new Paragraph({ numbering: { reference: ref, level: 0 }, children: rich(t), spacing: { after: 60 } });
const code = (lines) => lines.map((l, i) => new Paragraph({
  children: [new TextRun({ text: l || " ", font: "Consolas", size: 15 })],
  spacing: { after: 0, line: 240 },
  shading: { type: ShadingType.CLEAR, fill: "F3F4F6", color: "auto" },
  indent: { left: 120 },
}));
const caption = (t) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
  children: [run(t, { italics: true, size: 18, color: "555555" })] });

const border = { style: BorderStyle.SINGLE, size: 4, color: "B0B7C3" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const cell = (t, i, head, fill) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: { type: ShadingType.CLEAR, fill: head ? "1E4E8C" : (fill || "FFFFFF"), color: "auto" },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({ spacing: { after: 0 },
      children: rich(line, head ? { bold: true, color: "FFFFFF", size: 18 } : { size: 18 }) })),
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: header.map((h, i) => cell(h, i, true)) }),
      ...rows.map((r, k) => new TableRow({ children: r.map((c, i) => cell(c, i, false,
        opts.status && /Passed|Closed|Done|Met|pass/i.test(r[r.length - 1]) && i === r.length - 1 ? "E6F4EA"
          : opts.status && /Not run|Open|Partly/i.test(r[r.length - 1]) && i === r.length - 1 ? "FEF7E0"
            : (k % 2 ? "F8F9FB" : "FFFFFF"))) }))],
  });
}
const gap = () => new Paragraph({ children: [], spacing: { after: 120 } });
function image(file, widthPx, w, h) {
  const height = Math.round(widthPx * h / w);
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 0 },
    children: [new ImageRun({ type: "png", data: IMG(file), transformation: { width: widthPx, height },
      altText: { title: path.basename(file), description: path.basename(file), name: path.basename(file) } })] });
}
const pageBreak = () => new Paragraph({ children: [new PageBreak()] });

// ---------------------------------------------------------------- content
const body = [];

// Title page
body.push(
  new Paragraph({ spacing: { before: 2400, after: 200 }, alignment: AlignmentType.CENTER,
    children: [run("HANOI UNIVERSITY OF SCIENCE AND TECHNOLOGY", { bold: true, size: 24, color: "1E4E8C" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 1200 },
    children: [run("IT3120E Systems Analysis and Design · Group 9", { size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [run("Library Management System", { bold: true, size: 48 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [run("Report update: Implementation, Deployment and Test Results", { size: 30 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 1600 },
    children: [run("Revised Chapters 5 and 6 · status of Appendix B · screenshots", { size: 22, color: "555555" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("Version 2 · 18/11/2026", { size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120 },
    children: [run("Replaces Chapters 5 and 6 of LMS_Full_Report.pdf (version 1, 08/10/2026). Chapters 1–4 and Appendix A are unchanged.", { size: 18, italics: true, color: "555555" })] }),
  pageBreak(),
  new Paragraph({ children: [run("Contents", { bold: true, size: 32 })], spacing: { after: 200 } }),
  new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  P("(Right-click the table and choose Update Field in Word to fill in page numbers.)", {}),
  pageBreak(),
);

// How to merge
body.push(
  H1("How to use this update"),
  P("Version 1 of the report was written before any code existed: Chapter 5 was an implementation plan and Chapter 6 listed 103 test cases with the result \"Not run\". The group has now built the application and run the tests. This document contains the replacement text."),
  table(["Report v1 section", "Action", "Source in this document"], [
    ["5 Implementation and Deployment (5.0–5.2)", "Replace", "Chapter 5"],
    ["6.1.1–6.1.2 Strategy, environment", "Replace", "6.1"],
    ["6.1.3 Functional test cases (tables)", "Keep the tables; change the result column to Passed", "6.2 and lms_test_cases.csv"],
    ["6.1.4–6.1.6", "Add the results columns", "6.3–6.5"],
    ["6.2.2 Results so far", "Replace", "6.6"],
    ["6.2.4–6.2.5", "Replace", "6.7–6.8"],
    ["7.1 table, rows 5 and 6", "Replace “plan” with “implemented and tested”", "Chapter 7 note"],
    ["Appendix B", "Replace with the status table", "Appendix B"],
    ["—", "New appendix", "Appendix C Screenshots, Appendix D Delivered files"],
  ], [3000, 3326, 2700]),
  gap(),
  P("The design chapters (3 and 4) did not change. Report v1 deliberately kept technology out of the design (5.0, last paragraph), and that is why the change of technology described in 5.0 needed no change in Chapter 4. The only additions to the design are listed in 5.4."),
  pageBreak(),
);

// ---------------------------------------------------------------- Chapter 5
body.push(
  H1("5 Implementation and Deployment"),
  P("**Status.** The system is implemented as one Python web application (about 4,600 lines of Python, 42 page templates) and tested with an automated suite of 211 tests. Every one of the 103 test cases of Chapter 6 passes (Chapter 6). All 22 use cases have working screens. Ten of them follow the full specifications of Chapter 3. The other twelve follow the short descriptions and are tested by 25 additional tests (6.2.3)."),
  H2("5.0 Technology decisions (revised)"),
  P("Version 1 chose Java 21 with Spring Boot. When the build started, the development environment could not reach the Maven Central repository. No Java library could be downloaded, so a Spring Boot project could not be compiled. Python 3 and the Flask framework were available. The group switched to them so that the system could be built and every test actually run, which was the main open point of the report (B.1.3, B.4.2). The table compares the plan with the implementation."),
  table(["Area", "Planned (v1)", "Implemented (v2)", "Effect on the design"], [
    ["Language", "Java 21", "Python 3.13 (works on 3.10+)", "None: classes, operations and packages of 4.2–4.3 map 1:1 to Python classes and modules"],
    ["Framework", "Spring Boot 3, Spring MVC", "Flask 3.1 (blueprints = controllers)", "MVC of 4.2.1 kept: controller → facade → view"],
    ["Pages", "Thymeleaf", "Jinja2 templates, server-rendered", "Same: no separate front-end build"],
    ["Persistence", "Spring Data JPA, PostgreSQL 16", "Hand-written Repository classes (SQL) on SQLite 3; PostgreSQL scripts kept and verified", "Repository pattern of 4.2.3 kept; entities contain no SQL"],
    ["Schema", "Flyway, V1__schema.sql", "Own migration runner (schema_version table), V1 = Appendix A, V2 = additions", "Same schema, same constraints and partial unique indexes"],
    ["Transactions", "@Transactional", "Database.transaction() context manager, BEGIN IMMEDIATE, rollback on any error", "NFR-06 all-or-nothing, tested by fault injection"],
    ["Optimistic locking", "@Version", "copy.version checked in UPDATE … WHERE version = ?", "Same rule"],
    ["Events (Observer)", "@TransactionalEventListener(AFTER_COMMIT)", "EventBus; events are dispatched only after COMMIT", "Same rule: a mail failure cannot undo a return"],
    ["Security", "Spring Security, BCrypt", "Session login, werkzeug salted scrypt hashes, role decorator, CSRF token, 30-min idle timeout", "NFR-09/10/11 kept"],
    ["Mail", "Spring Mail", "Adapter with two implementations: Outbox (dev/test) and SMTP", "Adapter pattern"],
    ["Scheduling", "@Scheduled", "Background thread every 60 s + CLI command run-jobs", "UC014 E4 and BR7 jobs"],
    ["Tests", "JUnit 5, MockMvc, Testcontainers, JMeter", "pytest, Flask test client, fresh database per test; single-machine timing script", "See 6.1.1"],
  ], [1500, 2000, 2700, 2826]),
  gap(),
  P("**Consequences.** (1) PostgreSQL is not used at run time. The application runs on SQLite, which supports the same CHECK constraints and partial unique indexes (this answers B.3.2). The PostgreSQL scripts in sql/postgresql/ were loaded into PostgreSQL 16 together with the sample data, but the application has no PostgreSQL driver yet. (2) SQLite allows one writer at a time. That is enough for a course demonstration and a small library. For the 100 simultaneous users of NFR-03 the target remains PostgreSQL (5.2.2)."),

  H2("5.1 Source code structure"),
  H3("5.1.1 Source tree (implemented)"),
  P("The packages follow the function groups of the package diagram (Chapter 3). Within each group the layers of 4.1 are separate files: service.py is the Facade (control classes), and domain.py holds the entities."),
  ...code([
    "lms/                               application package; create_app() in __init__.py",
    "  services.py                      composition root: creates and wires every object",
    "  web/          reader.py staff.py kiosk.py admin.py helpers.py      Presentation (controllers)",
    "  templates/    base.html, reader/, staff/, kiosk/, admin/, mock/    Views (Jinja2)",
    "  static/       css/app.css, js/app.js",
    "  catalog/      service.py (CatalogService)       domain.py (Title, Copy + state table)",
    "  member/       service.py (MemberService)        domain.py (Member, StaffAccount)",
    "  circulation/  service.py (CirculationService)   domain.py (Loan, Reservation)",
    "  finance/      service.py (FinePaymentService)   domain.py (Fine, Payment)  fine_calculator.py",
    "  admin/        service.py (AccountService, SettingsService, ReportService)",
    "  rules/        lending_rules.py (LendingRules: BR values read from the setting table)",
    "  persistence/  repositories.py (10 repositories)  migrations/V1__schema.sql, V2__…sql",
    "  integration/  payment.py (gateway adapter, HMAC)  mail.py  notification.py  mock_gateway_web.py",
    "  security/     auth.py (AuthService)  web.py (login, roles, CSRF, idle timeout)",
    "  common/       db.py  events.py  clock.py  errors.py  actor.py  formats.py",
    "  i18n/         messages.py (about 330 texts, English and Vietnamese)",
    "tests/          17 test files, 211 tests",
    "sql/            postgresql/ (01 schema = Appendix A, 02 additions, 03 sample data), sqlite/",
    "docs/           diagrams/ (sources + PNG/SVG), screenshots/, test-results/",
    "tools/          test_report.py  perf_search.py  export_sample_data.py",
  ]),
  gap(),
  image("docs/diagrams/png/02_layers.png", 600, 2279, 1158),
  caption("Figure 5.1 Layers of 4.1 mapped to the implemented packages"),

  H3("5.1.2 Mapping of the design to the code"),
  table(["Design element (Chapter 4)", "Code", "Notes"], [
    ["Boundary class, e.g. BorrowBookPage", "templates/staff/borrow.html + web/staff.py (borrow, borrow_check, borrow_confirm)", "Controller validates the input format, calls one facade method per step and chooses the view"],
    ["Control class, e.g. CirculationService", "circulation/service.py · CirculationService", "One public method per operation of the sequence diagrams: start_borrow, check_copy, confirm_borrow, preview_return, confirm_return, preview_renew, confirm_renew, preview_reserve, confirm_reserve …"],
    ["Entity class, e.g. Loan", "circulation/domain.py · Loan (dataclass)", "Holds its own rules: is_overdue, overdue_days, renew, close; no database access"],
    ["Persistent class (4.2.3)", "persistence/repositories.py · LoanRepository …", "Services use repositories only; SQL is only here"],
    ["Facade and DTO (4.2.2)", "Service methods return dicts, small dataclasses (Eligibility, CopyCheck, ReturnResult, FineList, CashResult)", "Templates do not change entities"],
    ["Strategy (4.2.4)", "finance/fine_calculator.py · FineCalculator with OverdueFineRule, DamageFeeRule, LostCopyFeeRule", "A new fee type is a new rule class"],
    ["Adapter (4.2.4)", "integration/payment.py · PaymentGateway (abstract), MockPaymentGateway, GatewayAdapter", "Chosen by LMS_GATEWAY; results are signed with HMAC-SHA256"],
    ["Observer (4.2.4)", "common/events.py EventBus; CopyReadyEvent, PaymentCompletedEvent; integration/notification.py", "Dispatched after COMMIT only"],
    ["State (Copy state diagram)", "catalog/domain.py · TRANSITIONS table; Copy.mark_borrowed() …", "Illegal transition → IllegalCopyTransition → \"copy not available\""],
    ["Payment state diagram", "finance/domain.py · Payment._finish()", "Final states never change (NFR-07)"],
    ["Transactions (NFR-06)", "common/db.py · Database.transaction()", "BEGIN IMMEDIATE; any exception rolls back"],
    ["Optimistic locking", "CopyRepository.save(): UPDATE … WHERE version = ?", "Conflict → error.concurrent; tested with two threads (TC-UC008-13)"],
    ["Database constraints (4.4.4)", "persistence/migrations/V1__schema.sql", "Same CHECKs and partial unique indexes as Appendix A"],
    ["Business rule values", "rules/lending_rules.py reads the setting table on every use", "Changed through UC018 without restart (NFR-20)"],
    ["Time", "common/clock.py · AppClock, zone UTC+07 (Asia/Ho_Chi_Minh)", "Tests fix the clock at 08/10/2026; demo tools can move the date"],
    ["Money", "int VND everywhere; formats.vnd() → \"36,000 VND\"", "No floating point"],
    ["Languages (NFR-17)", "i18n/messages.py: key → (English, Vietnamese)", "No text typed into templates; test_i18n checks completeness"],
    ["Audit log (NFR-13)", "AuditRepository.add() called by services", "About 40 action types, e.g. LOAN_CREATED, PAYMENT_CASH, SETTINGS_CHANGED, ACCESS_DENIED"],
  ], [2300, 3300, 3426]),

  H3("5.1.3 Keeping the layering"),
  P("The rules of v1 5.1.3 are checked by an automated architecture test (tests/test_architecture.py, 44 checks, all passing). The test reads the import statements of every module:"),
  num("Modules in web/ never import persistence, integration or sqlite3. They call facades only."),
  num("Business, persistence, integration and common modules never import web/ or Flask. The one exception is the sandbox gateway pages, which are not part of the library system."),
  num("Repositories never call services or adapters."),
  num("domain.py modules are framework-free: no Flask, no SQL, no persistence."),
  num("Every business package has a service.py facade."),
  P("When the test was first run, it found one violation. The gateway return page in web/reader.py built a GatewayResult from the integration layer itself. The fix moved this into a facade method, FinePaymentService.handle_gateway_return() (defect D4 in 6.8)."),

  H3("5.1.4 Deployed components"),
  image("docs/diagrams/png/03_deployment.png", 600, 2173, 1004),
  caption("Figure 5.2 Deployment as tested (left) and target production (right)"),

  H3("5.1.5 Build order followed"),
  P("The build followed the order planned in v1 5.1.5, test-first by use case: (1) schema, domain and repositories with unit tests for UC013 and the state machines; (2) UC001, UC006; (3) UC008, UC009 with fault injection and concurrency; (4) UC010, UC011; (5) UC014 with the mock gateway, UC015; (6) UC021, UC022 kiosk; (7) the twelve remaining use cases, administration and reports; (8) cross-cutting, database, architecture and language tests."),

  H2("5.2 Deployment"),
  H3("5.2.1 Development and demonstration environment (used for all results)"),
  table(["Item", "Value"], [
    ["Runtime", "Python 3.13.18, Flask 3.1.3, Werkzeug 3.1.9, Jinja2 3.1.6, pytest 9.1.1"],
    ["Database", "SQLite 3 file instance/lms.sqlite3 (created and migrated at first start)"],
    ["External systems", "Mock payment gateway pages (/mock-gateway/…), email outbox (/staff/outbox)"],
    ["Start", "pip install -r requirements.txt, then python -m flask --app lms run (or run.bat / run.sh)"],
    ["Demo data", "Members M1–M5, librarian, administrator, 12 titles, 28 copies (README)"],
  ], [2200, 6826]),
  gap(),
  H3("5.2.2 Production-like environment (target)"),
  P("Unchanged in purpose from v1. Concretely: Linux server, gunicorn running create_app(), nginx in front for HTTPS (NFR-11), PostgreSQL 16 loaded from sql/postgresql/01–02, a real payment gateway sandbox through GatewayAdapter, and the university SMTP server. Running on PostgreSQL needs a database adapter (psycopg) behind the Database class. This is the main remaining technical task (Chapter 7)."),
  H3("5.2.3 Configuration and secrets"),
  P("All settings are environment variables, so no secret is in the source code: LMS_SECRET_KEY, LMS_DB, LMS_PROFILE (dev | prod), LMS_GATEWAY, LMS_GATEWAY_KEY, LMS_GATEWAY_URL, LMS_MAIL_MODE (outbox | smtp), LMS_SMTP_HOST/PORT/USER/PASSWORD, LMS_DEMO_DATA, LMS_SCHEDULER. The prod profile turns on secure cookies and turns off the demo tools."),
  H3("5.2.4 Deployment steps"),
  num("Install Python 3.10+ and the requirements.", "steps"),
  num("Set the environment variables (5.2.3); LMS_DEMO_DATA=0 in production.", "steps"),
  num("Start the application once: migrations V1 and V2 are applied automatically (schema_version table).", "steps"),
  num("Create the first administrator: flask --app lms create-admin.", "steps"),
  num("Check: open /health (returns {\"status\":\"UP\"}) and run the smoke tests of 6.5.", "steps"),
  H3("5.2.5 Runtime checks and jobs"),
  P("/health answers UP when the database responds (NFR-05 monitoring). The background job runs every 60 seconds. It asks the gateway about payments that are still Pending (UC014 E4), expires Ready reservations after the 3-day hold, and passes the copy to the next reader (BR7). The same job runs with flask --app lms run-jobs, or from the administrator's Tools page."),

  H2("5.3 Screens"),
  P("Appendix C shows the main screens of the running system: search, title details, desk borrow and return, cash payment, member account, reports, settings, audit log, the reader's fines and the sandbox gateway, the payment result, the Vietnamese interface, the kiosk, and the phone layout. They follow the sketches of 4.5."),

  H2("5.4 Decisions taken during implementation"),
  table(["Topic", "Decision", "Where"], [
    ["Activation token (B.3.1)", "Columns member.activation_token (unique) and activation_expires; link valid 7 days; Librarian can resend", "Migration V2, MemberService"],
    ["Damage and lost-copy fees (BR8)", "Settings damage_fee_vnd = 30,000 and lost_fee_vnd = 150,000, editable in UC018", "Migration V2, LostCopyFeeRule"],
    ["Hash length", "werkzeug scrypt hashes need about 160 characters; columns widened to 200", "V1 (SQLite), 02_implementation_additions.sql"],
    ["Kiosk return condition", "The kiosk cannot judge damage: condition is always Unchecked, no damage fee (TC-UC022-09)", "CirculationService.confirm_return"],
    ["Session timeouts", "Web: 30 minutes idle, checked on the server with the application clock; kiosk: 60 s (BR9) in the kiosk controller", "security/web.py, web/kiosk.py"],
    ["Wrong PINs and passwords", "The counter is committed even though the login fails (otherwise the rollback would erase it)", "MemberService.kiosk_authenticate, AuthService"],
    ["Unknown gateway reference", "Logged as PAYMENT_FLAGGED in its own transaction, then refused", "FinePaymentService"],
    ["Reports and privacy (NFR-14)", "Reports and CSV exports show “Member #id” unless the librarian ticks “include personal data”", "ReportService"],
    ["Categories (B.3.3)", "Free text; the search filter lists the categories in use; no managed list yet", "CatalogService.categories"],
  ], [2200, 4826, 2000]),
  pageBreak(),
);

// ---------------------------------------------------------------- Chapter 6
const ucRows = [
  ["UC001 Search Catalog", "9", "9", "9", "0"], ["UC006 Register Member", "7", "7", "7", "0"],
  ["UC008 Borrow Book (desk)", "13", "13", "13", "0"], ["UC009 Return Book (desk)", "8", "8", "8", "0"],
  ["UC010 Renew Loan", "9", "9", "9", "0"], ["UC011 Reserve Book", "7", "7", "7", "0"],
  ["UC013 Calculate Fine (unit)", "6", "6", "6", "0"], ["UC014 Pay Fine Online", "9", "9", "9", "0"],
  ["UC015 Record Cash Payment", "10", "10", "10", "0"], ["UC021 Self-Service Borrow", "12", "12", "12", "0"],
  ["UC022 Self-Service Return", "9", "9", "9", "0"], ["Cross-cutting (TC-Cross-01..04)", "4", "4", "4", "0"],
  ["**Total**", "**103**", "**103**", "**103**", "**0**"],
];
body.push(
  H1("6 Testing and Evaluation"),
  H2("6.1 Test strategy and environment as executed"),
  P("The strategy of v1 6.1.1 was followed: every test case of 6.1.3 was automated under its own ID. For example, test_TC_UC014_07_tampered_result in tests/test_uc014_pay_online.py is TC-UC014-07. The tools changed with the technology:"),
  table(["Level", "Planned tool", "Tool used", "How"], [
    ["Unit", "JUnit 5, Mockito, fixed Clock", "pytest", "FineCalculator, Copy/Payment state machines, Loan rules, PIN lock — no database"],
    ["Integration", "Spring Boot test + Testcontainers PostgreSQL", "pytest + real SQLite database per test", "Services with repositories, constraints, transactions; fault injection replaces a repository method with one that raises a database error"],
    ["System", "MockMvc, Playwright", "Flask test client (full HTTP request → controller → service → database → HTML)", "Desk, reader portal, kiosk and gateway pages driven as a user would; Playwright used for the screenshots"],
    ["Concurrency", "—", "Two threads borrowing the same copy", "TC-UC008-13: exactly one loan, the other gets error.concurrent"],
    ["Architecture", "ArchUnit", "tests/test_architecture.py (AST import analysis)", "Rules of 5.1.3"],
    ["Language", "manual", "tests/test_i18n.py", "Every text key used in code and templates exists in English and Vietnamese with the same placeholders"],
  ], [1400, 2200, 2400, 3026]),
  gap(),
  P("**Environment (v1 6.1.2).** Each test gets a new database file with migrations V1 and V2, the mock gateway, the mail outbox and a clock fixed at Thursday 08/10/2026 08:00 (UTC+7). Test data are M1–M5, T1 and T2 exactly as in the v1 table. T3 (one copy) was added so that M2 can have five loans and M5 three reservations. Where v1 put copy C3 \"reserved for M1\" (TC-UC021-03), the fixture keeps C3 held for M5 and M5 performs the case. The flow tested is the same."),

  H2("6.2 Functional test results"),
  H3("6.2.1 Report test cases (v1 6.1.3)"),
  P("All 103 test cases were run on 18/11/2026 and all passed. Some cases contain two situations, for example TC-UC011-04 \"not eligible\" checks both a suspended member and the reservation limit. These are written as parametrized tests, so 106 test functions implement the 103 cases. The per-case result is in docs/test-results/lms_test_cases.csv. In the v1 tables, every \"Not run\" in the result column becomes \"Passed\"."),
  table(["Use case", "Planned", "Implemented", "Passed", "Failed"], ucRows, [3826, 1300, 1300, 1300, 1300]),
  gap(),
  H3("6.2.2 Coverage"),
  P("The coverage table of v1 6.2.1 is unchanged: 77 of 77 specified flows have a test case, and every business rule BR1 to BR12 has at least one. In addition, BR7 hold expiry is tested end to end, with the hold passing to the next reader (test_BR7_hold_expires_and_passes_to_next). The BR10 lock and unlock are tested through the kiosk pages."),
  H3("6.2.3 Use cases without a full specification"),
  P("UC002–UC005, UC007, UC012 and UC016–UC020 have no L03 specification, so v1 planned no tests for them. They are now implemented. Each has at least one test of its main flow and one of its main refusal: 25 tests, IDs TC-UCxxx-I1…, all passed. Examples: UC003 rejects an invalid ISBN or year and refuses to delete a title with copies; UC004 refuses to withdraw a borrowed copy and adds the 150,000 VND lost-copy fee; UC017 protects the last administrator; UC018 rejects a loan limit of 0; UC019 exports CSV without names unless asked."),

  H2("6.3 Non-functional scenarios (v1 6.1.4)"),
  table(["NFR", "What was done", "Result"], [
    ["NFR-01 Search speed", "tools/perf_search.py: 12,500 titles, 50,000 copies, 200 searches on one machine (no load tool)", "95th percentile 8 ms, max 13 ms (limit 2 s). Partly: single user only"],
    ["NFR-02 Borrow/return speed", "Same script, 50 borrow + return pairs", "95th percentile 2 ms (limit 3 s). Partly: single user only"],
    ["NFR-03 100 simultaneous users", "Not run (no JMeter in this environment)", "Not run"],
    ["NFR-04 Growth", "Not run with 100,000 copies / 20,000 members", "Not run"],
    ["NFR-05 Availability", "/health endpoint implemented and tested", "Partly: monitoring needs production"],
    ["NFR-06 All-or-nothing", "Fault injection in loan, return, renewal, reservation, cash payment, kiosk (all \"database error\" cases)", "Passed"],
    ["NFR-07 Payments counted once", "Same gateway result delivered 5 times; replay and duplicate reference tests", "Passed"],
    ["NFR-08 Backup and restore", "Not run (SQLite file copy is trivial; PostgreSQL drill needs production)", "Not run"],
    ["NFR-09 Authentication", "Only scrypt/pbkdf2 salted hashes stored; 5 wrong passwords lock 15 min (TC-Cross-01)", "Passed"],
    ["NFR-10 Roles", "Reader → staff/admin pages, Librarian → admin pages: 403 and ACCESS_DENIED logged (TC-Cross-02)", "Passed"],
    ["NFR-11 Sessions", "30-min web and 60-s kiosk expiry (TC-Cross-03); CSRF token required; secure cookies in prod. HTTPS/ZAP scan not run", "Partly"],
    ["NFR-12 No card data", "Card entered only on the gateway page; no card column; checked by test", "Passed"],
    ["NFR-13 Audit log", "One entry per loan, return, payment, settings change with user and time (TC-Cross-04)", "Passed"],
    ["NFR-14 Privacy", "Changing IDs in the address (receipt, renewal, reservation) is refused", "Passed"],
    ["NFR-15/16 Usability", "Not run with real users", "Not run"],
    ["NFR-17 Bilingual", "All texts in EN and VI (automated check); Vietnamese names stored and shown correctly", "Passed"],
    ["NFR-18 Accessibility", "Labels, skip link, focus styles, keyboard use built in; no axe/WCAG audit run", "Not run"],
    ["NFR-19 Devices", "Responsive layout checked at 390 px width (Appendix C); other browsers not tested", "Partly"],
    ["NFR-20 Rules without programming", "Loan limit changed in settings applies to the next borrow; fine rate test TC-UC013-04", "Passed"],
    ["NFR-21 Modularity", "Architecture test, 44 checks (5.1.3)", "Passed"],
    ["NFR-22 Gateway interface / exports", "HMAC-SHA256 signatures verified (TC-UC014-07); CSV with UTF-8 BOM opens in Excel", "Passed"],
    ["NFR-23 Local formats", "dd/mm/yyyy, UTC+7, \"36,000 VND\" without decimals on receipts and pages", "Passed"],
  ], [2200, 4826, 2000], { status: true }),
  gap(),

  H2("6.4 Database integrity checks (v1 6.1.5)"),
  P("The ten checks of v1 6.1.5 were rerun automatically against the schema the application uses (tests/test_db_integrity.py). Two checks were added: foreign keys are enforced, and an unknown copy status or a negative fine is refused. All 12 passed. The PostgreSQL scripts (01 schema = Appendix A, 02 implementation additions, 03 sample data) were loaded without error into a clean PostgreSQL 16 server on 18/11/2026: 12 titles, 28 copies, 5 members, 8 loans, 10 settings."),
  H2("6.5 Smoke test set (v1 6.1.6)"),
  P("TC-UC001-01, TC-UC008-01, TC-UC009-01, TC-UC009-02, TC-UC014-01 and TC-UC021-01: all passed. To run them: python -m pytest -q tests -k \"TC_UC001_01 or TC_UC008_01 or TC_UC009_01 or TC_UC009_02 or TC_UC014_01 or TC_UC021_01\"."),

  H2("6.6 Results"),
  P("This table replaces v1 6.2.2 \"Results so far\"."),
  table(["Test group", "Planned", "Run", "Passed", "Failed"], [
    ["Functional and unit cases of the report (6.2.1)", "103", "103 (106 tests)", "103", "0"],
    ["Tests of the twelve unspecified use cases (6.2.3)", "—", "25", "25", "0"],
    ["Additional rule and domain tests (BR7 expiry, activation, state machines, unknown gateway reference …)", "—", "11", "11", "0"],
    ["Non-functional checks automated in the suite", "—", "10", "10", "0"],
    ["Database integrity checks (6.4)", "10", "12", "12", "0"],
    ["Architecture checks (5.1.3)", "—", "44", "44", "0"],
    ["Language completeness (NFR-17)", "—", "3", "3", "0"],
    ["**Automated suite total (pytest, 47 s)**", "", "**211 tests**", "**211**", "**0**"],
    ["Non-functional scenarios of 6.1.4", "21", "13 fully, 5 partly", "see 6.3", "0"],
  ], [4426, 1100, 1500, 1000, 1000]),
  gap(),
  P("**What the results prove.** The application applies the business rules BR1–BR12 and handles every basic, alternative and exception flow of the ten specified use cases. Database errors leave no partial data. A copy cannot be lent twice, and a payment cannot be counted twice. Roles, privacy and audit work as specified. **What they do not prove.** Behaviour under load (NFR-03/04), the security of a real deployment (HTTPS, ZAP scan), accessibility (WCAG audit), usability with real users, and the behaviour of a real payment gateway. The tests also do not cover PostgreSQL at run time."),

  H2("6.7 Evaluation against the requirements"),
  P("This table replaces v1 6.2.4 and updates the residual risks after implementation."),
  table(["Requirement area", "Evidence now", "Residual risk"], [
    ["Correct lending rules (BR1–BR12)", "All rule cases pass; values read from settings", "Rule values are still assumptions (B.2.1)"],
    ["No double loan or double payment", "Concurrency test (two threads), unique indexes, replay tests pass", "SQLite serializes writers; recheck on PostgreSQL"],
    ["Reliability of money", "All-or-nothing fault-injection tests, Pending handling, flagged results", "Real gateway may behave differently from the mock"],
    ["Performance and growth", "Single-user timings far below limits with 50,000 copies", "Load test with 100 users not run"],
    ["Security and privacy", "Hashes, lock, roles, CSRF, session expiry, ID-change refusal, audit all tested", "No HTTPS scan or penetration test"],
    ["Usability", "Screens built from the 4.5 sketches; kiosk is three large steps", "No test with real users"],
    ["Scope", "22 of 22 use cases implemented; 10 fully specified and tested, 12 with basic tests", "Specifications of the other 12 still to be written"],
  ], [2400, 3826, 2800]),
  gap(),
  P("**Acceptance criteria (v1 6.2.3).** (1) All functional test cases pass, with no open Critical or Major defect: **met**. (2) Non-functional scenarios: **partly met**. The load, security-scan, accessibility and usability scenarios still need to be run. (3) The librarian and student trial: **not yet done**. (4) The smoke set passes in the development environment. It has **not been run on a production-like environment**."),

  H2("6.8 Defects found and fixed during testing"),
  P("Defects were recorded with the fields of v1 6.2.5. All are Fixed and Verified: the failing test passed after the fix, and so did the full suite."),
  table(["ID", "Found by", "Defect", "Severity", "Status"], [
    ["D1", "TC-Cross-01", "Five wrong passwords did not lock the account: the failure counter was saved inside the transaction that the error then rolled back", "Critical (security)", "Fixed"],
    ["D2", "TC-UC001-06", "\"Available only\" search returned at most one title (aggregate filter without grouping)", "Major", "Fixed"],
    ["D3", "Review of UC014 E5; regression test added", "A result with an unknown gateway reference was refused, but its PAYMENT_FLAGGED audit entry was rolled back with the error", "Major", "Fixed"],
    ["D4", "Architecture test", "web/reader.py imported the integration layer to build a gateway result", "Minor (design rule)", "Fixed"],
    ["D5", "TC-Cross-03", "Web session expiry relied only on the browser cookie; now also checked on the server with the application clock", "Major (security)", "Fixed"],
    ["D6", "TC-UC022-08", "Kiosk did not tell the reader to give the book to a librarian after a database error", "Minor", "Fixed"],
    ["D7", "System tests", "Page fragments lost the translation function (template macros imported without context) → error page", "Major", "Fixed"],
    ["D8", "Start-up", "/login registered twice (decorator and explicit rule)", "Minor", "Fixed"],
  ], [600, 1700, 4426, 1300, 1000], { status: true }),
  gap(),
  H2("Note for Chapter 7"),
  P("In 7.1, rows 5 and 6 should read: \"5 Implementation and deployment — Python/Flask application implementing all 22 use cases with the layered design of Chapter 4; deployment steps and configuration\" and \"6 Testing and evaluation — 103 test cases automated and passed, 211 automated tests in total; non-functional checks partly run; 8 defects found and fixed\". In 7.2 (future work), add: run the application on PostgreSQL, connect a real gateway sandbox, and run the load, security, accessibility and usability tests."),
  pageBreak(),
);

// ---------------------------------------------------------------- Appendix B status
body.push(
  H1("Appendix B Status of open points"),
  table(["Item", "v1 open point (short)", "Status after implementation"], [
    ["B.1.1", "Page count, team size", "Open, question for the lecturer"],
    ["B.1.2", "How many use cases in detail", "Open; all 22 are now implemented"],
    ["B.1.3", "Is working code graded?", "Closed: code, demo and test results now exist"],
    ["B.1.4–B.1.9", "Patterns, layers, diagrams, DB section, sketches, Chapter 2", "Open, questions for the lecturer"],
    ["B.1.10", "draw.io vs PlantUML", "Diagrams delivered as Mermaid/Graphviz sources with PNG/SVG; can be redrawn in draw.io"],
    ["B.2.1–B.2.6", "Rule values, sizes, hardware, cash only, overdue counting, mock gateway", "Implemented as assumed; still to confirm with a real library"],
    ["B.3.1", "Activation token storage, password reset", "Closed: token columns (5.4). Self-service password reset for readers not built"],
    ["B.3.2", "Partial unique indexes on another database", "Closed: SQLite supports them; same indexes, tested (6.4)"],
    ["B.3.3", "Managed category list", "Open: free text with suggestions"],
    ["B.3.4", "Real payment gateway", "Open: adapter template ready; mock used for all tests"],
    ["B.3.5", "Student information system integration", "Open"],
    ["B.3.6", "Hardware and load sizes", "Partly: single-machine timings measured (6.3)"],
    ["B.4.1", "Specify the remaining 12 use cases", "Partly: implemented and tested; written specifications still missing"],
    ["B.4.2", "Build the prototype and run the tests", "Closed (Chapters 5, 6)"],
    ["B.4.3", "Team members, roles, schedule", "Open: to be added by the group"],
    ["B.4.4", "Word layout and table of contents", "Open: after merging this update"],
  ], [1200, 3600, 4226]),
  pageBreak(),
);

// ---------------------------------------------------------------- Appendix C screenshots
const shots = [
  ["01_search.png", "C.1 Catalog search without login (UC001)"],
  ["05_desk_borrow_check.png", "C.2 Desk borrow: member eligible, copy checked, due date shown (UC008)"],
  ["06_desk_return_overdue.png", "C.3 Desk return of an overdue copy with fine estimate (UC009, UC013)"],
  ["07_cash_payment.png", "C.4 Record cash payment (UC015)"],
  ["08_member_account.png", "C.5 Member account: M2 at the loan limit (UC007, BR1)"],
  ["13_reader_fines.png", "C.6 Reader's unpaid fines (UC014 step 1)"],
  ["14_mock_gateway.png", "C.7 Sandbox payment gateway with the test outcomes E2–E5"],
  ["15_payment_result.png", "C.8 Payment result and receipt (UC014)"],
  ["16_reader_loans_vi.png", "C.9 Loans in Vietnamese (UC012, NFR-17)"],
  ["19_kiosk_scan_confirm.png", "C.10 Kiosk borrow, confirm step with 60-second timer (UC021, BR9)"],
  ["10_admin_settings.png", "C.11 Lending rules (UC018, NFR-20)"],
  ["11_audit_log.png", "C.12 Audit log (NFR-13)"],
];
body.push(H1("Appendix C Screenshots"),
  P("Taken from the running application with the demo data on 18/11/2026. All 21 screenshots are in docs/screenshots/."));
const sizeOf = (f) => { const b = IMG("docs/screenshots/" + f); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };
shots.forEach(([f, c], i) => {
  const [w, h] = sizeOf(f);
  const width = 560;
  const maxH = 700;
  const wpx = Math.round(Math.min(width, maxH * w / h));
  body.push(image("docs/screenshots/" + f, wpx, w, h), caption(c));
});
body.push(pageBreak());

// ---------------------------------------------------------------- Appendix D files
body.push(
  H1("Appendix D Delivered files"),
  table(["Path in the archive", "Content"], [
    ["app/ (folder)", "Application source code, README.md, requirements.txt, run.bat / run.sh"],
    ["app/tests/", "211 automated tests (pytest)"],
    ["app/sql/postgresql/", "01_schema.sql (Appendix A), 02_implementation_additions.sql, 03_sample_data.sql"],
    ["app/sql/sqlite/", "V1, V2 migrations used by the application, sample_data.sql"],
    ["app/docs/diagrams/", "11 diagrams (use cases, layers, deployment, class, ERD, Copy and Payment states, sequences UC008, UC009/UC022, UC014, UC021) as source, PNG and SVG"],
    ["app/docs/screenshots/", "21 screenshots"],
    ["app/docs/test-results/", "lms_test_cases.csv (one row per test with TC ID and result), junit.xml"],
    ["report/LMS_Full_Report.pdf", "Report version 1 (unchanged)"],
    ["report/LMS_Report_Update_Ch5-6.docx", "This document (also as PDF)"],
  ], [3300, 5726]),
);

// ---------------------------------------------------------------- document
const doc = new Document({
  creator: "IT3120E Group 9", title: "LMS report update – Chapters 5 and 6",
  styles: {
    default: { document: { run: { font: FONT, size: 21 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: "1E4E8C" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1E4E8C" }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 22, bold: true }, paragraph: { spacing: { before: 200, after: 100 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    { reference: "nums", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: "steps", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [run("LMS · Report update v2 · Chapters 5–6", { size: 16, color: "888888" })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })] })] }) },
    children: body,
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("written", OUT); });
