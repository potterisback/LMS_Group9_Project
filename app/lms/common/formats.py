"""NFR-23: day/month/year dates and VND with thousands separators and no decimals."""
from datetime import date, datetime

from .clock import ZONE


def vnd(amount) -> str:
    if amount is None:
        return ""
    return f"{int(amount):,} VND"


def to_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value)[:10])


def to_datetime(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def fdate(value) -> str:
    d = to_date(value)
    return d.strftime("%d/%m/%Y") if d else ""


def fdatetime(value) -> str:
    t = to_datetime(value)
    return t.astimezone(ZONE).strftime("%d/%m/%Y %H:%M") if t else ""
