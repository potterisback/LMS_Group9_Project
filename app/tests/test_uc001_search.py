"""UC001 Search Catalog and UC002 View Book Details (TC-UC001-01..09)."""
from conftest import boom


def test_TC_UC001_01_search_by_title_keyword(client, fx):
    html = client.get("/search?q=systems&by=title").get_data(as_text=True)
    assert "Systems Analysis and Design" in html and "2 of 5" in html   # C1, C2 available of 5


def test_TC_UC001_02_search_needs_no_login(client, fx):
    r = client.get("/search?q=systems")
    assert r.status_code == 200 and "Systems Analysis" in r.get_data(as_text=True)


def test_TC_UC001_03_search_by_author_subject_isbn(client, fx):
    for q in ("/search?q=Dennis&by=author", "/search?q=Software+engineering&by=subject",
              "/search?q=978-0470074794&by=isbn"):
        assert "Systems Analysis and Design" in client.get(q).get_data(as_text=True)


def test_TC_UC001_04_empty_keyword_with_category(client, fx):
    html = client.get("/search?q=&category=Software+engineering").get_data(as_text=True)
    assert all(t in html for t in ("Systems Analysis", "Object-Oriented", "Design Patterns"))


def test_TC_UC001_05_select_title_reserve_only_when_none_available(client, fx):
    assert "/reserve" not in client.get(f"/titles/{fx.t1.title_id}").get_data(as_text=True)
    assert "/reserve" in client.get(f"/titles/{fx.t2.title_id}").get_data(as_text=True)


def test_TC_UC001_06_filter_available_only(client, fx):
    html = client.get("/search?q=&category=Software+engineering&available=1&sort=year").get_data(as_text=True)
    assert "Systems Analysis" in html and "Object-Oriented" not in html


def test_TC_UC001_07_invalid_isbn(client, fx):
    html = client.get("/search?q=12-AB&by=isbn").get_data(as_text=True)
    assert "invalid format" in html and 'value="12-AB"' in html


def test_TC_UC001_08_no_result(client, fx):
    assert "No results found" in client.get("/search?q=zzzzqqq").get_data(as_text=True)


def test_TC_UC001_09_database_unavailable(client, fx, s, monkeypatch):
    monkeypatch.setattr(s.repos.titles, "search", boom)
    r = client.get("/search?q=systems")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "system error" in html and "Traceback" not in html


def test_UC002_book_details_shows_copies(client, fx):
    html = client.get(f"/titles/{fx.t1.title_id}").get_data(as_text=True)
    assert "T1-C1" in html and "Reserved" in html and "Alan Dennis" in html
