"""Supabase's timer starts the GitHub jobs (migration 20261125000005_job_scheduler.sql).

Every test runs in a rolled-back transaction, so the queued web request is never sent: pg_net only
sends requests that were committed.
"""
from __future__ import annotations

import re
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[3]


def queued(conn):
    return conn.execute("select id, method, url, headers, convert_from(body, 'utf8') as body "
                        "from net.http_request_queue where url like 'https://api.github.com/%%'").fetchall()


def test_without_a_token_nothing_is_sent(conn):
    conn.execute("delete from vault.secrets where name = 'github_actions_token'")
    assert conn.execute("select private.start_github_job('intraday.yml') as id").fetchone()["id"] is None
    assert queued(conn) == []


def test_with_a_token_github_is_asked_to_start_the_workflow_on_main(conn):
    conn.execute("delete from vault.secrets where name = 'github_actions_token'")
    conn.execute("select vault.create_secret('  test-token-123 ', 'github_actions_token')")
    rid = conn.execute("select private.start_github_job('daily.yml') as id").fetchone()["id"]
    [req] = queued(conn)
    assert req["id"] == rid and req["method"] == "POST"
    assert req["url"] == ("https://api.github.com/repos/gabriel-gilbert/stock_competition/actions/workflows/"
                          "daily.yml/dispatches")
    assert req["headers"]["Authorization"] == "Bearer test-token-123"
    assert req["headers"]["User-Agent"]  # GitHub refuses requests without one
    assert '"ref": "main"' in req["body"]


def test_only_the_two_job_workflows_can_be_started(conn):
    for bad in ("backup.yml", "../../evil", None):
        with pytest.raises(psycopg.errors.RaiseException):
            with conn.transaction():
                conn.execute("select private.start_github_job(%s)", [bad])


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_the_website_cannot_start_jobs(conn, role):
    assert not conn.execute("select has_function_privilege(%s, 'private.start_github_job(text)', 'EXECUTE') as ok",
                            [role]).fetchone()["ok"]


def expand(expr: str) -> set[tuple[int, int, str]]:
    """'35 7,16,17 * * 1-5' -> {(7, 35, '1-5'), (16, 35, '1-5'), (17, 35, '1-5')}"""
    minute, hour, dom, month, dow = expr.split()
    assert (dom, month) == ("*", "*")
    return {(int(h), int(m), dow) for h in hour.split(",") for m in minute.split(",")}


@pytest.mark.parametrize("workflow", ["intraday.yml", "daily.yml"])
def test_supabase_times_match_the_github_schedule(conn, workflow):
    text = (ROOT / ".github" / "workflows" / workflow).read_text()
    github = set().union(*(expand(e) for e in re.findall(r'cron:\s*"([^"]+)"', text)))
    supabase = set().union(*(expand(r["schedule"]) for r in conn.execute(
        "select schedule from cron.job where active and command = %s",
        [f"select private.start_github_job('{workflow}')"])))
    assert github and supabase == github
