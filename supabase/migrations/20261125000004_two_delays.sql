-- =============================================================================================
-- Two delays (2026-11-25): each classmate's holdings and trades after 14 days (holdings_delay_days),
-- the class portfolio's composition after 7 days (class_delay_days). The class return stays live.
-- =============================================================================================

alter table public.competition_settings
  add column class_delay_days int not null default 7 check (class_delay_days >= 0);
alter table public.competition_settings alter column holdings_delay_days set default 14;

create or replace view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

-- ---- the class portfolio's composition uses its own delay ------------------------------------
create or replace function public.class_holdings(p_competition uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_set     public.competition_settings := private.settings_for(p_competition);
  v_through date;
  v_day     date;
  v_out     jsonb;
begin
  perform private.require_member(p_competition);
  if v_set is null then return null; end if;
  v_through := (now() at time zone 'Asia/Shanghai')::date
               - case when v_set.holdings_visibility = 'PUBLIC' then 0 else v_set.class_delay_days end;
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

-- ---- organizers can set both delays ---------------------------------------------------------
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
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','holdings_delay_days','class_delay_days','leaderboard_public'];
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
    holdings_delay_days, class_delay_days, leaderboard_public, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.transaction_cost_cap_usd, v_new.trading_mode,
    v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.holdings_delay_days, v_new.class_delay_days, v_new.leaderboard_public, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;
