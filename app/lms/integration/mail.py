"""Email Adapter (report 4.1.1 Integration layer).

OutboxEmailAdapter keeps the messages in memory and shows them on the staff Outbox page
(development and course demonstration). SmtpEmailAdapter sends through an SMTP server over TLS
(production profile).
"""
import logging
import smtplib
import threading
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage

log = logging.getLogger(__name__)


class MailError(Exception):
    pass


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str
    sent_at: datetime


class EmailAdapter(ABC):
    @abstractmethod
    def send(self, to: str, subject: str, body: str):
        ...


class OutboxEmailAdapter(EmailAdapter):
    def __init__(self, clock, capacity=200):
        self._clock = clock
        self._lock = threading.Lock()
        self.messages = deque(maxlen=capacity)
        self.fail = False          # tests and demo: simulate a stopped mail server

    def send(self, to, subject, body):
        if self.fail:
            raise MailError("mail server unavailable")
        with self._lock:
            self.messages.appendleft(Mail(to, subject, body, self._clock.now()))
        log.info("MAIL to=%s subject=%s", to, subject)

    def to(self, address):
        return [m for m in self.messages if m.to == address]


class SmtpEmailAdapter(EmailAdapter):
    def __init__(self, host, port, sender, user=None, password=None, use_tls=True):
        self.host, self.port, self.sender = host, port, sender
        self.user, self.password, self.use_tls = user, password, use_tls

    def send(self, to, subject, body):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
                if self.use_tls:
                    smtp.starttls()
                if self.user:
                    smtp.login(self.user, self.password)
                smtp.send_message(msg)
        except Exception as exc:
            raise MailError(str(exc)) from exc
