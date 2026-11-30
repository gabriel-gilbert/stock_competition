"""Admin tool: add, list or disable tradable securities. Unsupported symbols are refused up front,
so students can never pick something the system cannot price.

  python -m engine.db.securities add AAPL 005930.KS 2330.TW MC.PA SPY SSO:LEVERAGED_ETF
  python -m engine.db.securities list
  python -m engine.db.securities disable XNAS:AAPL

SYMBOL:KIND overrides the type (Yahoo can't tell a leveraged ETF from a normal one).
"""
from __future__ import annotations

import argparse
import json
import sys

from ..models import SecurityKind
from ..reference import EXCHANGES, is_london_copy
from .connection import connect


def add(conn, symbols: list[str], resolver) -> list[str]:
    msgs = []
    for raw in symbols:
        sym, _, kind_override = raw.partition(":")
        try:
            info = resolver.resolve(sym)
        except Exception as exc:
            msgs.append(f"REFUSED {sym}: {exc}")
            continue
        if is_london_copy(info["symbol"], info["mic"]):
            msgs.append(f"REFUSED {sym}: London copy of a foreign security (no real London close); "
                        "use its home listing instead")
            continue
        kind = SecurityKind(kind_override.upper()) if kind_override else info["kind"]
        if kind == SecurityKind.FUND:
            msgs.append(f"REFUSED {sym}: mutual funds need explicit approval (use :FUND only if the organizers agree)")
            if not kind_override:
                continue
        ex = EXCHANGES[info["mic"]]
        with conn.transaction():
            conn.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s,%s,%s,%s) on conflict do nothing",
                         [ex.mic, ex.name, ex.tz, ex.close_time])
            cur = conn.execute(
                "insert into public.securities (id, symbol, mic, currency, name, kind, eligible) values (%s,%s,%s,%s,%s,%s,true) "
                "on conflict (id) do update set eligible = true, kind = excluded.kind returning (xmax = 0) as inserted",
                [info["id"], info["symbol"], info["mic"], info["currency"], info["name"][:200], kind.value])
            new = cur.fetchone()["inserted"]
            conn.execute("insert into public.audit_log (actor, action, detail) values ('admin-cli', 'ADD_SECURITY', %s)",
                         [json.dumps({**info, "kind": kind.value})])
        msgs.append(f"{'ADDED' if new else 'UPDATED'} {info['id']}  {info['name']}  ({ex.name}, {info['currency']}, {kind.value})")
    return msgs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Manage tradable securities")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("symbols", nargs="+")
    sub.add_parser("list")
    d = sub.add_parser("disable"); d.add_argument("ids", nargs="+")
    args = ap.parse_args(argv)
    with connect() as conn:
        if args.cmd == "add":
            from ..providers.yahoo import YahooProvider

            for m in add(conn, args.symbols, YahooProvider()):
                print(m)
            print("Run `python -m engine.db.market_update` to download their price history.")
        elif args.cmd == "list":
            # Securities added by hand or by request, plus any that have prices (held or ordered).
            # The ~31,000-entry catalog is only counted: search it on the website.
            for r in conn.execute("select s.*, f.fetched_through from public.securities s left join public.price_fetch_status f "
                                  "on f.security_id = s.id where s.feed = 'YAHOO' and (s.source <> 'CATALOG' "
                                  "or f.fetched_through is not null) order by s.id"):
                print(f"{'  ' if r['eligible'] else 'X '}{r['id']:<16} {r['symbol']:<12} {r['currency']} {r['kind']:<14} "
                      f"prices through {r['fetched_through']}  {r['name']}")
            n = conn.execute("select count(*) as n from public.securities where source = 'CATALOG'").fetchone()["n"]
            print(f"(+ {n} catalog securities: stocks >= USD 1B and ETFs; full price history once someone orders them)")
        else:
            with conn.transaction():
                for sid in args.ids:
                    conn.execute("update public.securities set eligible = false where id = %s", [sid])
                    conn.execute("insert into public.audit_log (actor, action, detail) values ('admin-cli', 'DISABLE_SECURITY', %s)",
                                 [json.dumps({"security_id": sid})])
            print("Disabled (students who hold them keep them and can still sell).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
