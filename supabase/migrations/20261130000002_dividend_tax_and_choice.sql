-- =============================================================================================
-- Dividend tax and per-stock dividend choice (2026-11-30, user's decision).
--
-- 1. `dividend_tax_rate` (default 15%, the usual tax-treaty rate on dividends): everyone, benchmarks
--    included, receives 85% of each dividend. Locked once the competition has started: a dividend is
--    recorded once and never recalculated, so the rate must not change mid-competition.
-- 2. Each student chooses per security: dividends REINVESTed (default) or paid as CASH. The choices are a
--    history (append-only); a dividend uses the last choice made BEFORE its ex-date close, so the result is
--    the same whenever the job runs and nobody can switch after seeing later prices. Private: only the
--    student (and organizers) can read them. Benchmarks always reinvest.
-- The dividend calculation itself is in the Python engine (engine/corporate_actions.py).
-- =============================================================================================

alter table public.competition_settings
  add column dividend_tax_rate numeric not null default 0.15
    check (dividend_tax_rate >= 0 and dividend_tax_rate < 1);

create or replace view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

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
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','holdings_delay_days','class_delay_days','leaderboard_public','min_daily_value_usd','dividend_tax_rate'];
  v_locked text[] := array['launch_date','initial_deadline','starting_capital','initial_price_mode','trading_mode',
    'dividend_tax_rate'];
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
    holdings_delay_days, class_delay_days, leaderboard_public, min_daily_value_usd, dividend_tax_rate, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.transaction_cost_cap_usd, v_new.trading_mode,
    v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.holdings_delay_days, v_new.class_delay_days, v_new.leaderboard_public, v_new.min_daily_value_usd, v_new.dividend_tax_rate, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;

-- ---- per-stock choice ------------------------------------------------------------------------------
create type public.dividend_mode as enum ('REINVEST', 'CASH');

create table public.dividend_choices (
  id             bigint generated always as identity primary key,
  participant_id uuid not null references public.participants(id),
  security_id    text not null references public.securities(id),
  mode           public.dividend_mode not null,
  chosen_at      timestamptz not null default now()   -- server clock only
);
create index dividend_choices_idx on public.dividend_choices (participant_id, security_id, chosen_at desc);

alter table public.dividend_choices enable row level security;
revoke insert, update, delete, truncate, references, trigger on public.dividend_choices from anon, authenticated;
create policy own_or_admin on public.dividend_choices for select to authenticated
  using (private.owns_participant(participant_id) or private.admin_of_participant(participant_id));
create trigger dividend_choices_no_update_delete before update or delete on public.dividend_choices
  for each row execute function private.forbid_change();
create trigger dividend_choices_no_truncate before truncate on public.dividend_choices
  for each statement execute function private.forbid_change();

create function private.set_dividend_choice_at(
  p_competition_id uuid, p_security_id text, p_mode public.dividend_mode, p_now timestamptz)
returns public.dividend_choices
language plpgsql security definer set search_path = '' as $$
declare
  v_uid  uuid := auth.uid();
  v_part public.participants;
  v_last public.dividend_choices;
  v_new  public.dividend_choices;
begin
  if v_uid is null then
    raise exception 'NOT_AUTHENTICATED' using errcode = '28000';
  end if;
  select * into v_part from public.participants
   where competition_id = p_competition_id and user_id = v_uid for update;   -- one change at a time
  if not found or v_part.status <> 'APPROVED' then
    raise exception 'NOT_A_PARTICIPANT: not an approved participant of this competition' using errcode = '42501';
  end if;
  if p_mode is null then
    raise exception 'INVALID_MODE: choose REINVEST or CASH' using errcode = '22023';
  end if;
  if not exists (select 1 from public.securities where id = p_security_id) then
    raise exception 'UNKNOWN_SECURITY: %', p_security_id using errcode = '22023';
  end if;
  select * into v_last from public.dividend_choices
   where participant_id = v_part.id and security_id = p_security_id
   order by chosen_at desc, id desc limit 1;
  if found and v_last.mode = p_mode then
    return v_last;                                       -- no change: nothing to record
  end if;
  if not found and p_mode = 'REINVEST' then
    return null;                                         -- already the default
  end if;
  insert into public.dividend_choices (participant_id, security_id, mode, chosen_at)
  values (v_part.id, p_security_id, p_mode, p_now) returning * into v_new;
  perform private.audit(p_competition_id, 'SET_DIVIDEND_CHOICE',
    jsonb_build_object('participant_id', v_part.id, 'security_id', p_security_id, 'mode', p_mode));
  return v_new;
end $$;

create function public.set_dividend_choice(p_competition_id uuid, p_security_id text, p_mode public.dividend_mode)
returns public.dividend_choices
language sql security definer set search_path = '' as $$
  select * from private.set_dividend_choice_at(p_competition_id, p_security_id, p_mode, now())
$$;

revoke execute on function private.set_dividend_choice_at(uuid, text, public.dividend_mode, timestamptz)
  from public, anon, authenticated;
revoke execute on function public.set_dividend_choice(uuid, text, public.dividend_mode) from public, anon;
grant execute on function public.set_dividend_choice(uuid, text, public.dividend_mode) to authenticated;
