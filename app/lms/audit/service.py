"""Audit log (cross-cutting, NFR-13): one entry per loan, return, fine, payment, account and settings change.

Entries are written inside the business transaction, so an action and its log entry are saved
together or not at all.
"""
from ..common.actor import Actor


class AuditLogService:
    def __init__(self, repos, clock):
        self._repo = repos.audit
        self._clock = clock

    def log(self, actor: Actor, action: str, details: str = ""):
        self._repo.add(actor.type if actor else "System", actor.id if actor else None,
                       action, details, self._clock.now())

    def recent(self, limit=200, action=None):
        return self._repo.recent(limit, action)
