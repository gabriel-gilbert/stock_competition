"""Attack the real web API (Supabase REST) with a real student login, like a malicious script would.
Needs the seeded demo (python -m engine.db.seed_demo)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from engine.db.connection import connect, setting
from engine.db.seed_demo import DEMO_PASSWORD

API = setting("SUPABASE_URL", "http://127.0.0.1:54321")
ANON = setting("SUPABASE_ANON_KEY")


def call(method, path, body=None, token=None):
    headers = {"apikey": ANON, "Content-Type": "application/json", "Prefer": "return=representation"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API}{path}", method=method, headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or "null")


@pytest.fixture(scope="module")
def demo():
    if not ANON:
        pytest.skip("SUPABASE_ANON_KEY missing: run python -m engine.db.local_env")
    with connect() as c:
        row = c.execute("select id from public.competitions where slug = 'demo'").fetchone()
    if row is None:
        pytest.skip("demo not seeded (run: python -m engine.db.seed_demo)")
    status, tok = call("POST", "/auth/v1/token?grant_type=password",
                       {"email": "alice@demo.local", "password": DEMO_PASSWORD})
    assert status == 200, tok
    return {"cid": str(row["id"]), "token": tok["access_token"], "uid": tok["user"]["id"]}


def test_login_works_and_alice_sees_only_her_own_orders(demo):
    # (Alice may also be in the local practice competition: look at one competition.)
    status, rows = call("GET", f"/rest/v1/orders?select=participant_id&competition_id=eq.{demo['cid']}", token=demo["token"])
    assert status == 200 and len(rows) >= 3
    assert len({r["participant_id"] for r in rows}) == 1


@pytest.mark.parametrize("method,path,body", [
    ("PATCH", "/rest/v1/prices?security_id=eq.SYN:AAPL", {"close": 1}),
    ("POST", "/rest/v1/prices", {"security_id": "SYN:AAPL", "date": "2030-01-01", "close": 1, "source": "me"}),
    ("PATCH", "/rest/v1/orders?status=eq.REJECTED", {"status": "EXECUTED"}),
    ("DELETE", "/rest/v1/orders?id=not.is.null", None),
    ("POST", "/rest/v1/ledger_entries", {"kind": "INITIAL_CAPITAL", "ref": "x", "cash_delta_usd": 1e9}),
    ("PATCH", "/rest/v1/nav_snapshots?nav=gt.0", {"nav": 1e12}),
    ("PATCH", "/rest/v1/competition_settings?version=eq.1", {"starting_capital": 1e12}),
    ("POST", "/rest/v1/competition_admins", {"competition_id": "00000000-0000-0000-0000-000000000000"}),
])
def test_direct_writes_are_refused(demo, method, path, body):
    status, resp = call(method, path, body, token=demo["token"])
    assert status in (401, 403), (status, resp)
    assert resp.get("code") == "42501"  # permission denied


def test_private_functions_and_price_parameters_do_not_exist_for_the_api(demo):
    status, _ = call("POST", "/rest/v1/rpc/submit_order_at", {}, token=demo["token"])
    assert status == 404
    status, resp = call("POST", "/rest/v1/rpc/submit_order",
                        {"p_competition_id": demo["cid"], "p_security_id": "SYN:AAPL", "p_side": "BUY",
                         "p_amount_usd": 1000, "p_price": 1}, token=demo["token"])
    assert status == 404  # no function with a price parameter


def test_secure_function_works_through_the_api_and_enforces_the_window(demo):
    status, resp = call("POST", "/rest/v1/rpc/submit_order",
                        {"p_competition_id": demo["cid"], "p_security_id": "SYN:AAPL", "p_side": "BUY",
                         "p_amount_usd": 1000}, token=demo["token"])
    assert status == 200
    assert resp["status"] == "REJECTED"  # the demo has no open window today
    assert "WINDOW_CLOSED" in resp["reason"] or "COMPETITION_ENDED" in resp["reason"]


def test_anonymous_api_users_get_nothing_private(demo):
    for table in ("prices", "orders", "ledger_entries", "participants", "nav_snapshots", "audit_log"):
        status, rows = call("GET", f"/rest/v1/{table}?limit=5")
        assert (status == 200 and rows == []) or status in (401, 403), (table, status)
    status, _ = call("POST", "/rest/v1/rpc/submit_order", {"p_competition_id": demo["cid"],
                     "p_security_id": "SYN:AAPL", "p_side": "BUY", "p_amount_usd": 1})
    assert status in (401, 403, 404)


def test_organizer_can_approve_through_the_web_api(demo):
    """Regression: approving inserts the starting capital, and the deferred ledger check then ran with the
    website user's rights ("permission denied for function ledger_kind_order"). Approve exactly like the
    website does: a new student joins over HTTP, an organizer approves over HTTP, the capital is credited.
    Leaves one extra approved test student in the local demo (append-only tables)."""
    import uuid

    from engine.db.seed_demo import INVITE_CODE, create_auth_user

    email = f"api-approve-{uuid.uuid4().hex[:8]}@demo.local"
    create_auth_user(email, DEMO_PASSWORD, "API approve test")
    _, tok = call("POST", "/auth/v1/token?grant_type=password", {"email": email, "password": DEMO_PASSWORD})
    status, part = call("POST", "/rest/v1/rpc/join_competition",
                        {"p_invite_code": INVITE_CODE, "p_display_name": "API approve test"}, token=tok["access_token"])
    assert status == 200, part

    _, admin = call("POST", "/auth/v1/token?grant_type=password", {"email": "admin1@demo.local", "password": DEMO_PASSWORD})
    status, res = call("POST", "/rest/v1/rpc/admin_approve_participant", {"p_participant_id": part["id"]},
                       token=admin["access_token"])
    assert status == 200, res
    assert res["status"] == "APPROVED"

    status, cash = call("GET", f"/rest/v1/cash_balances?participant_id=eq.{part['id']}", token=tok["access_token"])
    assert status == 200 and float(cash[0]["cash_usd"]) == 1_000_000
