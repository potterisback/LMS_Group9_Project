"""NFR-01 / NFR-02 single-machine check (not a JMeter load test).

Loads 12,500 titles and 50,000 copies into a fresh SQLite database, then times catalog
searches through the CatalogService and borrow/return through the CirculationService.
Usage:  python tools/perf_search.py
"""
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lms import create_app                                   # noqa: E402
from lms.common.actor import STAFF, Actor                    # noqa: E402

WORDS = ("systems analysis design data network software database security cloud learning "
         "management library history physics chemistry biology economics marketing finance "
         "algorithms structures python java web mobile vietnam hanoi engineering").split()


def main():
    tmp = tempfile.mkdtemp()
    app = create_app({"DATABASE": f"{tmp}/perf.sqlite3", "DEMO_DATA": False, "SCHEDULER": False})
    s = app.extensions["lms"]
    rnd = random.Random(42)
    t0 = time.perf_counter()
    with s.db.transaction() as c:
        c.executemany("INSERT INTO title (name, authors, category, year) VALUES (?,?,?,?)",
                      [(" ".join(rnd.sample(WORDS, 4)).title(), f"Author {i % 900}",
                        rnd.choice(["IT", "Science", "Business", "Arts"]), 1990 + i % 35)
                       for i in range(12500)])
        c.executemany("INSERT INTO copy (title_id, barcode, status) VALUES (?,?,?)",
                      [(1 + i // 4, f"P{i:06d}", "Available" if i % 5 else "Borrowed")
                       for i in range(50000)])
        c.execute("INSERT INTO member (university_id, card_id, full_name, type, email) "
                  "VALUES ('P1','PC1','Perf','Student','perf@x.vn')")
        c.execute("INSERT INTO staff_account (full_name, email, role, password_hash) "
                  "VALUES ('L','perf-lib@x.vn','Librarian','h')")
    load = time.perf_counter() - t0
    times = []
    for i in range(200):
        kw = rnd.choice(WORDS)
        t = time.perf_counter()
        s.catalog.search(kw, rnd.choice(["title", "author", "subject"]), available_only=bool(i % 2))
        times.append(time.perf_counter() - t)
    times.sort()
    actor = Actor(STAFF, 1, "Librarian", "L")
    circ = []
    for i in range(50):
        bc = f"P{(i * 5 + 1):06d}"                           # every 5th+1 copy is Available
        t = time.perf_counter()
        s.circulation.confirm_borrow(actor, 1, bc)
        s.circulation.confirm_return(actor, bc)
        circ.append(time.perf_counter() - t)
    circ.sort()
    print(f"Data: 12,500 titles, 50,000 copies (loaded in {load:.1f} s)")
    print(f"Catalog search, 200 runs: median {statistics.median(times) * 1000:.0f} ms, "
          f"95th percentile {times[int(len(times) * .95)] * 1000:.0f} ms, max {times[-1] * 1000:.0f} ms "
          f"(NFR-01 limit 2000 ms)")
    print(f"Borrow + return, 50 runs: median {statistics.median(circ) * 1000:.0f} ms, "
          f"95th percentile {circ[int(len(circ) * .95)] * 1000:.0f} ms (NFR-02 limit 3000 ms)")


if __name__ == "__main__":
    main()
