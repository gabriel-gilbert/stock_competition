-- Catalog search ranked the way people expect: exact symbol first, then symbol starting with the
-- text, then name starting with it, then anything containing it; bigger companies first, each company's
-- listings together with its home market first.
-- SECURITY INVOKER: row-level security still applies (the quote snapshot is logged-in only).
create function public.search_securities(
  p_q text default '', p_feed text default 'YAHOO', p_kind text default null, p_mic text default null,
  p_tradable_kinds text[] default null, p_limit int default 25, p_offset int default 0)
returns table (id text, symbol text, mic text, currency text, name text, kind text, eligible boolean,
               exchange_name text, market_cap_usd numeric, last_price numeric, price_currency text,
               price_at timestamptz, total bigint)
language sql stable security invoker set search_path = '' as $$
  with q as (select upper(btrim(coalesce(p_q, ''))) as t)
  select s.id, s.symbol, s.mic, s.currency::text, s.name, s.kind::text, s.eligible, e.name,
         sq.market_cap_usd, sq.last_price, sq.price_currency::text, sq.price_at, count(*) over ()
  from public.securities s
  cross join q
  left join public.exchanges e on e.mic = s.mic
  left join public.security_quotes sq on sq.security_id = s.id
  where s.feed = p_feed
    and (q.t = '' or s.symbol ilike '%' || q.t || '%' or s.name ilike '%' || q.t || '%')
    and (p_kind is null or s.kind::text = p_kind)
    and (p_mic is null or s.mic = p_mic)
    and (p_tradable_kinds is null or (s.eligible and s.kind::text = any (p_tradable_kinds)))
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
revoke execute on function public.search_securities(text, text, text, text, text[], int, int) from public;
grant execute on function public.search_securities(text, text, text, text, text[], int, int) to anon, authenticated;
