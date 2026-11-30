-- =============================================================================================
-- Display figures for the Dashboard and Portfolio pages (2026-11-30, user's request).
-- Computed in the database from stored records, like the class portfolio and the leaderboard views.
-- Both are SECURITY INVOKER: row-level security still applies, so a student only ever gets their own.
--
-- 1. holding_costs: what each current holding cost, in USD (average-cost method):
--    - a buy adds its gross amount and its fee; a sell removes the same share of the cost it removes of
--      the shares; a reinvested dividend counts as a purchase at the ex-date close (shares x price x FX);
--      a split changes the shares, not the cost; cash dividends change nothing.
--    - Gain since purchase = today's value - cost (it includes currency moves: the account is in USD).
-- 2. price_changes: each security's change between its last two stored closes, adjusted for a split
--    between them.
-- =============================================================================================

create function public.holding_costs(p_participant uuid)
returns table (security_id text, shares numeric, cost_usd numeric)
language plpgsql stable security invoker set search_path = '' as $$
declare
  v_sec   text;
  v_sh    numeric;
  v_cost  numeric;
  r       record;
begin
  for v_sec in select distinct l.security_id from public.ledger_entries l
                where l.participant_id = p_participant and l.security_id is not null loop
    v_sh := 0;
    v_cost := 0;
    for r in select l.kind, l.share_delta, l.cash_delta_usd, l.price_local, l.fx_usd_per_unit,
                    exists (select 1 from public.ledger_entries b where b.participant_id = l.participant_id
                              and b.kind = 'BUY' and b.ref = l.ref) as buy_fee
               from public.ledger_entries l
              where l.participant_id = p_participant and l.security_id = v_sec
              order by l.effective_at, l.id loop
      if r.kind = 'BUY' then
        v_sh := v_sh + r.share_delta;
        v_cost := v_cost - r.cash_delta_usd;
      elsif r.kind = 'FEE' and r.buy_fee then
        v_cost := v_cost - r.cash_delta_usd;
      elsif r.kind = 'SELL' then
        if v_sh > 0 then
          v_cost := v_cost * (1 - least(-r.share_delta / v_sh, 1));
        end if;
        v_sh := v_sh + r.share_delta;
      elsif r.kind = 'DIVIDEND_REINVEST' then
        v_sh := v_sh + r.share_delta;
        v_cost := v_cost + r.share_delta * coalesce(r.price_local, 0) * coalesce(r.fx_usd_per_unit, 0);
      elsif r.kind = 'SPLIT' then
        v_sh := v_sh + r.share_delta;
      end if;
    end loop;
    if v_sh > 0 then
      security_id := v_sec;
      shares := v_sh;
      cost_usd := round(v_cost, 2);
      return next;
    end if;
  end loop;
end $$;

create function public.price_changes(p_ids text[])
returns table (security_id text, last_date date, last_close numeric, prev_date date, prev_close numeric, change numeric)
language sql stable security invoker set search_path = '' as $$
  with two as (
    select s.id, x.date, x.close, row_number() over (partition by s.id order by x.date desc) as rn
    from unnest(p_ids) as s(id)
    cross join lateral (select p.date, p.close from public.prices p
                        where p.security_id = s.id order by p.date desc limit 2) x
  )
  select a.id, a.date, a.close, b.date, b.close,
         a.close * coalesce((select exp(sum(ln(c.ratio))) from public.corporate_actions c
                             where c.security_id = a.id and c.kind = 'SPLIT'
                               and c.ex_date > b.date and c.ex_date <= a.date), 1) / b.close - 1
  from two a join two b on b.id = a.id and b.rn = 2
  where a.rn = 1
$$;

revoke execute on function public.holding_costs(uuid), public.price_changes(text[]) from public, anon;
grant execute on function public.holding_costs(uuid), public.price_changes(text[]) to authenticated;
