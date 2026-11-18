"""Library Management System - IT3120E Systems Analysis and Design group project.

create_app() builds one deployable web application (report 4.1.0): the reader portal, the staff
portal and the kiosk pages share the same business layer.
"""
import logging
import os
import threading
import time
from datetime import timedelta
from pathlib import Path

from flask import Flask, render_template, request, session

from .common.errors import BusinessError
from .common.formats import fdate, fdatetime, vnd
from .i18n import current_lang, translate
from .security.web import check_csrf, csrf_token, current_actor, enforce_idle_timeout
from .services import Services

log = logging.getLogger(__name__)


def create_app(config=None):
    app = Flask(__name__, instance_path=str(Path.cwd() / "instance"))
    app.config.update(
        SECRET_KEY=os.environ.get("LMS_SECRET_KEY", "dev-only-secret-change-me"),
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),        # NFR-11
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("LMS_PROFILE") == "prod",
        DATABASE=os.environ.get("LMS_DB", str(Path(app.instance_path) / "lms.sqlite3")),
        BASE_URL=os.environ.get("LMS_BASE_URL", "http://localhost:5000"),
        MAIL_MODE=os.environ.get("LMS_MAIL_MODE", "outbox"),
        MAIL_FROM=os.environ.get("LMS_MAIL_FROM", "library@lms.local"),
        SMTP_HOST=os.environ.get("LMS_SMTP_HOST", "localhost"),
        SMTP_PORT=os.environ.get("LMS_SMTP_PORT", "587"),
        SMTP_USER=os.environ.get("LMS_SMTP_USER"),
        SMTP_PASSWORD=os.environ.get("LMS_SMTP_PASSWORD"),
        GATEWAY=os.environ.get("LMS_GATEWAY", "mock"),
        GATEWAY_URL=os.environ.get("LMS_GATEWAY_URL", "https://sandbox.payment.example"),
        GATEWAY_KEY=os.environ.get("LMS_GATEWAY_KEY", "dev-only-signing-key"),
        DEMO_DATA=os.environ.get("LMS_DEMO_DATA", "1") == "1",
        DEMO_TOOLS=os.environ.get("LMS_PROFILE", "dev") != "prod",
        SCHEDULER=os.environ.get("LMS_SCHEDULER", "1") == "1",
        CSRF_EXEMPT=(),
    )
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    services = Services(app.config)
    app.extensions["lms"] = services
    services.db.migrate()                                    # like Flyway at first start (5.2.4)
    if app.config["DEMO_DATA"]:
        from .demo_data import load_demo_data
        load_demo_data(services)

    from .integration.mock_gateway_web import bp as mock_bp
    from .web.admin import bp as admin_bp
    from .web.kiosk import bp as kiosk_bp
    from .web.reader import bp as reader_bp
    from .web.staff import bp as staff_bp
    for bp in (reader_bp, staff_bp, kiosk_bp, admin_bp, mock_bp):
        app.register_blueprint(bp)

    app.before_request(enforce_idle_timeout)
    app.before_request(check_csrf)

    @app.context_processor
    def inject():
        return {"t": translate, "lang": current_lang(), "actor": current_actor(),
                "csrf_token": csrf_token, "vnd": vnd, "fdate": fdate, "fdatetime": fdatetime,
                "today": services.clock.today()}

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("error.html", code=403, message=translate("auth.forbidden")), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", code=404, message=translate("error.not_found")), 404

    @app.errorhandler(400)
    def bad_request(e):
        return render_template("error.html", code=400, message=translate("error.bad_request")), 400

    @app.errorhandler(500)
    def server_error(_):
        return render_template("error.html", code=500, message=translate("error.database")), 500

    @app.route("/health")
    def health():
        services.db.scalar("SELECT 1")
        return {"status": "UP"}

    @app.cli.command("run-jobs")
    def run_jobs_cmd():
        """Run the scheduled jobs once (pending payments, expired holds)."""
        print(services.run_jobs())

    @app.cli.command("create-admin")
    def create_admin_cmd():
        """One-time command that creates the first Administrator (report 5.2.4 step 4)."""
        import getpass
        name = input("Full name: ")
        email = input("Email: ")
        pw = getpass.getpass("Password (min 8): ")
        s = services.accounts.create(None, name, email, "Administrator", pw)
        print(f"Administrator {s.email} created (id {s.staff_id}).")

    if app.config["SCHEDULER"] and not app.config.get("TESTING"):
        _start_scheduler(services)
    return app


def _start_scheduler(services, every_seconds=60):
    """Background jobs (report 5.0 'Scheduling'): Pending payments (UC014 E4) and expired holds (BR7)."""
    def loop():
        while True:
            time.sleep(every_seconds)
            try:
                services.run_jobs()
            except Exception:
                log.exception("scheduled job failed")
    threading.Thread(target=loop, name="lms-jobs", daemon=True).start()
