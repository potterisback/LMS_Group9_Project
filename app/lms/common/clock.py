"""The one clock of the application (NFR-23: time zone Asia/Ho_Chi_Minh).

Tests fix it to a known date (report 6.1.2: Thursday 08/10/2026); the demo can move it
forward to show overdue fines without waiting two weeks.
"""
from datetime import date, datetime, timedelta, timezone

ZONE = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")


class AppClock:
    def __init__(self):
        self._fixed = None            # datetime or None = follow the system clock
        self._offset = timedelta(0)

    def now(self) -> datetime:
        base = self._fixed if self._fixed is not None else datetime.now(ZONE)
        return (base + self._offset).astimezone(ZONE)

    def today(self) -> date:
        return self.now().date()

    def fix_at(self, day: date, hour: int = 8):
        self._fixed = datetime(day.year, day.month, day.day, hour, 0, tzinfo=ZONE)
        self._offset = timedelta(0)

    def advance(self, delta: timedelta):
        if self._fixed is not None:
            self._fixed += delta
        else:
            self._offset += delta

    def set_offset_days(self, days: int):
        self._offset = timedelta(days=days)

    @property
    def offset_days(self) -> int:
        return self._offset.days

    def reset(self):
        self._fixed = None
        self._offset = timedelta(0)
