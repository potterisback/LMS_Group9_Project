"""Staff portal (Presentation layer) for Librarians and Administrators:
UC003, UC004, UC006, UC007, UC008, UC009, UC015, UC016, UC019."""
from datetime import date

from flask import (Blueprint, Response, abort, g, redirect, render_template, request,
                   session, url_for)

from ..common.errors import BusinessError
from ..member.service import FieldErrors
from ..security.web import LIBRARIAN, requires
from .helpers import int_list, ok, show_error, svc

bp = Blueprint("staff", __name__, url_prefix="/staff")


@bp.route("/")
@requires(LIBRARIAN)
def dashboard():
    s = svc()
    return render_template("staff/dashboard.html", overdue=len(s.circulation.overdue_loans()),
                           flagged=len(s.finance.flagged()), today=s.clock.today())


# ------------------------------------------------------------------ UC008 Borrow at the desk
@bp.route("/borrow")
@requires(LIBRARIAN)
def borrow():
    s = svc()
    key = request.args.get("member")
    state = session.get("desk_borrow")
    if key:                                                             # step 1: scan member card
        try:
            start = s.circulation.start_borrow(key)
        except BusinessError as e:
            show_error(e)
            session.pop("desk_borrow", None)
            return redirect(url_for("staff.borrow"))
        session["desk_borrow"] = {"member_id": start["member"].member_id, "loans": []}
        return redirect(url_for("staff.borrow"))
    ctx = {"start": None, "session_loans": [], "check": None}
    if state:
        member = s.members.get(state["member_id"])
        ctx["start"] = s.circulation.start_borrow(str(member.member_id))
        ctx["session_loans"] = [s.circulation.loan_view(i) for i in state["loans"]]
    return render_template("staff/borrow.html", **ctx)


@bp.route("/borrow/check", methods=["POST"])
@requires(LIBRARIAN)
def borrow_check():
    s = svc()
    state = session.get("desk_borrow")
    if not state:
        return redirect(url_for("staff.borrow"))
    try:
        check = s.circulation.check_copy(state["member_id"], request.form.get("barcode", ""))
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("staff.borrow"))
    member = s.members.get(state["member_id"])
    return render_template("staff/borrow.html", start=s.circulation.start_borrow(str(member.member_id)),
                           session_loans=[s.circulation.loan_view(i) for i in state["loans"]], check=check)


@bp.route("/borrow/confirm", methods=["POST"])
@requires(LIBRARIAN)
def borrow_confirm():
    s = svc()
    state = session.get("desk_borrow")
    if not state:
        return redirect(url_for("staff.borrow"))
    try:
        loan = s.circulation.confirm_borrow(g.actor, state["member_id"], request.form.get("barcode", ""))
        state["loans"].append(loan["loan_id"])
        session["desk_borrow"] = state
        ok("borrow.done", title=loan["title_name"])
    except BusinessError as e:
        show_error(e)
    return redirect(url_for("staff.borrow"))


@bp.route("/borrow/finish", methods=["POST"])
@requires(LIBRARIAN)
def borrow_finish():
    s = svc()
    state = session.pop("desk_borrow", None)
    if not state or not state["loans"]:
        return redirect(url_for("staff.borrow"))
    loans = [s.circulation.loan_view(i) for i in state["loans"]]
    return render_template("slip.html", member=s.members.get(state["member_id"]), loans=loans,
                           kind="slip.loan", back=url_for("staff.borrow"))


@bp.route("/borrow/cancel", methods=["POST"])
@requires(LIBRARIAN)
def borrow_cancel():
    session.pop("desk_borrow", None)
    return redirect(url_for("staff.borrow"))


# ------------------------------------------------------------------ UC009 Return at the desk
@bp.route("/return", methods=["GET", "POST"])
@requires(LIBRARIAN)
def return_book():
    s = svc()
    if request.method == "POST":
        try:
            result = s.circulation.confirm_return(g.actor, request.form.get("barcode", ""),
                                                  request.form.get("condition", "Good"))
        except BusinessError as e:
            show_error(e)
            return redirect(url_for("staff.return_book"))
        return render_template("staff/return.html", preview=None, result=result)
    preview = None
    barcode = request.args.get("barcode")
    if barcode:
        try:
            preview = s.circulation.preview_return(barcode)
        except BusinessError as e:
            show_error(e)
    return render_template("staff/return.html", preview=preview, result=None)


@bp.route("/lost", methods=["POST"])
@requires(LIBRARIAN)
def declare_lost():
    s = svc()
    barcode = request.form.get("barcode", "")
    try:
        fines = s.circulation.declare_lost(g.actor, barcode)
        ok("copy.lost_done", total=sum(f.amount for f in fines))
    except BusinessError as e:
        show_error(e)
    title_id = request.form.get("title_id")
    return redirect(url_for("staff.title_edit", title_id=title_id) if title_id else url_for("staff.titles"))


# ------------------------------------------------------------------ UC015 Record cash payment
@bp.route("/cash", methods=["GET", "POST"])
@requires(LIBRARIAN)
def cash():
    s = svc()
    key = request.values.get("member", "")
    if not key:
        return render_template("staff/cash.html", member=None)
    try:
        member = s.members.lookup(key)                                           # E1
    except BusinessError as e:
        show_error(e)
        return render_template("staff/cash.html", member=None)
    selected = int_list(request.form.getlist("fine_id")) if request.method == "POST" else None
    try:
        fines, total = s.finance.cash_preview(member.member_id, selected)        # E2, A1
    except BusinessError as e:
        show_error(e)
        return render_template("staff/cash.html", member=member, fines=None)
    ctx = dict(member=member, fines=fines, total=total,
               selected=set(selected) if selected is not None else {f["fine_id"] for f in fines.items},
               received=request.form.get("received", ""), change=None)
    action = request.form.get("action")
    if request.method == "POST" and action in ("preview", "confirm"):
        try:
            received = int(str(ctx["received"]).replace(",", "").replace(".", "").strip() or "0")
        except ValueError:
            show_error(BusinessError("cash.bad_amount"))
            return render_template("staff/cash.html", **ctx)
        if received < total:
            show_error(BusinessError("cash.insufficient", missing=total - received))  # E3
            return render_template("staff/cash.html", **ctx)
        ctx["change"] = received - total
        if action == "confirm":
            try:
                result = s.finance.record_cash(g.actor, member.member_id, list(ctx["selected"]), received)
            except BusinessError as e:
                show_error(e)
                return render_template("staff/cash.html", **ctx)
            if request.form.get("email_receipt"):                                 # A2
                if s.notifications.send_receipt(result.payment.payment_id):
                    ok("receipt.emailed")
                else:
                    show_error(BusinessError("mail.failed"))
            return render_template("receipt.html", r=s.finance.receipt(result.payment.payment_id),
                                   change=result.change, received=received,
                                   back=url_for("staff.cash"))
    return render_template("staff/cash.html", **ctx)


# ------------------------------------------------------------------ UC016 (staff view)
@bp.route("/payments")
@requires(LIBRARIAN)
def payments():
    s = svc()
    member_key = request.args.get("member")
    member, history = None, None
    if member_key:
        try:
            member = s.members.lookup(member_key)
            history = s.finance.payment_history(member.member_id)
        except BusinessError as e:
            show_error(e)
    return render_template("staff/payments.html", member=member, history=history,
                           recent=s.finance.recent_payments(30), flagged=s.finance.flagged())


@bp.route("/payments/<int:payment_id>")
@requires(LIBRARIAN)
def receipt(payment_id):
    try:
        r = svc().finance.receipt(payment_id)
    except BusinessError:
        abort(404)
    return render_template("receipt.html", r=r, back=url_for("staff.payments"))


@bp.route("/payments/check-pending", methods=["POST"])
@requires(LIBRARIAN)
def check_pending():
    n = svc().finance.check_pending_payments()
    ok("jobs.payments_done", count=n)
    return redirect(url_for("staff.payments"))


# ------------------------------------------------------------------ UC006 / UC007 Members
@bp.route("/members")
@requires(LIBRARIAN)
def members():
    q = request.args.get("q", "")
    return render_template("staff/members.html", q=q, members=svc().members.search(q) if q else [])


@bp.route("/members/new", methods=["GET", "POST"])
@requires(LIBRARIAN)
def member_new():
    s = svc()
    if request.method == "POST":
        try:
            reg = s.members.register(g.actor, request.form)
        except FieldErrors as e:
            show_error(e)
            return render_template("staff/member_new.html", form=request.form, errors=e.fields), 400
        except BusinessError as e:
            if e.code == "member.duplicate":                                      # E2
                show_error(e)
                return redirect(url_for("staff.member_detail", member_id=e.params["member_id"]))
            show_error(e)
            return render_template("staff/member_new.html", form=request.form, errors={}), 400
        if reg.email_sent:
            ok("member.registered", member_id=reg.member.member_id)
        else:
            show_error(BusinessError("member.mail_failed"), "warning")            # A2
        return redirect(url_for("staff.member_detail", member_id=reg.member.member_id, created=1))
    return render_template("staff/member_new.html", form={}, errors={})


@bp.route("/members/<int:member_id>", methods=["GET", "POST"])
@requires(LIBRARIAN)
def member_detail(member_id):
    s = svc()
    try:
        member = s.members.get(member_id)
    except BusinessError:
        abort(404)
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "update":
                s.members.update_contact(g.actor, member_id, request.form)
            elif action in ("suspend", "reactivate"):
                s.members.set_status(g.actor, member_id, "Suspended" if action == "suspend" else "Active")
            elif action == "unlock":
                s.members.unlock_kiosk(g.actor, member_id)
            elif action == "pin":
                s.members.set_pin(g.actor, member_id, request.form.get("pin"))
            elif action == "resend":
                reg = s.members.resend_activation(g.actor, member_id)
                if not reg.email_sent:
                    raise BusinessError("member.mail_failed")
            ok("saved")
        except FieldErrors as e:
            show_error(e)
        except BusinessError as e:
            show_error(e)
        return redirect(url_for("staff.member_detail", member_id=member_id))
    return render_template("staff/member.html", member=member,
                           loans=s.circulation.loans_for_member(member_id),
                           reservations=s.circulation.reservations_for_member(member_id),
                           fines=s.finance.unpaid_fines(member_id),
                           payments=s.finance.payment_history(member_id),
                           eligibility=s.circulation.check_eligibility(member),
                           created=request.args.get("created"))


@bp.route("/members/<int:member_id>/card")
@requires(LIBRARIAN)
def member_card(member_id):
    try:
        member = svc().members.get(member_id)
    except BusinessError:
        abort(404)
    return render_template("staff/card.html", member=member)


@bp.route("/reservations/<int:reservation_id>/cancel", methods=["POST"])
@requires(LIBRARIAN)
def cancel_reservation(reservation_id):
    try:
        svc().circulation.cancel_reservation(g.actor, None, reservation_id)
        ok("reservation.cancelled")
    except BusinessError as e:
        show_error(e)
    return redirect(request.referrer or url_for("staff.dashboard"))


# ------------------------------------------------------------------ UC003 / UC004 Catalog
@bp.route("/titles")
@requires(LIBRARIAN)
def titles():
    s = svc()
    q = request.args.get("q", "")
    page = int(request.args.get("page", 1)) if request.args.get("page", "1").isdigit() else 1
    try:
        result = (s.catalog.search(q, request.args.get("by", "title"), None, False, "name", page)
                  if q else s.catalog.list_titles(page))
    except BusinessError as e:
        show_error(e)
        result = s.catalog.list_titles(1)
    return render_template("staff/titles.html", result=result, q=q, by=request.args.get("by", "title"))


@bp.route("/titles/new", methods=["GET", "POST"])
@requires(LIBRARIAN)
def title_new():
    if request.method == "POST":
        try:
            t = svc().catalog.add_title(g.actor, request.form)
            ok("saved")
            return redirect(url_for("staff.title_edit", title_id=t.title_id))
        except BusinessError as e:
            show_error(e)
    return render_template("staff/title_edit.html", d=None, form=request.form)


@bp.route("/titles/<int:title_id>", methods=["GET", "POST"])
@requires(LIBRARIAN)
def title_edit(title_id):
    s = svc()
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "update":
                s.catalog.update_title(g.actor, title_id, request.form)
            elif action == "delete":
                s.catalog.delete_title(g.actor, title_id)
                ok("saved")
                return redirect(url_for("staff.titles"))
            elif action == "add_copy":
                s.catalog.add_copy(g.actor, title_id, request.form.get("barcode"), request.form.get("location"))
            elif action == "location":
                s.catalog.update_copy_location(g.actor, int(request.form["copy_id"]), request.form.get("location"))
            elif action == "withdraw":
                s.catalog.withdraw_copy(g.actor, int(request.form["copy_id"]))
            elif action == "restore":
                s.catalog.restore_copy(g.actor, int(request.form["copy_id"]))
            elif action == "delete_copy":
                s.catalog.delete_copy(g.actor, int(request.form["copy_id"]))
            ok("saved")
        except BusinessError as e:
            show_error(e)
        return redirect(url_for("staff.title_edit", title_id=title_id))
    try:
        d = s.catalog.title_details(title_id)
    except BusinessError:
        abort(404)
    t = d["title"]
    return render_template("staff/title_edit.html", d=d, form=t.__dict__)


# ------------------------------------------------------------------ UC019 Reports
def _period():
    s = svc()
    try:
        since = date.fromisoformat(request.args["since"]) if request.args.get("since") else None
        until = date.fromisoformat(request.args["until"]) if request.args.get("until") else None
    except ValueError:
        since = until = None
    return s.reports.period(since, until)


@bp.route("/reports")
@requires(LIBRARIAN)
def reports():
    s = svc()
    since, until = _period()
    personal = request.args.get("personal") == "1"
    return render_template("staff/reports.html", since=since, until=until, personal=personal,
                           overdue=s.reports.overdue(), popular=s.reports.popular(since, until),
                           activity=s.reports.member_activity(since, until, personal))


@bp.route("/reports/<kind>.csv")
@requires(LIBRARIAN)
def report_csv(kind):
    s = svc()
    since, until = _period()
    if kind == "overdue":
        rows, cols = s.reports.overdue(), ["title_name", "barcode", "member_name", "card_id",
                                           "due_date", "days_overdue"]
        if request.args.get("personal") != "1":
            cols = ["title_name", "barcode", "member_id", "due_date", "days_overdue"]
    elif kind == "popular":
        rows, cols = s.reports.popular(since, until), ["name", "authors", "loans"]
    elif kind == "activity":
        rows = s.reports.member_activity(since, until, request.args.get("personal") == "1")
        cols = ["member_id", "full_name", "type", "faculty", "loans", "late_returns"]
    else:
        abort(404)
    return Response(s.reports.to_csv(rows, cols), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={kind}_{until}.csv"})


# ------------------------------------------------------------------ Outbox (development mail)
@bp.route("/outbox")
@requires(LIBRARIAN)
def outbox():
    mail = svc().mail
    return render_template("staff/outbox.html", messages=list(getattr(mail, "messages", [])))
