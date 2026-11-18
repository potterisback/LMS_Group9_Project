"""Composition root: builds the layers of report 4.1 and wires them together.

Presentation (web/) receives only this container and calls the facades; it never touches the
repositories or the adapters directly (checked by tests/test_architecture.py).
"""
from .admin.service import AccountService, ReportService, SettingsService
from .audit.service import AuditLogService
from .catalog.service import CatalogService
from .circulation.service import CirculationService
from .common.clock import AppClock
from .common.db import Database
from .common.events import EventBus
from .finance.fine_calculator import FineCalculator
from .finance.service import FinePaymentService
from .integration.mail import OutboxEmailAdapter, SmtpEmailAdapter
from .integration.notification import NotificationService
from .integration.payment import GatewayAdapter, MockPaymentGateway
from .member.service import MemberService
from .persistence.repositories import Repositories
from .rules.lending_rules import LendingRules
from .security.auth import AuthService


class Services:
    def __init__(self, config):
        self.clock = AppClock()
        self.bus = EventBus()
        self.db = Database(config["DATABASE"], self.bus)
        repos = Repositories(self.db)
        self.repos = repos
        self.rules = LendingRules(repos.settings)
        self.audit = AuditLogService(repos, self.clock)

        if config.get("MAIL_MODE") == "smtp":
            self.mail = SmtpEmailAdapter(config["SMTP_HOST"], int(config["SMTP_PORT"]),
                                         config["MAIL_FROM"], config.get("SMTP_USER"),
                                         config.get("SMTP_PASSWORD"))
        else:
            self.mail = OutboxEmailAdapter(self.clock)

        if config.get("GATEWAY") == "real":
            self.gateway = GatewayAdapter(config["GATEWAY_URL"], config["GATEWAY_KEY"])
        else:
            self.gateway = MockPaymentGateway(config["GATEWAY_KEY"])

        self.calculator = FineCalculator(self.rules)
        self.catalog = CatalogService(self.db, repos, self.audit)
        self.members = MemberService(self.db, repos, self.rules, self.audit, self.mail,
                                     self.clock, config["BASE_URL"])
        self.circulation = CirculationService(self.db, repos, self.rules, self.calculator,
                                              self.audit, self.clock)
        self.finance = FinePaymentService(self.db, repos, self.gateway, self.audit, self.clock)
        self.notifications = NotificationService(self.db, repos, self.mail, self.audit)
        self.notifications.register(self.bus)
        self.auth = AuthService(self.db, repos, self.audit, self.clock)
        self.accounts = AccountService(self.db, repos, self.audit)
        self.settings = SettingsService(self.db, repos, self.audit)
        self.reports = ReportService(repos, self.clock)

    def run_jobs(self):
        """Scheduled jobs (report 5.0): Pending payments (UC014 E4) and expired holds (BR7)."""
        return {"payments": self.finance.check_pending_payments(),
                "holds": self.circulation.expire_holds()}
