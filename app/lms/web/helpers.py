"""Small helpers shared by the controllers. Controllers validate input format, call one facade
method per user step, and choose the next view (MVC, report 4.2.1). They contain no business rules."""
from flask import current_app, flash, g

from ..common.errors import BusinessError
from ..i18n import translate


def svc():
    return current_app.extensions["lms"]


def actor():
    return g.get("actor")


def show_error(e: BusinessError, category="error"):
    flash(translate(e.code, **e.params), category)


def ok(key, **params):
    flash(translate(key, **params), "success")


def int_list(values):
    out = []
    for v in values:
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            pass
    return out
