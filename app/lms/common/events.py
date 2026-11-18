"""Observer pattern (report 4.2.4): a tiny event bus.

Services publish events inside a transaction; subscribers run only AFTER the commit, so a
mail failure can never undo a return (UC009 design note, TC-UC009-08).
"""
import logging

log = logging.getLogger(__name__)


class EventBus:
    def __init__(self):
        self._subscribers = {}

    def subscribe(self, event_type, handler):
        self._subscribers.setdefault(event_type, []).append(handler)

    def dispatch(self, event):
        for handler in self._subscribers.get(type(event), []):
            try:
                handler(event)
            except Exception:  # a subscriber failure is logged, never propagated
                log.exception("Event handler failed for %s", type(event).__name__)
