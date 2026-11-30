-- =============================================================================================
-- Minimum trading volume and no London copies (2026-11-30, user's decision).
--
-- 1. A security that trades less than `min_daily_value_usd` a day (average over 3 months, in USD:
--    shares x price x exchange rate, from the morning catalog download) can't be BOUGHT.
--    Default USD 1,000,000; 0 switches the rule off. No figure from Yahoo = allowed (Yahoo has none for
--    some of the largest companies, e.g. Kweichow Moutai). Selling is never checked: nobody is ever stuck.
-- 2. The London "0xxx.L" lines (foreign stocks and ETFs on the LSE international order book, e.g. 0QZI.L =
--    Meta in USD) are removed: Yahoo has no real London close for them (the day's value keeps moving for
--    hours and follows New York), and 369 of the 457 are listed on their home market too. The catalog no
--    longer adds them (engine/reference.py is_london_copy). The ones someone already traded stay in the
--    database for the history, blocked for buys and hidden from search; holders can still sell.
-- =============================================================================================

alter table public.security_quotes
  add column avg_daily_value_usd numeric check (avg_daily_value_usd >= 0);

alter table public.competition_settings
  add column min_daily_value_usd numeric not null default 1000000 check (min_daily_value_usd >= 0);

create or replace view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

-- ---- organizers can change the minimum -----------------------------------------------------------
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
    'min_risk_observations','annualization_days','allowed_kinds','holdings_visibility','holdings_delay_days','class_delay_days','leaderboard_public','min_daily_value_usd'];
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
    holdings_delay_days, class_delay_days, leaderboard_public, min_daily_value_usd, created_by)
  values (p_competition_id, v_cur.version + 1, v_new.launch_date, v_new.initial_deadline, v_new.end_date,
    v_new.starting_capital, v_new.max_holdings, v_new.max_position_weight, v_new.fractional_shares,
    v_new.transaction_cost_bps, v_new.transaction_cost_cap_usd, v_new.trading_mode,
    v_new.initial_price_mode, v_new.window_price_mode,
    v_new.allow_historical_prices, v_new.max_stale_days, v_new.max_fill_delay_days,
    v_new.risk_penalty_lambda, v_new.min_risk_observations, v_new.annualization_days, v_new.allowed_kinds,
    v_new.holdings_visibility, v_new.holdings_delay_days, v_new.class_delay_days, v_new.leaderboard_public, v_new.min_daily_value_usd, auth.uid());
  perform private.audit(p_competition_id, 'UPDATE_SETTINGS',
                        jsonb_build_object('version', v_cur.version + 1, 'changes', p_changes));
  return jsonb_build_object('version', v_cur.version + 1, 'warnings', to_jsonb(private.settings_warnings(v_new)));
end $$;

-- ---- the buy check (same as before, plus LOW_VOLUME) ---------------------------------------------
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
  v_value     numeric;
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
  -- low volume: too little traded each day can't be BOUGHT (no figure = allowed; selling is never checked)
  if p_side = 'BUY' and v_set.min_daily_value_usd > 0 then
    select q.avg_daily_value_usd into v_value from public.security_quotes q where q.security_id = p_security_id;
    if v_value is not null and v_value < v_set.min_daily_value_usd then
      v_errors := v_errors || format('LOW_VOLUME: trades about USD %s a day, the minimum is USD %s',
                                     to_char(round(v_value), 'FM999,999,999,990'),
                                     to_char(round(v_set.min_daily_value_usd), 'FM999,999,999,990'));
    end if;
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


-- ---- search: shows the figure, and "tradable only" leaves out low-volume securities ---------------
drop function public.search_securities(text, text, text, text, text[], int, int);
create function public.search_securities(
  p_q text default '', p_feed text default 'YAHOO', p_kind text default null, p_mic text default null,
  p_tradable_kinds text[] default null, p_limit int default 25, p_offset int default 0,
  p_min_daily_value numeric default null)
returns table (id text, symbol text, mic text, currency text, name text, kind text, eligible boolean,
               exchange_name text, market_cap_usd numeric, last_price numeric, price_currency text,
               price_at timestamptz, avg_daily_value_usd numeric, total bigint)
language sql stable security invoker set search_path = '' as $$
  with q as (select upper(btrim(coalesce(p_q, ''))) as t)
  select s.id, s.symbol, s.mic, s.currency::text, s.name, s.kind::text, s.eligible, e.name,
         sq.market_cap_usd, sq.last_price, sq.price_currency::text, sq.price_at, sq.avg_daily_value_usd, count(*) over ()
  from public.securities s
  cross join q
  left join public.exchanges e on e.mic = s.mic
  left join public.security_quotes sq on sq.security_id = s.id
  where s.feed = p_feed
    and (q.t = '' or s.symbol ilike '%' || q.t || '%' or s.name ilike '%' || q.t || '%')
    and (p_kind is null or s.kind::text = p_kind)
    and (p_mic is null or s.mic = p_mic)
    and (p_tradable_kinds is null or (s.eligible and s.kind::text = any (p_tradable_kinds)
         and not (coalesce(p_min_daily_value, 0) > 0
                  and coalesce(sq.avg_daily_value_usd < p_min_daily_value, false))))  -- no figure = allowed
  order by
    case when q.t = '' then 3
         when upper(s.symbol) = q.t or upper(split_part(s.symbol, '.', 1)) = q.t then 0
         when upper(s.symbol) like q.t || '%' then 1
         when upper(s.name) like q.t || '%' then 2
         else 3 end,
    -- companies by size (a company listed in several places is ranked once, by its largest listing)...
    max(sq.market_cap_usd) over (partition by s.name) desc nulls last, s.name,
    -- ...then, within one company, its home market before its second listings
    array_position(array['XNYS','XNAS','ARCX','BATS','XKRX','XKOS','XTKS','XHKG','XSHG','XSHE','XTAI','XASX',
                         'XPAR','XAMS','XSWX','XLON','XETR'], s.mic),
    sq.market_cap_usd desc nulls last, s.id
  limit least(greatest(p_limit, 1), 100) offset greatest(p_offset, 0)
$$;
revoke execute on function public.search_securities(text, text, text, text, text[], int, int, numeric) from public;
grant execute on function public.search_securities(text, text, text, text, text[], int, int, numeric) to anon, authenticated;

-- ---- remove the London copies --------------------------------------------------------------------
create temporary table london_copies on commit drop as
  select s.id, exists (select 1 from public.orders o where o.security_id = s.id)
               or exists (select 1 from public.ledger_entries l where l.security_id = s.id) as used
  from public.securities s
  where s.mic = 'XLON' and s.symbol ~ '^0[A-Z0-9]{3}\.L$';

-- never traded: gone completely
delete from public.security_quotes q using london_copies c where q.security_id = c.id and not c.used;
delete from public.price_fetch_status f using london_copies c where f.security_id = c.id and not c.used;
delete from public.prices p using london_copies c where p.security_id = c.id and not c.used;
delete from public.security_no_trade_days n using london_copies c where n.security_id = c.id and not c.used;
delete from public.corporate_actions a using london_copies c where a.security_id = c.id and not c.used;
update public.security_requests r set security_id = null from london_copies c where r.security_id = c.id and not c.used;
delete from public.securities s using london_copies c where s.id = c.id and not c.used;

-- already traded (Will's 0QZI.L in the trial): kept for the history, blocked for buys, hidden from search
update public.securities s set eligible = false from london_copies c where s.id = c.id and c.used;
delete from public.security_quotes q using london_copies c where q.security_id = c.id and c.used;
