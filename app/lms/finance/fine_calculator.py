"""UC013 Calculate Fine with the Strategy pattern (report 4.2.4).

FineCalculator holds a list of FineRule objects; each rule produces at most one fine item and
reads its rate from LendingRules. A new fee type is a new rule class; callers do not change.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from .domain import DAMAGE, LOST, OVERDUE

GOOD, DAMAGED, LOST_COPY, UNCHECKED = "Good", "Damaged", "Lost", "Unchecked"


@dataclass(frozen=True)
class FineInput:
    due_date: date
    end_date: date            # return date, or the day the copy is declared lost
    condition: str = GOOD     # Good, Damaged, Lost or Unchecked (kiosk: TC-UC022-09)


@dataclass(frozen=True)
class FineItem:
    reason: str
    amount: int


class FineRule(ABC):
    @abstractmethod
    def apply(self, inp: FineInput, rules) -> Optional[FineItem]:
        ...


class OverdueFineRule(FineRule):
    """BR4: fine rate x overdue days (per copy). Days are counted up to the return date."""

    def apply(self, inp, rules):
        days = (inp.end_date - inp.due_date).days
        if days <= 0:
            return None
        return FineItem(OVERDUE, rules.fine_rate * days)


class DamageFeeRule(FineRule):
    """BR8: damaged copies are charged the configured damage fee."""

    def apply(self, inp, rules):
        return FineItem(DAMAGE, rules.damage_fee) if inp.condition == DAMAGED else None


class LostCopyFeeRule(FineRule):
    """BR8: lost copies are charged the configured replacement fee."""

    def apply(self, inp, rules):
        return FineItem(LOST, rules.lost_fee) if inp.condition == LOST_COPY else None


class FineCalculator:
    def __init__(self, rules, fine_rules: List[FineRule] = None):
        self._rules = rules
        self._fine_rules = fine_rules or [OverdueFineRule(), DamageFeeRule(), LostCopyFeeRule()]

    def calculate(self, inp: FineInput) -> List[FineItem]:
        items = []
        for rule in self._fine_rules:
            item = rule.apply(inp, self._rules)
            if item is not None and item.amount > 0:
                items.append(item)
        return items

    def total(self, inp: FineInput) -> int:
        return sum(i.amount for i in self.calculate(inp))
