"""Pages of the sandbox payment gateway (external system, simulated for the course).

This is NOT part of the library system: it plays the Payment Gateway's own page, where the card
would be entered (NFR-12), and lets the tester choose the outcome of each UC014 flow:
success (basic flow), cancel (E2), decline (E3), timeout (E4) and a tampered result (E5).
"""
import urllib.parse

from flask import Blueprint, abort, current_app, redirect, render_template, request

from .payment import CANCELLED, DECLINED, PENDING, SUCCESS

bp = Blueprint("mockgw", __name__, url_prefix="/mock-gateway")


def _gateway():
    gw = current_app.extensions["lms"].gateway
    if not hasattr(gw, "complete"):
        abort(404)
    return gw


@bp.route("/pay", methods=["GET", "POST"])
def pay():
    gw = _gateway()
    ref = request.values.get("ref", "")
    info = gw.info(ref)
    if info is None:
        abort(404)
    if request.method == "GET":
        return render_template("mock/pay.html", ref=ref, info=info)
    outcome = request.form.get("outcome")
    status = {"success": SUCCESS, "decline": DECLINED, "cancel": CANCELLED,
              "timeout": SUCCESS, "tamper": SUCCESS}.get(outcome, CANCELLED)
    gw.complete(ref, status)
    if outcome == "timeout":
        # The bank accepted the payment, but the result never reaches the library in time.
        params = {"ref": ref, "status": PENDING}
    else:
        r = gw.result(ref, status)
        amount = r.amount - 1000 if outcome == "tamper" else r.amount
        params = {"ref": ref, "amount": amount, "status": status, "sig": r.signature}
    return redirect(info["return_url"] + "?" + urllib.parse.urlencode(params))
