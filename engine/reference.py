"""Reference data for supported exchanges (regular-session close times, local time).

Early closes (e.g. US half-days) must be added per year in `early_closes`, otherwise an order
submitted after an early close could fill at an already-known price. The market-data job
(milestone 3) fills these from an exchange calendar library.
"""
from __future__ import annotations

from datetime import time

from .models import Exchange

EXCHANGES: dict[str, Exchange] = {
    e.mic: e
    for e in [
        Exchange("XNYS", "New York Stock Exchange", "America/New_York", time(16, 0)),
        Exchange("XNAS", "Nasdaq", "America/New_York", time(16, 0)),
        Exchange("ARCX", "NYSE Arca (ETFs)", "America/New_York", time(16, 0)),
        Exchange("BATS", "Cboe BZX (ETFs)", "America/New_York", time(16, 0)),
        Exchange("XKRX", "Korea Exchange (KOSPI)", "Asia/Seoul", time(15, 30)),
        Exchange("XKOS", "Korea Exchange (KOSDAQ)", "Asia/Seoul", time(15, 30)),
        Exchange("XTAI", "Taiwan Stock Exchange", "Asia/Taipei", time(13, 30)),
        Exchange("XTKS", "Tokyo Stock Exchange", "Asia/Tokyo", time(15, 30)),
        Exchange("XHKG", "Hong Kong Exchange", "Asia/Hong_Kong", time(16, 0)),
        Exchange("XSHG", "Shanghai Stock Exchange", "Asia/Shanghai", time(15, 0)),
        Exchange("XSHE", "Shenzhen Stock Exchange", "Asia/Shanghai", time(15, 0)),
        Exchange("XPAR", "Euronext Paris", "Europe/Paris", time(17, 30)),
        Exchange("XAMS", "Euronext Amsterdam", "Europe/Amsterdam", time(17, 30)),
        Exchange("XETR", "Xetra (Frankfurt)", "Europe/Berlin", time(17, 30)),
        Exchange("XLON", "London Stock Exchange", "Europe/London", time(16, 30)),
        Exchange("XSWX", "SIX Swiss Exchange", "Europe/Zurich", time(17, 30)),
        Exchange("XASX", "Australian Securities Exchange", "Australia/Sydney", time(16, 0)),
    ]
}
