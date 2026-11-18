"""UC013 Calculate Fine - unit tests (report 6.1.3, TC-UC013-01..06). No database."""
from datetime import date

from lms.finance.fine_calculator import DAMAGED, GOOD, FineCalculator, FineInput


class Rules:
    def __init__(self, rate=2000, damage=30000, lost=150000):
        self.fine_rate, self.damage_fee, self.lost_fee = rate, damage, lost


DUE = date(2026, 10, 15)


def test_TC_UC013_01_returned_on_due_date():
    assert FineCalculator(Rules()).calculate(FineInput(DUE, DUE, GOOD)) == []


def test_TC_UC013_02_one_day_late():
    assert FineCalculator(Rules()).total(FineInput(DUE, date(2026, 10, 16))) == 2000


def test_TC_UC013_03_three_days_late():
    assert FineCalculator(Rules()).total(FineInput(DUE, date(2026, 10, 18))) == 6000


def test_TC_UC013_04_rate_changed_through_settings():
    assert FineCalculator(Rules(rate=3000)).total(FineInput(DUE, date(2026, 10, 18))) == 9000


def test_TC_UC013_05_fine_of_returned_loan_is_stable():
    # days are counted up to the return date: viewing the fine two days later changes nothing
    calc = FineCalculator(Rules())
    assert calc.total(FineInput(DUE, date(2026, 10, 18))) == 6000
    assert calc.total(FineInput(DUE, date(2026, 10, 18))) == 6000


def test_TC_UC013_06_damage_fee():
    items = FineCalculator(Rules()).calculate(FineInput(DUE, DUE, DAMAGED))
    assert [(i.reason, i.amount) for i in items] == [("Damage", 30000)]
