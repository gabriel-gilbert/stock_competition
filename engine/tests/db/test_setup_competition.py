"""Creating a real competition for the organizers (engine/db/setup_competition.py)."""
from datetime import date, timedelta

import pytest

from engine.db.setup_competition import setup
from engine.models import SecurityKind

from .conftest import new_user


class FakeResolver:
    def resolve(self, symbol):
        return {"symbol": symbol, "mic": "ARCX", "currency": "USD", "kind": SecurityKind.ETF,
                "name": "S&P 500 ETF", "id": f"ARCX:{symbol}"}


def email_of(conn, uid):
    return conn.execute("select email from auth.users where id = %s", [uid]).fetchone()["email"]


def test_creates_a_real_competition_with_the_agreed_default_rules(conn):
    a1, a2 = new_user(conn, "org1"), new_user(conn, "org2")
    log = setup(conn, name="EMF Test 2027", slug="zz-emf-test", launch=date(2027, 3, 1), end=date(2027, 6, 30),
                admins=[email_of(conn, a1), email_of(conn, a2)], invite="ZZ-JOIN-2027", uses=60, resolver=FakeResolver())
    assert log[-1].startswith("Created.")
    comp = conn.execute("select * from public.competitions where slug = 'zz-emf-test'").fetchone()
    assert comp["dataset"] == "REAL"
    s = conn.execute("select * from public.current_settings where competition_id = %s", [comp["id"]]).fetchone()
    assert (s["trading_mode"], s["fractional_shares"], float(s["transaction_cost_bps"]), float(s["transaction_cost_cap_usd"]),
            s["initial_price_mode"], s["max_holdings"], float(s["starting_capital"])) == \
           ("CONTINUOUS", True, 5.0, 10.0, "NEXT_CLOSE", 10, 1_000_000.0)
    assert str(s["initial_deadline"]).startswith("2027-02-28 16:00")  # trading starts Monday 1 March 00:00 Beijing
    assert conn.execute("select count(*) as n from public.competition_admins where competition_id = %s",
                        [comp["id"]]).fetchone()["n"] == 2
    assert conn.execute("select max_uses from public.invite_codes where code = 'ZZ-JOIN-2027'").fetchone()["max_uses"] == 60
    benches = conn.execute("select p.display_name, o.* from public.participants p join public.orders o on o.participant_id = p.id "
                           "where p.competition_id = %s and p.is_benchmark order by p.display_name", [comp["id"]]).fetchall()
    assert len(benches) == 8
    by = {b["display_name"]: b for b in benches}
    assert by["S&P 500 benchmark"]["security_id"].endswith(":SPY") and by["Nasdaq 100 benchmark"]["security_id"].endswith(":QQQ")
    for b in benches:  # all start together: one second before trading starts, whole capital
        assert b["status"] == "ACCEPTED" and b["kind"] == "INITIAL" and float(b["amount_usd"]) == 1_000_000.0
        assert b["submitted_at"] == s["initial_deadline"] - timedelta(seconds=1)


def test_adding_benchmarks_twice_adds_nothing_and_only_adds_the_missing_ones(conn):
    from engine.db.benchmarks import add_benchmarks
    from engine.tests.helpers import make_settings

    from .conftest import create_competition

    cid, _ = create_competition(conn, make_settings())
    first = add_benchmarks(conn, cid, only=["S&P 500", "Nasdaq 100"], resolver=FakeResolver())
    assert [x.split(":")[0] for x in first if "added" in x] == ["S&P 500", "Nasdaq 100"]
    log = add_benchmarks(conn, cid, resolver=FakeResolver())
    assert sum(x.endswith("already there") for x in log) == 2
    assert sum(": added (" in x for x in log) == 6
    assert all(x.endswith("already there") for x in add_benchmarks(conn, cid, resolver=FakeResolver()))
    assert conn.execute("select count(*) as n from public.participants where competition_id = %s and is_benchmark",
                        [cid]).fetchone()["n"] == 8
    with pytest.raises(SystemExit, match="Unknown benchmark"):
        add_benchmarks(conn, cid, only=["Dow Jones"])


@pytest.mark.parametrize("kw,msg", [
    (dict(launch=date(2027, 3, 2)), "must be a Monday"),
    (dict(admins=["nobody-zz@example.com"]), "sign up on the website first"),
    (dict(invite="SHORT"), "at least 6 characters"),
    (dict(end=date(2027, 2, 1)), "after --launch"),
])
def test_refuses_bad_input_without_changing_anything(conn, kw, msg):
    a1 = new_user(conn, "org1")
    args = dict(name="X", slug="zz-bad", launch=date(2027, 3, 1), end=None, admins=[email_of(conn, a1)],
                invite="ZZ-JOIN-OK", uses=10, resolver=FakeResolver())
    args.update(kw)
    with pytest.raises(SystemExit, match=msg):
        setup(conn, **args)
    assert conn.execute("select count(*) as n from public.competitions where slug = 'zz-bad'").fetchone()["n"] == 0


def test_dry_run_changes_nothing(conn):
    a1 = new_user(conn, "org1")
    log = setup(conn, name="X", slug="zz-dry", launch=date(2027, 3, 1), end=None, admins=[email_of(conn, a1)],
                invite="ZZ-DRY-RUN", uses=10, dry_run=True)
    assert "dry run" in log[-1]
    assert conn.execute("select count(*) as n from public.competitions where slug = 'zz-dry'").fetchone()["n"] == 0
