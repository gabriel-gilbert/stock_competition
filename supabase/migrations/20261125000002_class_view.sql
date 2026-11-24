-- =============================================================================================
-- Seeing classmates (2026-11-25): each classmate's holdings and executed trades become visible once
-- they are N days old (default 7), and a "class portfolio" = all students' portfolios added together.
-- Its RETURN is live; its HOLDINGS follow the same delay. Everything here is read-only and only for
-- logged-in members of the competition. Nothing that is stored changes.
-- =============================================================================================

-- ---- settings ----------------------------------------------------------------------------------
alter table public.competition_settings
  add column holdings_delay_days int not null default 7 check (holdings_delay_days >= 0);
-- New competitions: classmates' holdings and trades visible after 7 days (existing ones keep their setting)
alter table public.competition_settings alter column holdings_visibility set default 'DELAYED';

create or replace view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

-- ---- the last date classmates may see -----------------------------------------------------------
-- DELAYED: today (Beijing) minus the delay. PUBLIC: today. AFTER_WINDOW: the day the last window closed.
-- PRIVATE: nothing (null).
create function private.visible_through(p_competition uuid) returns date
language plpgsql stable security definer set search_path = '' as $$
declare
  v_set   public.competition_settings := private.settings_for(p_competition);
  v_today date := (now() at time zone 'Asia/Shanghai')::date;
begin
  if v_set is null then return null; end if;
  return case v_set.holdings_visibility
    when 'PUBLIC' then v_today
    when 'DELAYED' then v_today - v_set.holdings_delay_days
    when 'AFTER_WINDOW' then (select max((closes_at at time zone 'Asia/Shanghai')::date) from public.trading_windows
                              where competition_id = p_competition and closes_at <= now())
    else null end;
end $$;

create function private.require_member(p_competition uuid) returns void
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or not private.is_member(p_competition) then
    raise exception 'NOT_A_MEMBER: only members of this competition can see classmates' using errcode = '42501';
  end if;
end $$;

-- ---- each classmate's holdings, as of the latest valuation that is old enough --------------------
create function public.classmate_holdings(p_competition uuid, p_participant uuid default null)
returns table (participant_id uuid, display_name text, as_of date, nav numeric, cash numeric, holdings jsonb)
language plpgsql stable security definer set search_path = '' as $$
declare v_through date;
begin
  perform private.require_member(p_competition);
  v_through := private.visible_through(p_competition);
  if v_through is null then return; end if;
  return query
    select p.id, p.display_name, n.date, n.nav, n.cash, n.holdings
    from public.participants p
    join lateral (select s.date, s.nav, s.cash, s.holdings from public.nav_snapshots s
                  where s.participant_id = p.id and s.date <= v_through
                  order by s.date desc limit 1) n on true
    where p.competition_id = p_competition and p.status = 'APPROVED' and not p.is_benchmark
      and (p_participant is null or p.id = p_participant)
    order by p.display_name;
end $$;

-- ---- a classmate's executed trades that are old enough (never pending or rejected orders) ---------
create function public.classmate_trades(p_competition uuid, p_participant uuid)
returns table (security_id text, security_name text, side public.order_side, fill_date date, quantity numeric,
               price_local numeric, currency text, gross_usd numeric, fee_usd numeric)
language plpgsql stable security definer set search_path = '' as $$
declare v_through date;
begin
  perform private.require_member(p_competition);
  v_through := private.visible_through(p_competition);
  if v_through is null then return; end if;
  return query
    select e.security_id, s.name, e.side, e.fill_date, e.quantity, e.price_local, e.currency::text, e.gross_usd, e.fee_usd
    from public.executions e
    join public.participants p on p.id = e.participant_id
    join public.securities s on s.id = e.security_id
    where p.competition_id = p_competition and p.id = p_participant and p.status = 'APPROVED' and not p.is_benchmark
      and e.fill_date <= v_through
    order by e.fill_date desc, e.fill_at desc, e.order_id;
end $$;

-- ---- the class portfolio (all students added together), as of the latest old-enough valuation ----
create function public.class_holdings(p_competition uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_through date;
  v_day     date;
  v_out     jsonb;
begin
  perform private.require_member(p_competition);
  v_through := private.visible_through(p_competition);
  if v_through is null then return null; end if;
  select max(n.date) into v_day
    from public.nav_snapshots n join public.participants p on p.id = n.participant_id
   where p.competition_id = p_competition and p.status = 'APPROVED' and not p.is_benchmark and n.date <= v_through;
  if v_day is null then return null; end if;
  with snaps as (
    select n.* from public.nav_snapshots n join public.participants p on p.id = n.participant_id
    where p.competition_id = p_competition and p.status = 'APPROVED' and not p.is_benchmark and n.date = v_day
  ), lines as (
    select h->>'security_id' as security_id, (h->>'value_usd')::numeric as value_usd, s.participant_id
    from snaps s, jsonb_array_elements(s.holdings) h
  ), per_security as (
    select l.security_id, sec.name, sec.kind::text as kind, sum(l.value_usd) as value_usd,
           count(distinct l.participant_id) as holders
    from lines l left join public.securities sec on sec.id = l.security_id
    group by l.security_id, sec.name, sec.kind
  )
  select jsonb_build_object(
           'as_of', v_day,
           'students', (select count(*) from snaps),
           'total_nav', (select sum(nav) from snaps),
           'cash', (select sum(cash) from snaps),
           'holdings', coalesce((select jsonb_agg(jsonb_build_object('security_id', security_id, 'name', name,
                      'kind', kind, 'value_usd', value_usd, 'holders', holders) order by value_usd desc)
                      from per_security), '[]'::jsonb))
    into v_out;
  return v_out;
end $$;

-- ---- the class portfolio's return, LIVE: total value / (students x starting capital) - 1 ----------
create function public.class_performance(p_competition uuid)
returns table (date date, total_nav numeric, students int, cumulative_return numeric)
language plpgsql stable security definer set search_path = '' as $$
declare v_set public.competition_settings := private.settings_for(p_competition);
begin
  perform private.require_member(p_competition);
  return query
    select n.date, sum(n.nav), count(*)::int, sum(n.nav) / (count(*) * v_set.starting_capital) - 1
    from public.nav_snapshots n join public.participants p on p.id = n.participant_id
    where p.competition_id = p_competition and p.status = 'APPROVED' and not p.is_benchmark
    group by n.date order by n.date;
end $$;

-- ---- organizers can set the delay ------------------------------------------------------------
create or replace function public.admin_update_settings(p_competition_id uuid, p_changes jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_cur  public.competition_settings;
  v_new  public.competition_settings;
  v_key  text;
  v_allowed text[] := array['launch_date','initial_deadline','end_date','starting_capital','max_holdings',
    'max_position_weight','fractional_shares','transaction_cost_bps','transaction_cost_cap_usd','trading_mode',
    'initial_price_mode','window_price_mode',
    'allow_historical_prices','max_stale_days','max_fill_delay_days','risk_penalty_lambda',
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','holdings_delay_days','leaderboard_public'];
  v_locked text[] := array['launch_date','initial_deadline','starting_capital','initial_price_mode','trading_mode'];
begin
  perform private.require_admin(p_competition_id);
  v_cur := private.settings_for(p_competition_id);
  for v_key in select jsonb_object_keys(p_changes) loop
    if not v_key = any (v_allowed) then
      raise exception 'UNKNOWN_SETTING: %', v_key using errcode = '22023';
    end if;
    if v_key = any (v_locked) and now() >= v_cur.initial_deadline then
      raise exception 'LOCKED_AFTER_LAUNCH: % cannot change once the competition has started', v_key
        using errcode = '22023';
    end if;
  end loop;
  v_new := jsonb_populate_record(v_cur, p_changes);
  insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, end_date,
    starting_capital, max_holdings, max_position_weight, fractional_shares, transaction_cost_bps,
    transaction_cost_cap_usd, trading_mode,
    initial_price_mode, window_price_mode, allow_historical_prices, max_stale_days, max_fill_delay_days,
    risk_penalty_lambda, min_risk_observations, annualization_days, allowed_kinds, holdings_visibility,
    holdings_delay_days, leaderboard_public, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.transaction_cost_cap_usd, v_new.trading_mode,
    v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.holdings_delay_days, v_new.leaderboard_public, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;


revoke execute on function private.visible_through(uuid), private.require_member(uuid) from public, anon, authenticated;
revoke execute on function public.classmate_holdings(uuid, uuid), public.classmate_trades(uuid, uuid),
  public.class_holdings(uuid), public.class_performance(uuid) from public, anon;
grant execute on function public.classmate_holdings(uuid, uuid), public.classmate_trades(uuid, uuid),
  public.class_holdings(uuid), public.class_performance(uuid) to authenticated;
