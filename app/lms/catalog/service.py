"""Catalog Service facade: UC001 Search Catalog, UC002 View Book Details,
UC003 Manage Titles, UC004 Manage Copies (report 4.1.1)."""
import math
import re
import sqlite3
from dataclasses import dataclass
from typing import List

from ..common.errors import BusinessError, NotFound
from .domain import AVAILABLE, LOST, WITHDRAWN, Copy, IllegalCopyTransition, Title

CRITERIA = ("title", "author", "subject", "isbn")
PAGE_SIZE = 10


@dataclass
class SearchResult:
    items: List[dict]
    total: int
    page: int
    pages: int


def valid_isbn(text: str) -> bool:
    s = text.replace("-", "").replace(" ", "")
    return bool(re.fullmatch(r"\d{9}[\dXx]", s) or re.fullmatch(r"\d{13}", s))


class CatalogService:
    def __init__(self, db, repos, audit):
        self.db, self.r, self.audit = db, repos, audit

    # ---------------------------------------------------------------- UC001
    def search(self, keyword="", criterion="title", category=None, available_only=False,
               sort="name", page=1) -> SearchResult:
        keyword = (keyword or "").strip()
        criterion = criterion if criterion in CRITERIA else "title"
        if criterion == "isbn" and keyword and not valid_isbn(keyword):
            raise BusinessError("search.invalid_isbn")                      # E1
        if not keyword and not category and not available_only:
            raise BusinessError("search.empty")
        try:
            rows, total = self.r.titles.search(keyword, criterion, category or None,
                                               available_only, sort, max(1, page), PAGE_SIZE)
        except sqlite3.DatabaseError as exc:
            raise BusinessError("error.database") from exc                 # E3
        items = [dict(r) for r in rows]
        return SearchResult(items, total, max(1, page), max(1, math.ceil(total / PAGE_SIZE)))

    def list_titles(self, page=1, page_size=50) -> SearchResult:
        rows, total = self.r.titles.search("", "title", None, False, "name", max(1, page), page_size)
        return SearchResult([dict(r) for r in rows], total, max(1, page),
                            max(1, math.ceil(total / page_size)))

    def categories(self):
        return self.r.titles.categories()

    # ---------------------------------------------------------------- UC002
    def title_details(self, title_id):
        title = self.r.titles.find(title_id)
        if title is None:
            raise NotFound("title.not_found")
        copies = self.r.copies.for_title(title_id)
        usable = [c for c in copies if c.status not in (LOST, WITHDRAWN)]
        available = sum(1 for c in copies if c.status == AVAILABLE)
        return {
            "title": title,
            "copies": copies,
            "total": len(usable),
            "available": available,
            "queue": self.r.reservations.count_open_for_title(title_id),
            "can_reserve": available == 0 and len(usable) > 0,
        }

    # ---------------------------------------------------------------- UC003
    def _validate_title(self, data):
        name = (data.get("name") or "").strip()
        if not name:
            raise BusinessError("title.name_required")
        isbn = (data.get("isbn") or "").strip() or None
        if isbn and not valid_isbn(isbn):
            raise BusinessError("search.invalid_isbn")
        year = data.get("year")
        year = int(year) if str(year or "").strip() else None
        if year is not None and not 1000 <= year <= 2200:
            raise BusinessError("title.bad_year")
        return Title(None, name, isbn, (data.get("authors") or "").strip() or None,
                     (data.get("publisher") or "").strip() or None, year,
                     (data.get("category") or "").strip() or None,
                     (data.get("description") or "").strip() or None)

    def add_title(self, actor, data) -> Title:
        t = self._validate_title(data)
        with self.db.transaction():
            self.r.titles.add(t)
            self.audit.log(actor, "TITLE_ADDED", f"title={t.title_id} {t.name}")
        return t

    def update_title(self, actor, title_id, data) -> Title:
        t = self._validate_title(data)
        t.title_id = title_id
        with self.db.transaction():
            if self.r.titles.find(title_id) is None:
                raise NotFound("title.not_found")
            self.r.titles.update(t)
            self.audit.log(actor, "TITLE_UPDATED", f"title={title_id}")
        return t

    def delete_title(self, actor, title_id):
        with self.db.transaction():
            if self.r.copies.for_title(title_id):
                raise BusinessError("title.has_copies")
            if self.r.reservations.count_open_for_title(title_id):
                raise BusinessError("title.has_copies")
            self.r.titles.delete(title_id)
            self.audit.log(actor, "TITLE_DELETED", f"title={title_id}")

    # ---------------------------------------------------------------- UC004
    def add_copy(self, actor, title_id, barcode, location=None) -> Copy:
        barcode = (barcode or "").strip()
        if not barcode:
            raise BusinessError("copy.barcode_required")
        with self.db.transaction():
            if self.r.titles.find(title_id) is None:
                raise NotFound("title.not_found")
            if self.r.copies.find_by_barcode(barcode):
                raise BusinessError("copy.barcode_taken")
            c = self.r.copies.add(Copy(None, title_id, barcode, AVAILABLE,
                                       (location or "").strip() or None))
            self.audit.log(actor, "COPY_ADDED", f"copy={barcode} title={title_id}")
        return c

    def update_copy_location(self, actor, copy_id, location):
        with self.db.transaction():
            c = self.r.copies.find(copy_id)
            if c is None:
                raise NotFound("copy.not_found")
            c.location = (location or "").strip() or None
            self.r.copies.save(c)
            self.audit.log(actor, "COPY_UPDATED", f"copy={c.barcode}")

    def withdraw_copy(self, actor, copy_id):
        """Withdraw a copy that is on the shelf (an active loan must be returned first)."""
        with self.db.transaction():
            c = self.r.copies.find(copy_id)
            if c is None:
                raise NotFound("copy.not_found")
            if c.status not in (AVAILABLE, LOST):
                raise BusinessError("copy.not_on_shelf", status=c.status)
            try:
                c.mark_withdrawn()
            except IllegalCopyTransition:
                raise BusinessError("copy.not_on_shelf", status=c.status)
            self.r.copies.save(c)
            self.audit.log(actor, "COPY_WITHDRAWN", f"copy={c.barcode}")

    def restore_copy(self, actor, copy_id):
        """A withdrawn or lost copy is back on the shelf."""
        with self.db.transaction():
            c = self.r.copies.find(copy_id)
            if c is None:
                raise NotFound("copy.not_found")
            if c.status not in (WITHDRAWN, LOST):
                raise BusinessError("copy.not_on_shelf", status=c.status)
            c.mark_available()
            self.r.copies.save(c)
            self.audit.log(actor, "COPY_RESTORED", f"copy={c.barcode}")

    def delete_copy(self, actor, copy_id):
        with self.db.transaction():
            c = self.r.copies.find(copy_id)
            if c is None:
                raise NotFound("copy.not_found")
            if self.r.copies.has_history(copy_id) or c.status != AVAILABLE:
                raise BusinessError("copy.has_history")
            self.r.copies.delete(copy_id)
            self.audit.log(actor, "COPY_DELETED", f"copy={c.barcode}")
