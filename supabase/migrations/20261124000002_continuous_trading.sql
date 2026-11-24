-- =============================================================================================
-- Trading any time: every order fills at its market's NEXT official close (engine/execution.py).
-- Mirrors engine/orders.py; the Python<->SQL parity test keeps both identical.
--   * settings.trading_mode: WINDOWS (monthly windows, the finished demo) or CONTINUOUS
--   * settings.transaction_cost_cap_usd: the fee is value x bps, rounded up, never above the cap
--   * public.next_close(mic, at): when an order placed at `at` will fill
--   * buys may use pending sells that close before or at the same close as the buy
--   * blocked securities can still be SOLD (eligibility only stops buys)
-- =============================================================================================

-- ---- settings --------------------------------------------------------------------------------
-- Existing rows (the demo) keep WINDOWS and their fees; new competitions get the agreed rules.
alter table public.competition_settings
  add column trading_mode public.trading_mode not null default 'WINDOWS',
  add column transaction_cost_cap_usd numeric(12,2) check (transaction_cost_cap_usd >= 0);
alter table public.competition_settings
  alter column trading_mode set default 'CONTINUOUS',
  alter column fractional_shares set default true,
  alter column transaction_cost_bps set default 5,
  alter column transaction_cost_cap_usd set default 10;

-- The view was created with "select *": recreate it so it shows the new columns.
create or replace view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

-- ---- calendar: the next official close --------------------------------------------------------
-- Same rule as engine MarketData.next_close: the first weekday that is not a holiday whose close
-- (early close if any) is strictly after p_at.
create function private.next_close(p_mic text, p_at timestamptz) returns timestamptz
language plpgsql stable security definer set search_path = '' as $$
declare
  v_ex    public.exchanges;
  v_day   date;
  v_close timestamptz;
begin
  select * into v_ex from public.exchanges where mic = p_mic;
  if not found then return null; end if;
  v_day := (p_at at time zone v_ex.tz)::date;
  for i in 0..40 loop
    if extract(isodow from v_day) < 6
       and not exists (select 1 from public.exchange_holidays where mic = p_mic and date = v_day) then
      v_close := (v_day + coalesce((select close_time from public.exchange_early_closes
                                    where mic = p_mic and date = v_day), v_ex.close_time))
                 at time zone v_ex.tz;
      if v_close > p_at then return v_close; end if;
    end if;
    v_day := v_day + 1;
  end loop;
  return null;
end $$;

create function public.next_close(p_mic text, p_at timestamptz default now()) returns timestamptz
language sql stable security definer set search_path = '' as $$ select private.next_close(p_mic, p_at) $$;

-- Pending sells that close no later than p_until (continuous trading's funding rule)
create function private.sell_proceeds_until(p_participant uuid, p_until timestamptz, p_date date)
returns numeric
language sql stable security definer set search_path = '' as $$
  select coalesce(sum(
           (case when o.sell_all then private.holding(p_participant, o.security_id) else o.quantity end)
           * private.latest_close(o.security_id, p_date)
           * private.latest_fx(s.currency, p_date)), 0)
  from public.orders o join public.securities s on s.id = o.security_id
  where o.participant_id = p_participant and o.status = 'ACCEPTED' and o.kind = 'CONTINUOUS' and o.side = 'SELL'
    and private.next_close(s.mic, o.submitted_at) <= p_until
    and private.latest_close(o.security_id, p_date) is not null
    and private.latest_fx(s.currency, p_date) is not null
$$;

-- ---- order submission (core), now with CONTINUOUS orders ---------------------------------------
create or replace function private.submit_order_at(
  p_competition_id uuid, p_security_id text, p_side public.order_side,
  p_amount_usd numeric, p_quantity numeric, p_sell_all boolean, p_idempotency_key text,
  p_kind public.order_kind, p_now timestamptz)
returns public.orders
language plpgsql security definer set search_path = '' as $$
declare
  v_uid       uuid := auth.uid();
  v_part      public.participants;
  v_set       public.competition_settings;
  v_sec       public.securities;
  v_order     public.orders;
  v_errors    text[] := '{}';
  v_window    uuid;
  v_sell_all  boolean := coalesce(p_sell_all, false);
  v_cash      numeric;
  v_holding   numeric;
  v_pending   numeric;
  v_budget    numeric;
  v_already   numeric;
  v_projected int;
  v_today     date := (p_now at time zone 'UTC')::date;
begin
  if v_uid is null then
    raise exception 'NOT_AUTHENTICATED' using errcode = '28000';
  end if;
  -- Lock this participant: concurrent submissions are processed one at a time (no double spending).
  select * into v_part from public.participants
   where competition_id = p_competition_id and user_id = v_uid for update;
  if not found or v_part.status <> 'APPROVED' then
    raise exception 'NOT_A_PARTICIPANT: not an approved participant of this competition' using errcode = '42501';
  end if;
  if p_idempotency_key is not null then
    select * into v_order from public.orders
     where participant_id = v_part.id and idempotency_key = p_idempotency_key;
    if found then return v_order; end if;   -- duplicate submission: return the original
  end if;
  v_set := private.settings_for(p_competition_id);

  -- timing
  if p_kind = 'INITIAL' then
    if p_now >= v_set.initial_deadline then
      v_errors := v_errors || 'DEADLINE_PASSED: initial portfolio deadline has passed'::text;
    end if;
    if p_side <> 'BUY' then
      v_errors := v_errors || 'INVALID_SIDE: initial portfolio orders are buys'::text;
    end if;
  elsif p_kind = 'CONTINUOUS' then
    if v_set.trading_mode <> 'CONTINUOUS' then
      v_errors := v_errors || 'WINDOW_CLOSED: trading is only allowed during a trading window'::text;
    elsif p_now < v_set.initial_deadline then
      v_errors := v_errors || 'TRADING_NOT_STARTED: trading opens after the initial portfolio deadline'::text;
    end if;
  else
    select id into v_window from public.trading_windows
     where competition_id = p_competition_id and opens_at <= p_now and p_now < closes_at
     order by opens_at limit 1;
    if v_window is null or p_now < v_set.initial_deadline then
      v_window := null;
      v_errors := v_errors || 'WINDOW_CLOSED: trading is only allowed during a trading window'::text;
    end if;
  end if;
  if v_set.end_date is not null and v_today > v_set.end_date then
    v_errors := v_errors || 'COMPETITION_ENDED'::text;
  end if;

  -- security: blocked or no-longer-allowed securities can't be BOUGHT; holders can always sell
  select * into v_sec from public.securities where id = p_security_id;
  if not found then
    raise exception 'UNKNOWN_SECURITY: %', p_security_id using errcode = '22023';
  end if;
  if p_side = 'BUY' and (not v_sec.eligible or not (v_sec.kind = any (v_set.allowed_kinds))) then
    v_errors := v_errors || 'INELIGIBLE_SECURITY'::text;
  end if;

  -- current state (an initial portfolio starts from the full starting capital and no positions)
  if p_kind = 'INITIAL' then
    v_cash := v_set.starting_capital;
    v_holding := 0;
  else
    select coalesce(sum(cash_delta_usd), 0) into v_cash from public.ledger_entries where participant_id = v_part.id;
    v_holding := private.holding(v_part.id, p_security_id);
  end if;

  if p_side = 'BUY' then
    if p_quantity is not null or v_sell_all then
      v_errors := v_errors || 'INVALID_ORDER: buys are given as a USD amount'::text;
    end if;
    if p_amount_usd is null or p_amount_usd <= 0 then
      v_errors := v_errors || 'INVALID_AMOUNT: amount must be positive'::text;
    elsif p_amount_usd <> round(p_amount_usd, 2) then
      v_errors := v_errors || 'INVALID_AMOUNT: at most 2 decimals'::text;
    else
      select coalesce(sum(amount_usd), 0) into v_pending from public.orders
       where participant_id = v_part.id and status = 'ACCEPTED' and kind = p_kind and side = 'BUY';
      if p_kind = 'CONTINUOUS' then
        -- initial-portfolio buys still waiting for their price also reserve cash
        v_pending := v_pending + (select coalesce(sum(amount_usd), 0) from public.orders
          where participant_id = v_part.id and status = 'ACCEPTED' and kind = 'INITIAL' and side = 'BUY');
      end if;
      if p_kind = 'INITIAL' then
        v_budget := v_set.starting_capital;
        if v_set.max_position_weight is not null and
           (select coalesce(sum(amount_usd), 0) from public.orders
             where participant_id = v_part.id and status = 'ACCEPTED' and kind = p_kind
               and side = 'BUY' and security_id = p_security_id) + p_amount_usd
           > v_set.max_position_weight * v_set.starting_capital then
          v_errors := v_errors || 'POSITION_LIMIT: exceeds maximum position weight'::text;
        end if;
      elsif p_kind = 'CONTINUOUS' then
        -- pending sells count only if their market closes before or at this buy's close
        v_budget := v_cash + private.sell_proceeds_until(v_part.id, private.next_close(v_sec.mic, p_now), v_today);
      else
        v_budget := v_cash + private.estimated_sell_proceeds(v_part.id, p_kind, v_today);
      end if;
      if v_pending + p_amount_usd > v_budget then
        v_errors := v_errors || format('INSUFFICIENT_CASH: buys %s exceed available %s',
                                       v_pending + p_amount_usd, round(v_budget, 2));
      end if;
    end if;
  else
    if p_amount_usd is not null then
      v_errors := v_errors || 'INVALID_ORDER: sells are given as a quantity or ''sell all'''::text;
    end if;
    if v_sell_all = (p_quantity is not null) then
      v_errors := v_errors || 'INVALID_ORDER: give either a quantity or sell_all'::text;
    end if;
    if p_quantity is not null and p_quantity <= 0 then
      v_errors := v_errors || 'INVALID_QUANTITY: must be positive'::text;
    end if;
    if v_holding <= 0 then
      v_errors := v_errors || 'INSUFFICIENT_SHARES: you do not hold this security (short selling is not allowed)'::text;
    else
      if exists (select 1 from public.orders where participant_id = v_part.id and status = 'ACCEPTED'
                   and kind = p_kind and side = 'SELL' and security_id = p_security_id
                   and (sell_all or v_sell_all)) then
        v_errors := v_errors || 'DUPLICATE_SELL: a ''sell all'' order already covers this security'::text;
      end if;
      select coalesce(sum(quantity), 0) into v_already from public.orders
       where participant_id = v_part.id and status = 'ACCEPTED' and kind = p_kind
         and side = 'SELL' and security_id = p_security_id and quantity is not null;
      if p_quantity is not null and v_already + p_quantity > v_holding then
        v_errors := v_errors || format('INSUFFICIENT_SHARES: selling %s, holding %s', v_already + p_quantity, v_holding);
      end if;
    end if;
  end if;

  -- maximum number of holdings, projected after all pending orders and this one
  if p_side = 'BUY' then
    with rel as (
      select security_id, side, sell_all, quantity from public.orders
      where participant_id = v_part.id and status = 'ACCEPTED' and kind = p_kind
    ), held as (
      select security_id from public.ledger_entries
      where participant_id = v_part.id and security_id is not null and p_kind <> 'INITIAL'
      group by security_id having sum(share_delta) > 0
    ), added as (
      select security_id from held
      union select security_id from rel where side = 'BUY'
      union select p_security_id
    ), removed as (
      select security_id from rel
      where side = 'SELL' and (sell_all or quantity >=
            case when p_kind <> 'INITIAL' then private.holding(v_part.id, security_id) else 0 end)
    )
    select count(*) into v_projected from (select security_id from added except select security_id from removed) x;
    if v_projected > v_set.max_holdings then
      v_errors := v_errors || format('MAX_HOLDINGS: would hold %s securities (max %s)', v_projected, v_set.max_holdings);
    end if;
  end if;

  insert into public.orders (competition_id, participant_id, security_id, side, kind, window_id,
                             amount_usd, quantity, sell_all, idempotency_key, status, reason, submitted_at)
  values (p_competition_id, v_part.id, p_security_id, p_side, p_kind, v_window,
          p_amount_usd, p_quantity, v_sell_all, p_idempotency_key,
          case when cardinality(v_errors) = 0 then 'ACCEPTED'::public.order_status else 'REJECTED' end,
          nullif(array_to_string(v_errors, '; '), ''), p_now)
  returning * into v_order;
  perform private.audit(p_competition_id, 'SUBMIT_ORDER',
    jsonb_build_object('order_id', v_order.id, 'side', p_side, 'security_id', p_security_id,
                       'status', v_order.status, 'reason', v_order.reason));
  return v_order;
end $$;

-- ---- cancel: a continuous order can be cancelled until its market's close -----------------------
create or replace function private.cancel_order_at(p_order_id uuid, p_now timestamptz) returns public.orders
language plpgsql security definer set search_path = '' as $$
declare
  v_order public.orders;
  v_set   public.competition_settings;
  v_open  boolean;
begin
  select * into v_order from public.orders where id = p_order_id for update;
  if not found or not private.owns_participant(v_order.participant_id) then
    raise exception 'NOT_YOUR_ORDER' using errcode = '42501';
  end if;
  if v_order.status <> 'ACCEPTED' then
    raise exception 'CANNOT_CANCEL: order is %', v_order.status using errcode = '22023';
  end if;
  v_set := private.settings_for(v_order.competition_id);
  if v_order.kind = 'INITIAL' then
    v_open := p_now < v_set.initial_deadline;
  elsif v_order.kind = 'CONTINUOUS' then
    v_open := p_now < private.next_close((select mic from public.securities where id = v_order.security_id),
                                         v_order.submitted_at);
  else
    select opens_at <= p_now and p_now < closes_at into v_open
      from public.trading_windows where id = v_order.window_id;
  end if;
  if not coalesce(v_open, false) then
    raise exception 'SUBMISSION_CLOSED: the submission period for this order is over' using errcode = '22023';
  end if;
  update public.orders set status = 'CANCELLED', reason = 'cancelled by participant'
   where id = p_order_id returning * into v_order;
  perform private.audit(v_order.competition_id, 'CANCEL_ORDER', jsonb_build_object('order_id', p_order_id));
  return v_order;
end $$;

-- ---- the website's submit_order picks the kind from the clock and the trading mode -------------
create or replace function public.submit_order(
  p_competition_id uuid, p_security_id text, p_side public.order_side,
  p_amount_usd numeric default null, p_quantity numeric default null,
  p_sell_all boolean default false, p_idempotency_key text default null)
returns public.orders
language plpgsql security definer set search_path = '' as $$
declare v_set public.competition_settings := private.settings_for(p_competition_id);
begin
  if v_set is null then raise exception 'UNKNOWN_COMPETITION' using errcode = '22023'; end if;
  return private.submit_order_at(p_competition_id, p_security_id, p_side, p_amount_usd, p_quantity,
    p_sell_all, p_idempotency_key,
    case when now() < v_set.initial_deadline then 'INITIAL'::public.order_kind
         when v_set.trading_mode = 'CONTINUOUS' then 'CONTINUOUS'::public.order_kind
         else 'WINDOW'::public.order_kind end, now());
end $$;

-- ---- organizers can set the trading mode and the fee cap ----------------------------------------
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
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','leaderboard_public'];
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
    leaderboard_public, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.transaction_cost_cap_usd, v_new.trading_mode,
    v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.leaderboard_public, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;

-- ---- grants: website users may call exactly these ----------------------------------------------
revoke execute on function private.next_close(text, timestamptz), private.sell_proceeds_until(uuid, timestamptz, date)
  from public, anon, authenticated;
revoke execute on function public.next_close(text, timestamptz) from public;
grant execute on function public.next_close(text, timestamptz) to anon, authenticated;
