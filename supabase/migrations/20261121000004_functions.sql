-- =============================================================================================
-- The ONLY ways students and admins can change data.
-- * Every function is SECURITY DEFINER with an empty search_path (no hijacking via search_path).
-- * The caller is identified by auth.uid() from their login token, never by a parameter.
-- * There is no price parameter and no time parameter: the server clock decides.
-- * Order validation mirrors engine/orders.py validate_order (a parity test keeps them equal).
-- * The private.*_at variants take an explicit time ONLY for tests and the demo seed; they are
--   not callable by website users.
-- =============================================================================================

-- ---- helpers --------------------------------------------------------------------------------
create function private.settings_for(p_competition uuid) returns public.competition_settings
language sql stable security definer set search_path = '' as $$
  select * from public.competition_settings where competition_id = p_competition
  order by version desc limit 1
$$;

create function private.inception_date(s public.competition_settings) returns date
language sql immutable as $$
  select case when s.initial_price_mode = 'PREVIOUS_FRIDAY_CLOSE' then s.launch_date - 3 else s.launch_date end
$$;

-- Noon UTC the day before: earlier than any exchange close on that date (engine.execution.capital_timestamp)
create function private.capital_timestamp(d date) returns timestamptz
language sql immutable as $$ select ((d - 1) + time '12:00') at time zone 'UTC' $$;

create function private.audit(p_competition uuid, p_action text, p_detail jsonb) returns void
language sql security definer set search_path = '' as $$
  insert into public.audit_log (competition_id, actor_user_id, actor, action, detail)
  values (p_competition, auth.uid(), coalesce(auth.uid()::text, 'system'), p_action, p_detail)
$$;

create function private.require_admin(p_competition uuid) returns void
language plpgsql stable security definer set search_path = '' as $$
begin
  if auth.uid() is null or not private.is_admin(p_competition) then
    raise exception 'NOT_ADMIN: admin rights required' using errcode = '42501';
  end if;
end $$;

create function private.holding(p_participant uuid, p_security text) returns numeric
language sql stable security definer set search_path = '' as $$
  select coalesce(sum(share_delta), 0) from public.ledger_entries
  where participant_id = p_participant and security_id = p_security
$$;

create function private.latest_close(p_security text, p_date date) returns numeric
language sql stable security definer set search_path = '' as $$
  select close from public.prices where security_id = p_security and date <= p_date
  order by date desc limit 1
$$;

create function private.latest_fx(p_currency text, p_date date) returns numeric
language sql stable security definer set search_path = '' as $$
  select case when p_currency = 'USD' then 1::numeric else
    (select usd_per_unit from public.fx_rates where currency = p_currency and date <= p_date
     order by date desc limit 1) end
$$;

-- Rough estimate of pending sale proceeds at the latest known close (buys are capped at execution anyway)
create function private.estimated_sell_proceeds(p_participant uuid, p_kind public.order_kind, p_date date)
returns numeric
language sql stable security definer set search_path = '' as $$
  select coalesce(sum(
           (case when o.sell_all then private.holding(p_participant, o.security_id) else o.quantity end)
           * private.latest_close(o.security_id, p_date)
           * private.latest_fx(s.currency, p_date)), 0)
  from public.orders o join public.securities s on s.id = o.security_id
  where o.participant_id = p_participant and o.status = 'ACCEPTED' and o.kind = p_kind and o.side = 'SELL'
    and private.latest_close(o.security_id, p_date) is not null
    and private.latest_fx(s.currency, p_date) is not null
$$;

-- ---- order submission (core) ----------------------------------------------------------------
create function private.submit_order_at(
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

  -- security
  select * into v_sec from public.securities where id = p_security_id;
  if not found then
    raise exception 'UNKNOWN_SECURITY: %', p_security_id using errcode = '22023';
  end if;
  if not v_sec.eligible or not (v_sec.kind = any (v_set.allowed_kinds)) then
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
      if p_kind = 'INITIAL' then
        v_budget := v_set.starting_capital;
        if v_set.max_position_weight is not null and
           (select coalesce(sum(amount_usd), 0) from public.orders
             where participant_id = v_part.id and status = 'ACCEPTED' and kind = p_kind
               and side = 'BUY' and security_id = p_security_id) + p_amount_usd
           > v_set.max_position_weight * v_set.starting_capital then
          v_errors := v_errors || 'POSITION_LIMIT: exceeds maximum position weight'::text;
        end if;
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
      where participant_id = v_part.id and security_id is not null and p_kind = 'WINDOW'
      group by security_id having sum(share_delta) > 0
    ), added as (
      select security_id from held
      union select security_id from rel where side = 'BUY'
      union select p_security_id
    ), removed as (
      select security_id from rel
      where side = 'SELL' and (sell_all or quantity >=
            case when p_kind = 'WINDOW' then private.holding(v_part.id, security_id) else 0 end)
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

create function private.submit_initial_portfolio_at(p_competition_id uuid, p_allocations jsonb, p_now timestamptz)
returns setof public.orders
language plpgsql security definer set search_path = '' as $$
declare
  v_set   public.competition_settings := private.settings_for(p_competition_id);
  v_item  jsonb;
  v_total numeric := 0;
  v_w     numeric;
begin
  if jsonb_typeof(p_allocations) <> 'array' or jsonb_array_length(p_allocations) = 0 then
    raise exception 'INVALID_ALLOCATION: give a list of {security_id, weight}' using errcode = '22023';
  end if;
  if (select count(distinct x->>'security_id') from jsonb_array_elements(p_allocations) x)
     <> jsonb_array_length(p_allocations) then
    raise exception 'INVALID_ALLOCATION: each security only once' using errcode = '22023';
  end if;
  for v_item in select * from jsonb_array_elements(p_allocations) loop
    v_w := (v_item->>'weight')::numeric;
    if v_w is null or v_w <= 0 then
      raise exception 'INVALID_ALLOCATION: weights must be positive' using errcode = '22023';
    end if;
    v_total := v_total + v_w;
  end loop;
  if v_total > 1 then
    raise exception 'INVALID_ALLOCATION: weights sum to more than 100%%' using errcode = '22023';
  end if;
  for v_item in select * from jsonb_array_elements(p_allocations) loop
    return next private.submit_order_at(p_competition_id, v_item->>'security_id', 'BUY',
      trunc((v_item->>'weight')::numeric * v_set.starting_capital, 2), null, false, null, 'INITIAL', p_now);
  end loop;
end $$;

create function private.cancel_order_at(p_order_id uuid, p_now timestamptz) returns public.orders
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

-- ---- public wrappers (what the website calls) -------------------------------------------------
create function public.submit_order(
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
    case when now() < v_set.initial_deadline then 'INITIAL'::public.order_kind else 'WINDOW' end, now());
end $$;

create function public.submit_initial_portfolio(p_competition_id uuid, p_allocations jsonb)
returns setof public.orders
language sql security definer set search_path = '' as $$
  select * from private.submit_initial_portfolio_at(p_competition_id, p_allocations, now())
$$;

create function public.cancel_order(p_order_id uuid) returns public.orders
language sql security definer set search_path = '' as $$
  select * from private.cancel_order_at(p_order_id, now())
$$;

create function public.join_competition(p_invite_code text, p_display_name text)
returns public.participants
language plpgsql security definer set search_path = '' as $$
declare
  v_inv  public.invite_codes;
  v_part public.participants;
  v_name text := btrim(p_display_name);
begin
  if auth.uid() is null then raise exception 'NOT_AUTHENTICATED' using errcode = '28000'; end if;
  select * into v_inv from public.invite_codes where code = p_invite_code for update;
  if not found then raise exception 'INVALID_INVITE' using errcode = '22023'; end if;
  if v_inv.expires_at is not null and now() >= v_inv.expires_at then
    raise exception 'INVITE_EXPIRED' using errcode = '22023';
  end if;
  if v_inv.uses >= v_inv.max_uses then raise exception 'INVITE_USED_UP' using errcode = '22023'; end if;
  if v_name is null or length(v_name) not between 1 and 40 then
    raise exception 'INVALID_NAME: 1 to 40 characters' using errcode = '22023';
  end if;
  if exists (select 1 from public.participants where competition_id = v_inv.competition_id and user_id = auth.uid()) then
    raise exception 'ALREADY_JOINED' using errcode = '22023';
  end if;
  insert into public.participants (competition_id, user_id, display_name)
  values (v_inv.competition_id, auth.uid(), v_name) returning * into v_part;
  update public.invite_codes set uses = uses + 1 where code = p_invite_code;
  perform private.audit(v_inv.competition_id, 'JOIN', jsonb_build_object('participant_id', v_part.id, 'name', v_name));
  return v_part;
end $$;

-- ---- admin functions ------------------------------------------------------------------------
create function public.admin_approve_participant(p_participant_id uuid) returns public.participants
language plpgsql security definer set search_path = '' as $$
declare
  v_part public.participants;
  v_set  public.competition_settings;
  v_inc  date;
begin
  select * into v_part from public.participants where id = p_participant_id for update;
  if not found then raise exception 'UNKNOWN_PARTICIPANT' using errcode = '22023'; end if;
  perform private.require_admin(v_part.competition_id);
  if v_part.status <> 'PENDING' then raise exception 'NOT_PENDING: %', v_part.status using errcode = '22023'; end if;
  v_set := private.settings_for(v_part.competition_id);
  v_inc := private.inception_date(v_set);
  update public.participants set status = 'APPROVED', approved_at = now()
   where id = p_participant_id returning * into v_part;
  insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, cash_delta_usd, note)
  values (v_part.id, 'INITIAL_CAPITAL', 'capital', v_inc, private.capital_timestamp(v_inc),
          v_set.starting_capital, 'starting capital');
  perform private.audit(v_part.competition_id, 'APPROVE_PARTICIPANT',
                        jsonb_build_object('participant_id', v_part.id, 'name', v_part.display_name));
  return v_part;
end $$;

create function public.admin_create_invite(p_competition_id uuid, p_code text, p_max_uses int,
                                           p_expires_at timestamptz default null)
returns public.invite_codes
language plpgsql security definer set search_path = '' as $$
declare v_inv public.invite_codes;
begin
  perform private.require_admin(p_competition_id);
  insert into public.invite_codes (code, competition_id, max_uses, expires_at, created_by)
  values (p_code, p_competition_id, p_max_uses, p_expires_at, auth.uid()) returning * into v_inv;
  perform private.audit(p_competition_id, 'CREATE_INVITE', jsonb_build_object('max_uses', p_max_uses));
  return v_inv;
end $$;

create function private.settings_warnings(s public.competition_settings) returns text[]
language sql immutable as $$
  select array_remove(array[
    case when s.initial_price_mode = 'PREVIOUS_FRIDAY_CLOSE' then
      'Initial portfolios fill at the previous Friday close, which is already known when students submit. '
      || 'Anyone can react to news released after Friday''s close (look-ahead). Safer alternative: NEXT_CLOSE.' end,
    case when s.allow_historical_prices then
      'Historical-price mode is ON: orders may fill at closes that were already known at submission.' end
  ], null)
$$;

create function public.admin_update_settings(p_competition_id uuid, p_changes jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_cur  public.competition_settings;
  v_new  public.competition_settings;
  v_key  text;
  v_allowed text[] := array['launch_date','initial_deadline','end_date','starting_capital','max_holdings',
    'max_position_weight','fractional_shares','transaction_cost_bps','initial_price_mode','window_price_mode',
    'allow_historical_prices','max_stale_days','max_fill_delay_days','risk_penalty_lambda',
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','leaderboard_public'];
  v_locked text[] := array['launch_date','initial_deadline','starting_capital','initial_price_mode'];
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
    initial_price_mode, window_price_mode, allow_historical_prices, max_stale_days, max_fill_delay_days,
    risk_penalty_lambda, min_risk_observations, annualization_days, allowed_kinds, holdings_visibility,
    leaderboard_public, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.leaderboard_public, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;

create function public.admin_upsert_window(p_competition_id uuid, p_window_id uuid, p_label text,
                                           p_opens_at timestamptz, p_closes_at timestamptz,
                                           p_designated_date date default null)
returns public.trading_windows
language plpgsql security definer set search_path = '' as $$
declare v_w public.trading_windows;
begin
  perform private.require_admin(p_competition_id);
  if p_opens_at <= now() then
    raise exception 'WINDOW_IN_PAST: a window must open in the future' using errcode = '22023';
  end if;
  if p_window_id is null then
    insert into public.trading_windows (competition_id, label, opens_at, closes_at, designated_date)
    values (p_competition_id, p_label, p_opens_at, p_closes_at, p_designated_date) returning * into v_w;
  else
    select * into v_w from public.trading_windows
     where id = p_window_id and competition_id = p_competition_id for update;
    if not found then raise exception 'UNKNOWN_WINDOW' using errcode = '22023'; end if;
    if v_w.opens_at <= now() then
      raise exception 'WINDOW_STARTED: a window that has opened cannot be changed' using errcode = '22023';
    end if;
    update public.trading_windows set label = p_label, opens_at = p_opens_at, closes_at = p_closes_at,
           designated_date = p_designated_date where id = p_window_id returning * into v_w;
  end if;
  perform private.audit(p_competition_id, 'UPSERT_WINDOW', to_jsonb(v_w));
  return v_w;
end $$;

create function public.admin_set_security_eligibility(p_security_id text, p_eligible boolean)
returns public.securities
language plpgsql security definer set search_path = '' as $$
declare v_s public.securities;
begin
  if auth.uid() is null or not private.is_any_admin() then
    raise exception 'NOT_ADMIN: admin rights required' using errcode = '42501';
  end if;
  update public.securities set eligible = p_eligible where id = p_security_id returning * into v_s;
  if not found then raise exception 'UNKNOWN_SECURITY' using errcode = '22023'; end if;
  perform private.audit(null, 'SET_ELIGIBILITY', jsonb_build_object('security_id', p_security_id, 'eligible', p_eligible));
  return v_s;
end $$;

create function public.admin_resolve_exception(p_exception_id bigint, p_note text)
returns public.data_exceptions
language plpgsql security definer set search_path = '' as $$
declare v_e public.data_exceptions;
begin
  select * into v_e from public.data_exceptions where id = p_exception_id for update;
  if not found then raise exception 'UNKNOWN_EXCEPTION' using errcode = '22023'; end if;
  perform private.require_admin(v_e.competition_id);
  update public.data_exceptions set status = 'RESOLVED', resolved_by = auth.uid(), resolved_at = now(),
         resolution_note = p_note where id = p_exception_id returning * into v_e;
  perform private.audit(v_e.competition_id, 'RESOLVE_EXCEPTION', jsonb_build_object('id', p_exception_id, 'note', p_note));
  return v_e;
end $$;

create function public.admin_request_recompute(p_competition_id uuid, p_from date, p_reason text)
returns public.recompute_requests
language plpgsql security definer set search_path = '' as $$
declare v_r public.recompute_requests;
begin
  perform private.require_admin(p_competition_id);
  insert into public.recompute_requests (competition_id, from_date, reason, requested_by)
  values (p_competition_id, p_from, p_reason, auth.uid()) returning * into v_r;
  perform private.audit(p_competition_id, 'REQUEST_RECOMPUTE', jsonb_build_object('from', p_from, 'reason', p_reason));
  return v_r;
end $$;

-- ---- grants: website users may call exactly these functions -----------------------------------
revoke execute on all functions in schema public from public, anon, authenticated;
revoke execute on all functions in schema private from public, anon, authenticated;
grant execute on function private.is_admin(uuid), private.is_member(uuid), private.owns_participant(uuid),
  private.admin_of_participant(uuid), private.is_any_admin() to anon, authenticated;
grant execute on function
  public.submit_order(uuid, text, public.order_side, numeric, numeric, boolean, text),
  public.submit_initial_portfolio(uuid, jsonb),
  public.cancel_order(uuid),
  public.join_competition(text, text),
  public.admin_approve_participant(uuid),
  public.admin_create_invite(uuid, text, int, timestamptz),
  public.admin_update_settings(uuid, jsonb),
  public.admin_upsert_window(uuid, uuid, text, timestamptz, timestamptz, date),
  public.admin_set_security_eligibility(text, boolean),
  public.admin_resolve_exception(bigint, text),
  public.admin_request_recompute(uuid, date, text)
to authenticated;
