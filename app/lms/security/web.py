"""Web security helpers (cross-cutting): session login, role checks (NFR-10) and CSRF tokens."""
import functools
import secrets
from datetime import datetime

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from ..common.actor import MEMBER, STAFF, Actor

READER, LIBRARIAN, ADMINISTRATOR = "Reader", "Librarian", "Administrator"
STAFF_ROLES = (LIBRARIAN, ADMINISTRATOR)


def login(actor: Actor):
    session.clear()
    session.permanent = True                     # expires after 30 minutes idle (NFR-11)
    session["actor"] = {"type": actor.type, "id": actor.id, "role": actor.role, "name": actor.name}
    session["csrf"] = secrets.token_urlsafe(16)


def enforce_idle_timeout():
    """NFR-11: a web session ends after 30 minutes without a request. The check uses the
    application clock, so it is the same on the server whatever the browser cookie says."""
    if session.get("actor") is None:
        return
    now = current_app.extensions["lms"].clock.now()
    seen = session.get("seen")
    if seen and (now - datetime.fromisoformat(seen)) > current_app.permanent_session_lifetime:
        logout()
        from ..i18n import translate
        flash(translate("auth.session_expired"), "warning")
        return
    session["seen"] = now.isoformat()


def logout():
    lang = session.get("lang")
    session.clear()
    if lang:
        session["lang"] = lang


def current_actor():
    a = session.get("actor")
    return Actor(a["type"], a["id"], a["role"], a["name"]) if a else None


def requires(*roles):
    """Allows the view only for the given roles. Administrator includes Librarian (generalization)."""
    def deco(view):
        @functools.wraps(view)
        def wrapper(*args, **kwargs):
            actor = current_actor()
            if actor is None:
                return redirect(url_for("reader.login", next=request.full_path))
            allowed = set(roles)
            if LIBRARIAN in allowed:
                allowed.add(ADMINISTRATOR)
            if actor.role not in allowed:
                svc = current_app.extensions["lms"]
                with svc.db.transaction():
                    svc.audit.log(actor, "ACCESS_DENIED", f"{request.method} {request.path}")
                abort(403)
            g.actor = actor
            return view(*args, **kwargs)
        return wrapper
    return deco


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(16)
    return session["csrf"]


def check_csrf():
    """Every form POST must carry the session's CSRF token."""
    if request.method != "POST" or current_app.config.get("CSRF_DISABLED"):
        return
    if request.endpoint in current_app.config.get("CSRF_EXEMPT", ()):
        return
    sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
    if not sent or sent != session.get("csrf"):
        abort(400, description="CSRF token missing or invalid")
