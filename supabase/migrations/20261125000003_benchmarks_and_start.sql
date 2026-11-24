-- =============================================================================================
-- 2026-11-25: no separate initial portfolio in continuous trading, and the class portfolio's
-- holdings always visible with the delay.
-- - Trading any time (CONTINUOUS): every order, from the first one, fills at its market's next close.
--   `initial_deadline` now simply means "trading starts"; before it, orders are refused
--   (TRADING_NOT_STARTED). Only system benchmarks still use an INITIAL order (inserted by the setup).
-- - New competitions: benchmarks start at the first close of launch day (NEXT_CLOSE), the same
--   earliest point as students.
-- - Monthly windows (the demo) keep their initial portfolio.
-- =============================================================================================

alter table public.competition_settings alter column initial_price_mode set default 'NEXT_CLOSE';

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
    case when v_set.trading_mode = 'CONTINUOUS' then 'CONTINUOUS'::public.order_kind  -- refused before trading starts
         when now() < v_set.initial_deadline then 'INITIAL'::public.order_kind
         else 'WINDOW'::public.order_kind end, now());
end $$;

-- A weighted initial portfolio only exists with monthly windows.
create or replace function public.submit_initial_portfolio(p_competition_id uuid, p_allocations jsonb)
returns setof public.orders
language plpgsql security definer set search_path = '' as $$
declare v_set public.competition_settings := private.settings_for(p_competition_id);
begin
  if v_set.trading_mode = 'CONTINUOUS' then  -- (a row 'is not null' only when every field is)
    raise exception 'NO_INITIAL_PORTFOLIO: orders fill at the next close from launch day on' using errcode = '22023';
  end if;
  return query select * from private.submit_initial_portfolio_at(p_competition_id, p_allocations, now());
end $$;

-- The class portfolio is anonymous (a sum over everyone), so its holdings are always shown with the
-- delay, even when each classmate's own holdings are private. PUBLIC: no delay.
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
               - case when v_set.holdings_visibility = 'PUBLIC' then 0 else v_set.holdings_delay_days end;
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
