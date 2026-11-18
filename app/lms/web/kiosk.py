"""Kiosk UI (Presentation layer): UC021 Self-Service Borrow and UC022 Self-Service Return.

The kiosk controller owns the kiosk session (report 4.2.1 rule 4): it ends the session after
the configured inactivity time (BR9, default 60 s) and discards an unconfirmed loan. Wrong PINs
are counted by the Member Service (BR10). It calls the same Circulation Service as the desk.
"""
from datetime import datetime

from flask import Blueprint, redirect, render_template, request, session, url_for

from ..circulation.domain import KIOSK
from ..common.actor import MEMBER, SYSTEM, Actor
from ..common.errors import BusinessError
from .helpers import ok, show_error, svc

bp = Blueprint("kiosk", __name__, url_prefix="/kiosk")
KIOSK_ACTOR = Actor(SYSTEM, None, None, "kiosk")


def _state():
    return session.get("kiosk")


def _save(state):
    state["last"] = svc().clock.now().isoformat()
    session["kiosk"] = state


def _end():
    session.pop("kiosk", None)


@bp.before_request
def kiosk_timeout():
    """BR9: no input for the timeout period ends the session (E6 / E3)."""
    state = _state()
    if not state or request.endpoint in ("kiosk.home", "kiosk.timeout"):
        return None
    last = datetime.fromisoformat(state["last"])
    if (svc().clock.now() - last).total_seconds() > svc().rules.kiosk_timeout_seconds:
        _end()
        show_error(BusinessError("kiosk.timeout"), "warning")
        return redirect(url_for("kiosk.home"))
    return None


@bp.context_processor
def kiosk_ctx():
    return {"kiosk_timeout": svc().rules.kiosk_timeout_seconds}


@bp.route("/")
def home():
    _end()
    return render_template("kiosk/home.html")


@bp.route("/timeout")
def timeout():
    if _state():
        show_error(BusinessError("kiosk.timeout"), "warning")
    _end()
    return redirect(url_for("kiosk.home"))


@bp.route("/cancel", methods=["POST"])
def cancel():
    _end()
    return redirect(url_for("kiosk.home"))


# ------------------------------------------------------------------ UC021
@bp.route("/borrow", methods=["GET", "POST"])
def borrow_card():
    if request.method == "POST":                                            # step 1: scan card
        card = request.form.get("card", "").strip()
        if not card:
            show_error(BusinessError("kiosk.card_unknown"))
            return redirect(url_for("kiosk.borrow_card"))
        _save({"mode": "borrow", "card": card, "loans": []})
        return redirect(url_for("kiosk.borrow_pin"))
    _save({"mode": "borrow", "loans": []})
    return render_template("kiosk/card.html")


@bp.route("/borrow/pin", methods=["GET", "POST"])
def borrow_pin():
    s, state = svc(), _state()
    if not state or not state.get("card"):
        return redirect(url_for("kiosk.home"))
    if request.method == "POST":                                            # steps 3-4
        auth = s.members.kiosk_authenticate(state["card"], request.form.get("pin", ""))
        if not auth.ok:
            if auth.reason == "kiosk.wrong_pin":                            # E1: ask again
                show_error(BusinessError("kiosk.wrong_pin", left=auth.attempts_left))
                _save(state)
                return redirect(url_for("kiosk.borrow_pin"))
            show_error(BusinessError(auth.reason))                          # E1 lock / E2
            _end()
            return redirect(url_for("kiosk.home"))
        elig = s.circulation.check_eligibility(auth.member)
        if not elig.ok:                                                     # E3
            show_error(BusinessError(elig.reason))
            _end()
            return render_template("kiosk/refused.html", reason=elig.reason)
        state.update({"member_id": auth.member.member_id, "name": auth.member.full_name})
        _save(state)
        return redirect(url_for("kiosk.borrow_scan"))
    _save(state)
    return render_template("kiosk/pin.html")


def _member_actor(state):
    return Actor(MEMBER, state["member_id"], "Reader", state.get("name", ""))


@bp.route("/borrow/scan", methods=["GET", "POST"])
def borrow_scan():
    s, state = svc(), _state()
    if not state or not state.get("member_id"):
        return redirect(url_for("kiosk.home"))
    check = None
    if request.method == "POST":                                            # steps 5-7
        try:
            check = s.circulation.check_copy(state["member_id"], request.form.get("barcode", ""))
            state["pending"] = check.barcode
        except BusinessError as e:                                          # E4 / E5
            show_error(e)
            state.pop("pending", None)
    _save(state)
    return render_template("kiosk/scan.html", state=state, check=check,
                           loans=[s.circulation.loan_view(i) for i in state["loans"]])


@bp.route("/borrow/confirm", methods=["POST"])
def borrow_confirm():
    s, state = svc(), _state()
    if not state or not state.get("pending"):
        return redirect(url_for("kiosk.borrow_scan"))
    try:                                                                    # steps 8-9
        loan = s.circulation.confirm_borrow(_member_actor(state), state["member_id"],
                                            state.pop("pending"), KIOSK)
        state["loans"].append(loan["loan_id"])
        ok("borrow.done", title=loan["title_name"])
    except BusinessError as e:                                              # E7
        show_error(e)
    _save(state)
    return redirect(url_for("kiosk.borrow_scan"))


@bp.route("/borrow/finish", methods=["POST"])
def borrow_finish():
    s, state = svc(), _state()
    if not state or not state.get("member_id"):
        return redirect(url_for("kiosk.home"))
    loans = [s.circulation.loan_view(i) for i in state["loans"]]
    emailed = False
    if loans and request.form.get("receipt") == "email":                    # A3
        emailed = s.notifications.send_loan_slip(state["member_id"], [dict(l) for l in loans])
    _end()                                                                  # step 11: close session
    return render_template("kiosk/slip.html", loans=loans, emailed=emailed, kind="slip.loan",
                           name=state.get("name"))


# ------------------------------------------------------------------ UC022
@bp.route("/return", methods=["GET", "POST"])
def return_scan():
    s = svc()
    state = _state() or {"mode": "return", "returns": []}
    if state.get("mode") != "return":
        state = {"mode": "return", "returns": []}
    result = None
    if request.method == "POST":
        try:
            result = s.circulation.confirm_return(KIOSK_ACTOR, request.form.get("barcode", ""),
                                                  channel=KIOSK)
            state["returns"].append({"loan_id": result.loan["loan_id"], "fine": result.total_fine})
        except BusinessError as e:                                          # E1 / E2 / E4
            show_error(e)
            if e.code == "error.database":                                  # E4
                show_error(BusinessError("kiosk.give_to_librarian"), "warning")
    _save(state)
    return render_template("kiosk/return.html", result=result, state=state,
                           returned=[s.circulation.loan_view(r["loan_id"]) for r in state["returns"]])


@bp.route("/return/finish", methods=["POST"])
def return_finish():
    s, state = svc(), _state()
    if not state or not state.get("returns"):
        return redirect(url_for("kiosk.home"))
    loans = [s.circulation.loan_view(r["loan_id"]) for r in state["returns"]]
    emailed = False
    if request.form.get("receipt") == "email":
        emailed = s.notifications.send_loan_slip(loans[0]["member_id"], [dict(l) for l in loans],
                                                 "Return receipt")
    _end()
    return render_template("kiosk/slip.html", loans=loans, emailed=emailed, kind="slip.return",
                           fines=sum(r["fine"] for r in state["returns"]))
