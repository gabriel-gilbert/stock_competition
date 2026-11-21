-- =============================================================================================
-- Security: row-level security on every table, no direct writes for website users.
--   anon          = not logged in
--   authenticated = logged-in student or admin
--   service_role  = the daily job (bypasses RLS, but NOT the integrity triggers)
-- Students and admins change data ONLY through the functions in the next migration.
-- =============================================================================================

-- ---- 1. No direct writes for website users, on any table, now or in the future ----------------
revoke insert, update, delete, truncate, references, trigger on all tables in schema public from anon, authenticated;
alter default privileges for role postgres in schema public
  revoke insert, update, delete, truncate, references, trigger on tables from anon, authenticated;

-- Functions: nothing is callable unless explicitly granted.
revoke execute on all functions in schema public from public, anon, authenticated;
alter default privileges for role postgres in schema public revoke execute on functions from public, anon, authenticated;
revoke all on schema private from public, anon, authenticated;
grant usage on schema private to anon, authenticated;   -- needed so RLS policies can call helpers
revoke execute on all functions in schema private from public, anon, authenticated;
alter default privileges for role postgres in schema private revoke execute on functions from public, anon, authenticated;

-- ---- 2. Helper functions used by policies (SECURITY DEFINER, fixed search_path) ---------------
create function private.is_admin(p_competition uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.competition_admins
                 where competition_id = p_competition and user_id = auth.uid())
$$;

create function private.is_member(p_competition uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.participants
                 where competition_id = p_competition and user_id = auth.uid() and status = 'APPROVED')
         or private.is_admin(p_competition)
$$;

create function private.owns_participant(p_participant uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.participants where id = p_participant and user_id = auth.uid())
$$;

create function private.admin_of_participant(p_participant uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.participants p
                 join public.competition_admins a on a.competition_id = p.competition_id
                 where p.id = p_participant and a.user_id = auth.uid())
$$;

create function private.is_any_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.competition_admins where user_id = auth.uid())
$$;

grant execute on function private.is_admin(uuid), private.is_member(uuid), private.owns_participant(uuid),
  private.admin_of_participant(uuid), private.is_any_admin() to anon, authenticated;

-- ---- 3. Turn on RLS everywhere (the table owner, used by the job and the functions, is exempt) --
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end $$;

-- ---- 4. Read policies ---------------------------------------------------------------------
-- Public information (rules, schedule, which securities are allowed)
create policy read_all on public.competitions          for select to anon, authenticated using (true);
create policy read_all on public.competition_settings  for select to anon, authenticated using (true);
create policy read_all on public.trading_windows       for select to anon, authenticated using (true);
create policy read_all on public.exchanges             for select to anon, authenticated using (true);
create policy read_all on public.exchange_holidays     for select to anon, authenticated using (true);
create policy read_all on public.exchange_early_closes for select to anon, authenticated using (true);
create policy read_all on public.securities            for select to anon, authenticated using (true);

-- Market data: logged-in users only (data licensing: never publish raw prices openly)
create policy read_logged_in on public.prices             for select to authenticated using (true);
create policy read_logged_in on public.fx_rates           for select to authenticated using (true);
create policy read_logged_in on public.risk_free_rates    for select to authenticated using (true);
create policy read_logged_in on public.corporate_actions  for select to authenticated using (true);
create policy read_logged_in on public.price_fetch_status for select to authenticated using (true);

-- Own records, or admin of the competition
create policy own_or_admin on public.participants for select to authenticated
  using (user_id = auth.uid() or private.is_admin(competition_id));
create policy own on public.competition_admins for select to authenticated
  using (user_id = auth.uid() or private.is_admin(competition_id));
create policy own_or_admin on public.orders for select to authenticated
  using (private.owns_participant(participant_id) or private.is_admin(competition_id));
create policy own_or_admin on public.executions for select to authenticated
  using (private.owns_participant(participant_id) or private.admin_of_participant(participant_id));
create policy own_or_admin on public.ledger_entries for select to authenticated
  using (private.owns_participant(participant_id) or private.admin_of_participant(participant_id));
create policy own_or_admin on public.nav_snapshots for select to authenticated
  using (private.owns_participant(participant_id) or private.admin_of_participant(participant_id));
create policy own_or_admin on public.stats_snapshots for select to authenticated
  using (private.owns_participant(participant_id) or private.admin_of_participant(participant_id));

-- Leaderboard: members of the competition (or everyone if the admins made it public)
create policy members on public.leaderboard_snapshots for select to anon, authenticated
  using (private.is_member(competition_id) or exists (
    select 1 from public.current_settings s
    where s.competition_id = leaderboard_snapshots.competition_id and s.leaderboard_public));

-- Admin only
create policy admin_only on public.invite_codes         for select to authenticated using (private.is_admin(competition_id));
create policy admin_only on public.audit_log            for select to authenticated using (private.is_admin(competition_id));
create policy admin_only on public.data_exceptions      for select to authenticated using (private.is_admin(competition_id));
create policy admin_only on public.recompute_requests   for select to authenticated using (private.is_admin(competition_id));
create policy admin_only on public.job_runs             for select to authenticated using (private.is_admin(competition_id));
create policy admin_only on public.price_revisions      for select to authenticated using (private.is_any_admin());
create policy admin_only on public.nav_snapshot_history for select to authenticated using (private.admin_of_participant(participant_id));

-- ---- 5. Public performance: what classmates may see about each other --------------------------
-- These views run with the owner's rights on purpose, and expose ONLY safe columns, filtered to
-- competitions the reader belongs to. Holdings are NOT included (private by default).
create view public.public_performance as
  select p.competition_id, p.id as participant_id, p.display_name, p.is_benchmark,
         s.as_of, s.nav, s.cumulative_return, s.n_observations, s.annual_volatility, s.sharpe,
         s.risk_adjusted_score, s.max_drawdown, s.holdings_count, s.risk_ranking_eligible
  from public.participants p
  join public.stats_snapshots s on s.participant_id = p.id
  where (p.status = 'APPROVED' or p.is_benchmark)
    and private.is_member(p.competition_id);

create view public.public_nav_series as
  select p.competition_id, p.id as participant_id, p.display_name, p.is_benchmark,
         n.date, n.nav, n.cumulative_return, n.status
  from public.participants p
  join public.nav_snapshots n on n.participant_id = p.id
  where (p.status = 'APPROVED' or p.is_benchmark)
    and private.is_member(p.competition_id);

revoke all on public.public_performance, public.public_nav_series from anon;
grant select on public.public_performance, public.public_nav_series to authenticated;
