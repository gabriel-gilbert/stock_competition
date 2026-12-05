-- Faster security search, same results in the same order.
--
-- The old version took 0.15-1 s per call online:
--   1. The search word arrived as a parameter inside "(word = '' or name ilike ...)", so the planner
--      could not use the trigram indexes and read all ~32,000 securities on every keystroke.
--   2. Company size ("max market cap over (partition by name)") and the total ("count(*) over ()")
--      were window functions: they sorted every matching row by name before picking 25.
--
-- Now: only the filters actually asked for are put into the query, which is planned with the real
-- values (EXECUTE ... USING: values are passed separately, never pasted into the SQL text), so a
-- search word uses the trigram indexes. Company size is a GROUP BY and the final ordering a
-- top-N sort, which never sorts the whole list.

create or replace function public.search_securities(
  p_q text default '', p_feed text default 'YAHOO', p_kind text default null, p_mic text default null,
  p_tradable_kinds text[] default null, p_limit int default 25, p_offset int default 0,
  p_min_daily_value numeric default null)
returns table (id text, symbol text, mic text, currency text, name text, kind text, eligible boolean,
               exchange_name text, market_cap_usd numeric, last_price numeric, price_currency text,
               price_at timestamptz, avg_daily_value_usd numeric, total bigint)
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_q text := upper(btrim(coalesce(p_q, '')));
  v_where text := 's.feed = $1';
begin
  if v_q <> '' then
    v_where := v_where || ' and (s.symbol ilike $2 or s.name ilike $2)';
  end if;
  if p_kind is not null then
    v_where := v_where || ' and s.kind::text = $3';
  end if;
  if p_mic is not null then
    v_where := v_where || ' and s.mic = $4';
  end if;
  if p_tradable_kinds is not null then
    v_where := v_where || ' and s.eligible and s.kind::text = any ($5)'
      -- under the minimum daily traded value: left out; no figure = allowed
      || ' and not (coalesce($6, 0) > 0 and coalesce(sq.avg_daily_value_usd < $6, false))';
  end if;

  return query execute format($q$
    with m as materialized (   -- every matching listing
      select s.id, s.symbol, s.mic, s.currency, s.name, s.kind, s.eligible,
             sq.market_cap_usd, sq.last_price, sq.price_currency, sq.price_at, sq.avg_daily_value_usd,
             case when $7 = '' then 3
                  when upper(s.symbol) = $7 or upper(split_part(s.symbol, '.', 1)) = $7 then 0
                  when upper(s.symbol) like $7 || '%%' then 1
                  when upper(s.name) like $7 || '%%' then 2
                  else 3 end as match_rank
      from public.securities s
      left join public.security_quotes sq on sq.security_id = s.id
      where %s
    ),
    -- a company listed in several places is ranked once, by its largest matching listing
    company as (select m.name, max(m.market_cap_usd) as cap from m group by m.name),
    page as (
      select m.*, company.cap as company_cap
      from m join company on company.name = m.name
      order by m.match_rank, company.cap desc nulls last, m.name,
               -- ...then, within one company, its home market before its second listings
               array_position(array['XNYS','XNAS','ARCX','BATS','XKRX','XKOS','XTKS','XHKG','XSHG','XSHE','XTAI','XASX',
                                    'XPAR','XAMS','XSWX','XLON','XETR'], m.mic),
               m.market_cap_usd desc nulls last, m.id
      limit $8 offset $9
    )
    select p.id, p.symbol, p.mic, p.currency::text, p.name, p.kind::text, p.eligible, e.name,
           p.market_cap_usd, p.last_price, p.price_currency::text, p.price_at, p.avg_daily_value_usd,
           (select count(*) from m)
    from page p
    left join public.exchanges e on e.mic = p.mic
    order by p.match_rank, p.company_cap desc nulls last, p.name,
             array_position(array['XNYS','XNAS','ARCX','BATS','XKRX','XKOS','XTKS','XHKG','XSHG','XSHE','XTAI','XASX',
                                  'XPAR','XAMS','XSWX','XLON','XETR'], p.mic),
             p.market_cap_usd desc nulls last, p.id
  $q$, v_where)
  using p_feed, '%' || v_q || '%', p_kind, p_mic, p_tradable_kinds, p_min_daily_value, v_q,
        least(greatest(p_limit, 1), 100), greatest(p_offset, 0);
end
$fn$;

revoke execute on function public.search_securities(text, text, text, text, text[], int, int, numeric) from public;
grant execute on function public.search_securities(text, text, text, text, text[], int, int, numeric) to anon, authenticated;
