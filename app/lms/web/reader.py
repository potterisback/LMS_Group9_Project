"""Reader portal (Presentation layer): UC001, UC002, UC005, UC010, UC011, UC012, UC014, UC016.
Search and book details need no login; everything under /my needs the Reader role."""
from urllib.parse import urlparse

from flask import (Blueprint, abort, g, redirect, render_template, request, session,
                   url_for)

from ..common.errors import BusinessError
from ..security.web import READER, current_actor, login, logout, requires
from .helpers import int_list, ok, show_error, svc

bp = Blueprint("reader", __name__)


@bp.route("/")
def home():
    return redirect(url_for("reader.search"))


@bp.route("/lang/<code>")
def set_lang(code):
    if code in ("en", "vi"):
        session["lang"] = code
    target = request.args.get("next") or request.referrer or url_for("reader.search")
    return redirect(target if urlparse(target).netloc in ("", request.host) else url_for("reader.search"))


# ------------------------------------------------------------------ UC001 / UC002
@bp.route("/search")
def search():
    s = svc()
    args = request.args
    keyword, criterion = args.get("q", ""), args.get("by", "title")
    category, available = args.get("category", ""), args.get("available") == "1"
    sort = args.get("sort", "name")
    page = int(args.get("page", 1)) if args.get("page", "1").isdigit() else 1
    result, searched = None, any(k in args for k in ("q", "category", "available"))
    if searched:
        try:
            result = s.catalog.search(keyword, criterion, category, available, sort, page)
        except BusinessError as e:
            show_error(e)
    return render_template("reader/search.html", result=result, searched=searched, q=keyword,
                           by=criterion, category=category, available=available, sort=sort,
                           categories=s.catalog.categories())


@bp.route("/titles/<int:title_id>")
def title_details(title_id):
    try:
        d = svc().catalog.title_details(title_id)
    except BusinessError:
        abort(404)
    return render_template("reader/title.html", d=d)


# ------------------------------------------------------------------ UC005
@bp.route("/login", endpoint="login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        try:
            actor = svc().auth.authenticate(request.form.get("email"), request.form.get("password"))
        except BusinessError as e:
            show_error(e)
            return render_template("reader/login.html", email=request.form.get("email", "")), 401
        login(actor)
        nxt = request.form.get("next") or ""
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("staff.dashboard") if actor.is_staff else url_for("reader.my_loans"))
    return render_template("reader/login.html", email="", next=request.args.get("next", ""))



@bp.route("/logout", endpoint="logout", methods=["POST"])
def logout_page():
    logout()
    return redirect(url_for("reader.search"))


@bp.route("/activate/<token>", methods=["GET", "POST"])
def activate(token):
    s = svc()
    try:
        member = s.members.activation_member(token)
    except BusinessError as e:
        show_error(e)
        return render_template("reader/activate.html", member=None)
    if request.method == "POST":
        if request.form.get("password") != request.form.get("password2"):
            show_error(BusinessError("activate.mismatch"))
        else:
            try:
                s.members.activate(token, request.form.get("password"), request.form.get("pin"))
                ok("activate.done")
                return redirect(url_for("reader.login"))
            except BusinessError as e:
                show_error(e)
    return render_template("reader/activate.html", member=member)


# ------------------------------------------------------------------ UC012 / UC010
@bp.route("/my/loans")
@requires(READER)
def my_loans():
    s = svc()
    member = s.members.get(g.actor.id)
    return render_template("reader/loans.html", loans=s.circulation.loans_for_member(g.actor.id),
                           member=member,
                           eligibility=s.circulation.check_eligibility(member))


@bp.route("/my/loans/<int:loan_id>/renew", methods=["GET", "POST"])
@requires(READER)
def renew(loan_id):
    s = svc()
    if request.method == "POST":
        if request.form.get("action") != "confirm":
            return redirect(url_for("reader.my_loans"))                         # A1 cancel
        try:
            loan = s.circulation.confirm_renew(g.actor, g.actor.id, loan_id)
            ok("renew.done", due=loan.due_date.strftime("%d/%m/%Y"))
        except BusinessError as e:
            show_error(e)
        return redirect(url_for("reader.my_loans"))
    try:
        preview = s.circulation.preview_renew(g.actor.id, loan_id)
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("reader.my_loans"))
    return render_template("reader/renew.html", p=preview)


# ------------------------------------------------------------------ UC011
@bp.route("/titles/<int:title_id>/reserve", methods=["GET", "POST"])
@requires(READER)
def reserve(title_id):
    s = svc()
    if request.method == "POST":
        if request.form.get("action") != "confirm":
            return redirect(url_for("reader.title_details", title_id=title_id))  # A1 cancel
        try:
            _, position = s.circulation.confirm_reserve(g.actor, g.actor.id, title_id)
            ok("reserve.done", position=position)
            return redirect(url_for("reader.my_reservations"))
        except BusinessError as e:
            show_error(e)
            return redirect(url_for("reader.title_details", title_id=title_id))
    try:
        preview = s.circulation.preview_reserve(g.actor.id, title_id)
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("reader.title_details", title_id=title_id))
    return render_template("reader/reserve.html", p=preview)


@bp.route("/my/reservations")
@requires(READER)
def my_reservations():
    return render_template("reader/reservations.html",
                           reservations=svc().circulation.reservations_for_member(g.actor.id))


@bp.route("/my/reservations/<int:reservation_id>/cancel", methods=["POST"])
@requires(READER)
def cancel_reservation(reservation_id):
    try:
        svc().circulation.cancel_reservation(g.actor, g.actor.id, reservation_id)
        ok("reservation.cancelled")
    except BusinessError as e:
        show_error(e)
    return redirect(url_for("reader.my_reservations"))


# ------------------------------------------------------------------ UC014
@bp.route("/my/fines")
@requires(READER)
def my_fines():
    s = svc()
    return render_template("reader/fines.html", fines=s.finance.unpaid_fines(g.actor.id))


@bp.route("/my/fines/pay", methods=["POST"])
@requires(READER)
def pay_fines():
    s = svc()
    try:
        _, url = s.finance.start_online_payment(g.actor, g.actor.id,
                                                int_list(request.form.getlist("fine_id")),
                                                url_for("reader.payment_return", _external=True))
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("reader.my_fines"))
    return redirect(url)                     # the reader continues on the gateway's own page (NFR-12)


@bp.route("/payments/return")
def payment_return():
    """The gateway sends the reader back here with a signed result (steps 7-8)."""
    s = svc()
    try:
        payment = s.finance.handle_gateway_return(request.args)
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("reader.my_fines"))
    actor = current_actor()
    if actor is None or actor.id != payment.member_id or actor.is_staff:
        return render_template("reader/payment_result.html", payment=payment, receipt=None)
    return render_template("reader/payment_result.html", payment=payment,
                           receipt=s.finance.receipt(payment.payment_id, actor.id))


@bp.route("/my/payments/<ref>/check", methods=["POST"])
@requires(READER)
def check_payment(ref):
    s = svc()
    try:
        payment = s.finance.check_payment_status(ref)
    except BusinessError as e:
        show_error(e)
        return redirect(url_for("reader.my_fines"))
    if payment.member_id != g.actor.id:
        abort(404)
    return render_template("reader/payment_result.html", payment=payment,
                           receipt=s.finance.receipt(payment.payment_id, g.actor.id))


# ------------------------------------------------------------------ UC016
@bp.route("/my/payments")
@requires(READER)
def my_payments():
    return render_template("reader/payments.html", payments=svc().finance.payment_history(g.actor.id))


@bp.route("/my/payments/<int:payment_id>")
@requires(READER)
def my_receipt(payment_id):
    try:
        receipt = svc().finance.receipt(payment_id, g.actor.id)
    except BusinessError:
        abort(404)
    return render_template("receipt.html", r=receipt, back=url_for("reader.my_payments"))
