"""Bilingual interface (NFR-17): every label and message comes from i18n/messages.py.
The language is chosen with the switch in the header and kept in the session."""
from flask import has_request_context, session

from .messages import MESSAGES

LANGUAGES = ("en", "vi")
MONEY_PARAMS = ("missing", "amount", "total")


def current_lang():
    if has_request_context():
        return session.get("lang", "en")
    return "en"


def translate(key, lang=None, **params):
    lang = lang or current_lang()
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry[1] if lang == "vi" and len(entry) > 1 and entry[1] else entry[0]
    if params:
        shown = {k: (f"{v:,}" if k in MONEY_PARAMS and isinstance(v, int) else v)
                 for k, v in params.items()}
        try:
            text = text.format(**shown)
        except (KeyError, IndexError):
            pass
    return text
