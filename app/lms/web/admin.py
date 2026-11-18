"""Administration (Presentation layer): UC017 Manage Librarian Accounts, UC018 Configure Lending
Rules, the audit log (NFR-13) and the demonstration tools (scheduled jobs, demo date)."""
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from ..common.errors import BusinessError
from ..security.web import ADMINISTRATOR, requires
from .helpers import ok, show_error, svc

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/accounts", methods=["GET", "POST"])
@requires(ADMINISTRATOR)
def accounts():
    s = svc()
    if request.method == "POST":
        f, action = request.form, request.form.get("action")
        try:
            if action == "create":
                s.accounts.create(g.actor, f.get("full_name"), f.get("email"), f.get("role"), f.get("password"))
            elif action in ("disable", "enable"):
                s.accounts.set_status(g.actor, int(f["staff_id"]), "Disabled" if action == "disable" else "Active")
            elif action == "role":
                s.accounts.set_role(g.actor, int(f["staff_id"]), f.get("role"))
            elif action == "password":
                s.accounts.reset_password(g.actor, int(f["staff_id"]), f.get("password"))
            ok("saved")
        except BusinessError as e:
            show_error(e)
        return redirect(url_for("admin.accounts"))
    return render_template("admin/accounts.html", accounts=s.accounts.all())


@bp.route("/settings", methods=["GET", "POST"])
@requires(ADMINISTRATOR)
def settings():
    s = svc()
    if request.method == "POST":
        try:
            diff = s.settings.update(g.actor, request.form.to_dict())
            ok("settings.saved", count=len(diff))
        except BusinessError as e:
            show_error(e)
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", settings=s.settings.all())


@bp.route("/audit")
@requires(ADMINISTRATOR)
def audit():
    action = request.args.get("action") or None
    return render_template("admin/audit.html", entries=svc().audit.recent(300, action), action=action)


@bp.route("/tools", methods=["GET", "POST"])
@requires(ADMINISTRATOR)
def tools():
    s = svc()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "jobs":
            r = s.run_jobs()
            ok("jobs.done", payments=r["payments"], holds=r["holds"])
        elif action == "demo_date" and current_app.config.get("DEMO_TOOLS"):
            try:
                s.clock.set_offset_days(int(request.form.get("days", "0")))
                ok("saved")
            except ValueError:
                show_error(BusinessError("form.invalid"))
        return redirect(url_for("admin.tools"))
    return render_template("admin/tools.html", today=s.clock.today(), offset=s.clock.offset_days,
                           demo=current_app.config.get("DEMO_TOOLS"))
