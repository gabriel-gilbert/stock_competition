"""Who can read and write what - enforced by the database itself."""
from __future__ import annotations

import psycopg
import pytest

from engine.tests.helpers import DEADLINE, LAUNCH, flat_market, make_settings, utc

from .conftest import add_participant, as_user, create_competition, load_market, make_admin

WEB_ROLES = ("anon", "authenticated")
STUDENT_CALLABLE = {"submit_order", "submit_initial_portfolio", "cancel_order", "join_competition",
                    "admin_approve_participant", "admin_create_invite", "admin_update_settings",
                    "admin_upsert_window", "admin_set_security_eligibility", "admin_resolve_exception",
                    "admin_request_recompute", "request_security", "admin_decide_security_request",
                    "classmate_holdings", "classmate_trades", "class_holdings", "class_performance",
                    "set_dividend_choice", "holding_costs", "price_changes"}
# Read-only and harmless: "when is this market's next close?" (public calendar facts, no data access)
READ_ONLY_CALLABLE = {"next_close", "next_closes", "search_securities"}


@pytest.fixture
def world(conn):
    load_market(conn, flat_market())
    cid, _ = create_competition(conn, make_settings())
    a_uid, a_pid = add_participant(conn, cid, "Ann")
    b_uid, b_pid = add_participant(conn, cid, "Bob")
    admin = make_admin(conn, cid)
    outsider_cid, _ = create_competition(conn, make_settings())
    x_uid, _ = add_participant(conn, outsider_cid, "Xena")
    for pid in (a_pid, b_pid):
        conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, "
                     "status, submitted_at) values (%s,%s,'US:AAA','BUY','INITIAL',1000,'ACCEPTED',%s)",
                     [cid, pid, utc(2026, 1, 3)])
        conn.execute("insert into public.stats_snapshots (participant_id, as_of, nav, cumulative_return, n_observations, "
                     "holdings_count, risk_ranking_eligible) values (%s,%s,1000000,0,1,0,false)", [pid, LAUNCH])
        conn.execute("insert into public.nav_snapshots (participant_id, date, nav, cash, securities_value, status, holdings) "
                     "values (%s,%s,1000000,1000000,0,'FINAL','[{\"security_id\":\"US:AAA\"}]')", [pid, LAUNCH])
    return dict(cid=cid, a=a_uid, a_pid=a_pid, b=b_uid, b_pid=b_pid, admin=admin, outsider=x_uid)


# ---- structural guarantees -------------------------------------------------------------------
def test_row_level_security_is_on_for_every_table(conn):
    missing = conn.execute("select tablename from pg_tables where schemaname = 'public' and not rowsecurity").fetchall()
    assert missing == []


def test_web_roles_have_no_write_privilege_on_any_table_or_view(conn):
    objs = [r["n"] for r in conn.execute(
        "select c.relname as n from pg_class c join pg_namespace s on s.oid = c.relnamespace "
        "where s.nspname = 'public' and c.relkind in ('r','v','m','p')")]
    assert len(objs) > 25
    bad = [(o, role, priv) for o in objs for role in WEB_ROLES for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE")
           if conn.execute("select has_table_privilege(%s, %s, %s) as ok", [role, f"public.{o}", priv]).fetchone()["ok"]]
    assert bad == []


def test_only_the_intended_functions_are_callable_from_the_website(conn):
    callable_by = lambda role: {r["proname"] for r in conn.execute(
        "select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname in ('public', 'private') and has_function_privilege(%s, p.oid, 'EXECUTE') "
        "and p.proname not in ('is_admin','is_member','owns_participant','admin_of_participant','is_any_admin')",
        [role])}
    assert callable_by("anon") == READ_ONLY_CALLABLE
    assert callable_by("authenticated") == STUDENT_CALLABLE | READ_ONLY_CALLABLE


def test_every_definer_function_pins_its_search_path(conn):
    unsafe = conn.execute(
        "select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname in ('public','private') and p.prosecdef "
        "and not coalesce('search_path=\"\"' = any (p.proconfig), false)").fetchall()
    assert unsafe == []


# ---- students cannot write anything directly --------------------------------------------------
ATTACKS = [
    ("change a price", "update public.prices set close = 1 where security_id = 'US:AAA'"),
    ("insert a price", "insert into public.prices (security_id, date, close, source) values ('US:AAA', '2030-01-01', 1, 'me')"),
    ("change an FX rate", "update public.fx_rates set usd_per_unit = 1"),
    ("fake a dividend", "insert into public.corporate_actions (id, security_id, kind, ex_date, amount, source) "
                        "values ('x', 'US:AAA', 'DIVIDEND', '2026-02-02', 100, 'me')"),
    ("give themselves cash", "insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, cash_delta_usd) "
                             "select id, 'INITIAL_CAPITAL', 'more', '2026-01-02', now(), 1e9 from public.participants limit 1"),
    ("edit their ledger", "update public.ledger_entries set cash_delta_usd = 1e9"),
    ("mark an order executed", "update public.orders set status = 'EXECUTED'"),
    ("backdate an order", "update public.orders set submitted_at = '2020-01-01'"),
    ("delete an order", "delete from public.orders"),
    ("fake an execution", "insert into public.executions (order_id, participant_id, security_id, side, fill_date, fill_at, "
                          "quantity, price_local, currency, fx_usd_per_unit, gross_usd, fee_usd, price_source, fx_source) "
                          "select id, participant_id, security_id, side, '2026-01-02', now(), 1, 0.01, 'USD', 1, 0, 0, 'me', 'me' "
                          "from public.orders limit 1"),
    ("edit their NAV", "update public.nav_snapshots set nav = 1e9"),
    ("change the rules", "insert into public.competition_settings (competition_id, version, launch_date, initial_deadline) "
                         "select id, 99, '2026-01-05', now() from public.competitions limit 1"),
    ("change the leaderboard", "update public.leaderboard_snapshots set rank_return = 1"),
    ("make themselves admin", "insert into public.competition_admins select id, auth.uid() from public.competitions limit 1"),
    ("change their starting capital", "update public.competition_settings set starting_capital = 1e12"),
    ("open a trading window", "insert into public.trading_windows (competition_id, label, opens_at, closes_at) "
                              "select id, 'mine', now(), now() + interval '1 day' from public.competitions limit 1"),
    ("hide the audit log", "delete from public.audit_log"),
]


@pytest.mark.parametrize("name,sql", ATTACKS, ids=[a[0] for a in ATTACKS])
def test_student_cannot_write_directly(conn, world, name, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with as_user(conn, world["a"]):
            conn.execute(sql)


@pytest.mark.parametrize("name,sql", ATTACKS[:6], ids=[a[0] for a in ATTACKS[:6]])
def test_admin_cannot_write_financial_tables_directly_either(conn, world, name, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with as_user(conn, world["admin"]):
            conn.execute(sql)


# ---- reading --------------------------------------------------------------------------------
def count(conn, sql):
    return conn.execute(sql).fetchone()["n"]


def test_students_see_only_their_own_private_records(conn, world):
    for uid, pid in ((world["a"], world["a_pid"]), (world["b"], world["b_pid"])):
        with as_user(conn, uid):
            rows = conn.execute("select distinct participant_id::text as p from public.orders").fetchall()
            assert [r["p"] for r in rows] == [pid]
            assert {r["p"] for r in conn.execute("select participant_id::text as p from public.ledger_entries")} == {pid}
            assert {r["p"] for r in conn.execute("select participant_id::text as p from public.nav_snapshots")} == {pid}
            assert count(conn, "select count(*) as n from public.participants") == 1
            assert count(conn, "select count(*) as n from public.audit_log") == 0
            assert count(conn, "select count(*) as n from public.invite_codes") == 0


def test_classmates_performance_is_visible_but_holdings_are_not(conn, world):
    with as_user(conn, world["a"]):
        names = {r["display_name"] for r in conn.execute(
            "select display_name from public.public_performance where competition_id = %s", [world["cid"]])}
        assert names == {"Ann", "Bob"}
        cols = {r["column_name"] for r in conn.execute(
            "select column_name from information_schema.columns where table_name = 'public_nav_series'")}
        assert "holdings" not in cols and "nav" in cols
    with as_user(conn, world["outsider"]):  # member of another competition sees nothing here
        assert count(conn, f"select count(*) as n from public.public_performance where competition_id = '{world['cid']}'") == 0


def test_anonymous_visitors_see_rules_but_no_prices_or_people(conn, world):
    with as_user(conn, None, role="anon"):
        assert count(conn, "select count(*) as n from public.competition_settings") >= 1
        assert count(conn, "select count(*) as n from public.securities") >= 1
        assert count(conn, "select count(*) as n from public.prices") == 0
        assert count(conn, "select count(*) as n from public.participants") == 0
        assert count(conn, "select count(*) as n from public.orders") == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():  # own savepoint, so the refused statement doesn't abort the rest
                conn.execute("select * from public.public_performance")


def test_admins_see_everything_in_their_competition(conn, world):
    with as_user(conn, world["admin"]):
        assert count(conn, f"select count(*) as n from public.orders where competition_id = '{world['cid']}'") == 2
        assert count(conn, f"select count(*) as n from public.participants where competition_id = '{world['cid']}'") == 2


# ---- integrity triggers hold even for the job / database owner --------------------------------
@pytest.mark.parametrize("sql", [
    "update public.ledger_entries set cash_delta_usd = cash_delta_usd + 1",
    "delete from public.ledger_entries",
    "update public.audit_log set action = 'x'",
    "delete from public.audit_log",
    "update public.competition_settings set max_holdings = 99",
    "delete from public.orders",
    "delete from public.prices",
])
def test_append_only_rules_apply_even_to_the_job(conn, world, sql):
    conn.execute("insert into public.audit_log (actor, action) values ('t', 't')")
    with pytest.raises(psycopg.errors.RaiseException, match="APPEND_ONLY"):
        with conn.transaction():
            conn.execute(sql)


def test_ledger_can_never_go_negative(conn, world):
    with pytest.raises(psycopg.errors.RaiseException, match="LEDGER_INVARIANT"):
        with conn.transaction():
            conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                         "security_id, share_delta, cash_delta_usd) values (%s,'BUY','x','2026-02-02',%s,'US:AAA',1,-2000000)",
                         [world["a_pid"], utc(2026, 2, 2, 21)])
            conn.execute("set constraints all immediate")
    with pytest.raises(psycopg.errors.RaiseException, match="LEDGER_INVARIANT"):
        with conn.transaction():
            conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                         "security_id, share_delta, cash_delta_usd) values (%s,'SELL','y','2026-02-02',%s,'US:AAA',-1,100)",
                         [world["a_pid"], utc(2026, 2, 2, 21)])
            conn.execute("set constraints all immediate")


def test_ledger_entry_cannot_be_recorded_twice(conn, world):
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction():
            conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                         "cash_delta_usd) values (%s,'INITIAL_CAPITAL','capital','2026-01-02',now(),1)", [world["a_pid"]])


def test_order_status_and_fields_are_protected(conn, world):
    oid = conn.execute("select id from public.orders where participant_id = %s", [world["a_pid"]]).fetchone()["id"]
    conn.execute("update public.orders set status = 'EXECUTED' where id = %s", [oid])
    with pytest.raises(psycopg.errors.RaiseException, match="ORDER_STATUS"):
        with conn.transaction():
            conn.execute("update public.orders set status = 'ACCEPTED' where id = %s", [oid])
    with pytest.raises(psycopg.errors.RaiseException, match="ORDER_IMMUTABLE"):
        with conn.transaction():
            conn.execute("update public.orders set amount_usd = 5 where id = %s", [oid])


def test_price_corrections_keep_the_old_value(conn, world):
    conn.execute("update public.prices set close = 101, source = 'CORRECTED' where security_id = 'US:AAA' and date = %s", [LAUNCH])
    rev = conn.execute("select * from public.price_revisions where security_id = 'US:AAA' and date = %s", [LAUNCH]).fetchone()
    assert rev["old_close"] == 100 and rev["new_close"] == 101 and rev["old_source"] == "SYNTHETIC"


def test_nav_recompute_keeps_history(conn, world):
    conn.execute("update public.nav_snapshots set nav = 999 where participant_id = %s and date = %s", [world["a_pid"], LAUNCH])
    h = conn.execute("select nav from public.nav_snapshot_history where participant_id = %s", [world["a_pid"]]).fetchone()
    assert h["nav"] == 1000000
