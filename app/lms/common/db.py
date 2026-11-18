"""Database access and transaction control.

* One SQLite connection per request (or per test), with foreign keys switched on.
* `Database.transaction()` makes a facade method all-or-nothing (NFR-06): every change
  is committed together or rolled back together. Events published inside it are delivered
  after the commit (Observer, 4.2.4).
* `migrate()` applies the versioned scripts in persistence/migrations in order, like Flyway.
"""
import contextlib
import os
import re
import sqlite3
import threading
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parent.parent / "persistence" / "migrations"


class Database:
    def __init__(self, path: str, event_bus=None):
        self.path = path
        self.event_bus = event_bus
        self._local = threading.local()

    # ---- connections -------------------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = self.connect()
            self._local.conn = c
            self._local.depth = 0
            self._local.pending = []
        return c

    def close(self):
        c = getattr(self._local, "conn", None)
        if c is not None:
            c.close()
            self._local.conn = None

    # ---- queries -----------------------------------------------------------------
    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return None if row is None else row[0]

    def execute(self, sql, params=()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    # ---- transactions ------------------------------------------------------------
    @contextlib.contextmanager
    def transaction(self):
        conn = self.conn
        outer = self._local.depth == 0
        if outer:
            conn.execute("BEGIN IMMEDIATE")
            self._local.pending = []
        self._local.depth += 1
        try:
            yield conn
        except BaseException:
            self._local.depth -= 1
            if outer:
                conn.execute("ROLLBACK")
                self._local.pending = []
            raise
        self._local.depth -= 1
        if outer:
            conn.execute("COMMIT")
            events, self._local.pending = self._local.pending, []
            if self.event_bus:
                for e in events:
                    self.event_bus.dispatch(e)

    def publish(self, event):
        """Queue an event; it is delivered after the surrounding transaction commits."""
        if getattr(self._local, "depth", 0) > 0:
            self._local.pending.append(event)
        elif self.event_bus:
            self.event_bus.dispatch(event)

    # ---- schema ------------------------------------------------------------------
    def migrate(self):
        conn = self.conn
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, "
                     "script TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        applied = {r[0] for r in conn.execute("SELECT version FROM schema_version")}
        for script in sorted(MIGRATIONS.glob("V*__*.sql"), key=_version):
            v = _version(script)
            if v in applied:
                continue
            sql = script.read_text(encoding="utf-8")
            conn.execute("BEGIN")
            try:
                for statement in _split(sql):
                    conn.execute(statement)
                conn.execute("INSERT INTO schema_version (version, script) VALUES (?, ?)",
                             (v, script.name))
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise


def _version(path: Path) -> int:
    return int(re.match(r"V(\d+)__", path.name).group(1))


def _split(sql: str):
    no_comments = "\n".join(line.split("--")[0] for line in sql.splitlines())
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def default_path():
    return os.environ.get("LMS_DB", str(Path.cwd() / "instance" / "lms.sqlite3"))
