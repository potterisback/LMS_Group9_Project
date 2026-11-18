"""LendingRules (report 4.1.1): the business-level view of the configurable rule values.

No rule value is written in code (NFR-20). Every call reads the current setting, so a change
made by an Administrator in UC018 applies to the next transaction without redeploying.
"""

DEFAULTS = {
    "loan_limit": 5,                 # BR1
    "loan_period_days": 14,          # BR2
    "renewal_limit": 1,              # BR3
    "fine_rate_vnd_per_day": 2000,   # BR4
    "reservation_limit": 3,          # BR6
    "hold_days": 3,                  # BR7
    "damage_fee_vnd": 30000,         # BR8
    "lost_fee_vnd": 150000,          # BR8
    "kiosk_timeout_seconds": 60,     # BR9
    "kiosk_max_pin_attempts": 3,     # BR10
}

DESCRIPTIONS = {
    "loan_limit": "BR1 - maximum active loans per member",
    "loan_period_days": "BR2 - loan period in days",
    "renewal_limit": "BR3 - renewals allowed per loan",
    "fine_rate_vnd_per_day": "BR4 - overdue fine per day per copy (VND)",
    "reservation_limit": "BR6 - maximum active reservations per member",
    "hold_days": "BR7 - days a returned copy is held for the first reader",
    "damage_fee_vnd": "BR8 - damage fee (VND)",
    "lost_fee_vnd": "BR8 - lost copy replacement fee (VND)",
    "kiosk_timeout_seconds": "BR9 - kiosk inactivity timeout (seconds)",
    "kiosk_max_pin_attempts": "BR10 - wrong PIN attempts before kiosk lock",
}


class LendingRules:
    def __init__(self, settings_repo):
        self._settings = settings_repo

    def _int(self, key: str) -> int:
        value = self._settings.get(key)
        return int(value) if value is not None else DEFAULTS[key]

    @property
    def loan_limit(self): return self._int("loan_limit")

    @property
    def loan_period_days(self): return self._int("loan_period_days")

    @property
    def renewal_limit(self): return self._int("renewal_limit")

    @property
    def fine_rate(self): return self._int("fine_rate_vnd_per_day")

    @property
    def reservation_limit(self): return self._int("reservation_limit")

    @property
    def hold_days(self): return self._int("hold_days")

    @property
    def damage_fee(self): return self._int("damage_fee_vnd")

    @property
    def lost_fee(self): return self._int("lost_fee_vnd")

    @property
    def kiosk_timeout_seconds(self): return self._int("kiosk_timeout_seconds")

    @property
    def kiosk_max_pin_attempts(self): return self._int("kiosk_max_pin_attempts")
