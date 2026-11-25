"""Which exchanges does each scheduled intraday run pick up? (summer and winter time)"""
from datetime import datetime

import pytest

from engine.calendar import UTC
from engine.db.intraday import due_exchanges, valuation_day

ASIA = {"XKRX", "XKOS", "XTKS", "XTAI", "XASX"}
CHINA = {"XSHG", "XSHE"}
EUROPE = {"XPAR", "XAMS", "XETR", "XLON", "XSWX"}
US = {"XNYS", "XNAS", "ARCX", "BATS"}


def at(y, m, d, h, mi):
    return datetime(y, m, d, h, mi, tzinfo=UTC)


@pytest.mark.parametrize("now,must,must_not", [
    (at(2026, 2, 2, 7, 35), ASIA, US | EUROPE),             # winter Monday, Asia run
    (at(2026, 2, 2, 8, 5), CHINA, US | EUROPE),             # Shanghai/Shenzhen closed 07:00
    (at(2026, 2, 2, 9, 5), {"XHKG"}, US | EUROPE),          # Hong Kong closed 08:00
    (at(2026, 2, 2, 17, 35), EUROPE, US),                    # winter: Europe closed 16:30
    (at(2026, 7, 6, 16, 35), EUROPE, US),                    # summer: Europe closed 15:30
    (at(2026, 2, 2, 22, 5), US, set()),                      # winter: New York closed 21:00
    (at(2026, 7, 6, 21, 5), US, set()),                      # summer: New York closed 20:00
])
def test_each_scheduled_run_finds_its_markets(now, must, must_not):
    due = set(due_exchanges(now))
    assert must <= due
    assert not (must_not & due)


def test_nothing_is_due_too_early_or_on_a_weekend():
    assert "XNYS" not in due_exchanges(at(2026, 2, 2, 21, 30))  # only 30 minutes after the close
    assert due_exchanges(at(2026, 2, 7, 12, 0)) == []           # Saturday midday


def test_valuation_day():
    assert str(valuation_day(at(2026, 2, 2, 22, 5))) == "2026-02-02"
    assert str(valuation_day(at(2026, 2, 7, 12, 0))) == "2026-02-06"


def test_a_catch_up_run_can_look_further_back():
    from datetime import timedelta

    late = at(2026, 11, 25, 12, 30)  # Korea closed 06:30 UTC; GitHub skipped the 07:35 run
    assert "XKRX" not in due_exchanges(late)                           # normal 4-hour window
    assert "XKRX" in due_exchanges(late, timedelta(hours=12))          # catch-up run
    assert not (US & set(due_exchanges(late, timedelta(hours=12))))   # New York (21:00 yesterday) stays out


def test_catch_up_window_is_limited():
    from engine.db.intraday import main

    for bad in ("0", "21", "-3"):
        with pytest.raises(SystemExit):
            main(["--lookback-hours", bad])
