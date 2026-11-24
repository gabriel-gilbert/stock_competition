-- =============================================================================================
-- Securities catalog (2026-11-24): every stock with a market cap >= USD 1B and every ETF on the
-- supported exchanges, refreshed every morning by engine/db/catalog.py. Students search it and
-- trade directly; they can request a missing security, and an organizer approves or rejects it.
-- =============================================================================================

-- ---- where a security came from ----------------------------------------------------------------
alter table public.securities add column source text not null default 'CURATED'
  check (source in ('CURATED', 'CATALOG', 'REQUEST'));

-- Fast "contains" search over ~30,000 names and symbols (the website uses ILIKE '%...%')
create extension if not exists pg_trgm with schema extensions;
create index securities_name_trgm on public.securities using gin (name extensions.gin_trgm_ops);
create index securities_symbol_trgm on public.securities using gin (symbol extensions.gin_trgm_ops);

-- ---- latest snapshot from the screener (display only: fills always use the official close) ----------
create table public.security_quotes (
  security_id    text primary key references public.securities(id),
  market_cap_usd numeric check (market_cap_usd >= 0),
  last_price     numeric check (last_price > 0),       -- as quoted by Yahoo (may be a delayed intraday price)
  price_currency char(3),
  price_at       timestamptz,
  updated_at     timestamptz not null default now()
);
alter table public.security_quotes enable row level security;
revoke insert, update, delete, truncate, references, trigger on public.security_quotes from anon, authenticated;
-- Market data: logged-in users only (data licensing), like public.prices
create policy read_logged_in on public.security_quotes for select to authenticated using (true);

-- ---- requests for securities that are not in the catalog ----------------------------------------
create table public.security_requests (
  id           bigint generated always as identity primary key,
  symbol       text not null check (symbol ~ '^[A-Z0-9][A-Z0-9.=\-]{0,19}$'),
  note         text not null default '' check (length(note) <= 300),
  requested_by uuid not null,
  status       text not null default 'PENDING'
               check (status in ('PENDING', 'APPROVED', 'REJECTED', 'ADDED', 'FAILED')),
  reason       text,                 -- organizer's note, or why the job could not add it
  decided_by   uuid,
  decided_at   timestamptz,
  processed_at timestamptz,
  security_id  text references public.securities(id),
  created_at   timestamptz not null default now()
);
create index security_requests_status_idx on public.security_requests (status, created_at);
alter table public.security_requests enable row level security;
revoke insert, update, delete, truncate, references, trigger on public.security_requests from anon, authenticated;
create policy own_or_admin on public.security_requests for select to authenticated
  using (requested_by = auth.uid() or private.is_any_admin());

-- ---- student: ask for a security -----------------------------------------------------------------
create function public.request_security(p_symbol text, p_note text default '')
returns public.security_requests
language plpgsql security definer set search_path = '' as $$
declare
  v_sym text := upper(btrim(coalesce(p_symbol, '')));
  v_req public.security_requests;
begin
  if auth.uid() is null then raise exception 'NOT_AUTHENTICATED' using errcode = '28000'; end if;
  if not exists (select 1 from public.participants where user_id = auth.uid() and status = 'APPROVED')
     and not private.is_any_admin() then
    raise exception 'NOT_A_PARTICIPANT: only approved participants can request securities' using errcode = '42501';
  end if;
  if v_sym !~ '^[A-Z0-9][A-Z0-9.=\-]{0,19}$' then
    raise exception 'INVALID_SYMBOL: use the Yahoo Finance symbol, e.g. AAPL, 005930.KS or MC.PA' using errcode = '22023';
  end if;
  if exists (select 1 from public.securities where feed = 'YAHOO' and symbol = v_sym) then
    raise exception 'ALREADY_AVAILABLE: % is already in the catalog; search for it on the Securities page', v_sym
      using errcode = '22023';
  end if;
  if exists (select 1 from public.security_requests where symbol = v_sym and status in ('PENDING', 'APPROVED')) then
    raise exception 'ALREADY_REQUESTED: % has already been requested', v_sym using errcode = '22023';
  end if;
  if (select count(*) from public.security_requests where requested_by = auth.uid() and status = 'PENDING') >= 5 then
    raise exception 'TOO_MANY_REQUESTS: you already have 5 requests waiting for an organizer' using errcode = '22023';
  end if;
  insert into public.security_requests (symbol, note, requested_by)
  values (v_sym, left(btrim(coalesce(p_note, '')), 300), auth.uid()) returning * into v_req;
  perform private.audit(null, 'REQUEST_SECURITY', jsonb_build_object('id', v_req.id, 'symbol', v_sym));
  return v_req;
end $$;

-- ---- organizer: approve or reject (the morning job then validates and adds approved ones) ----------
create function public.admin_decide_security_request(p_id bigint, p_approve boolean, p_note text default '')
returns public.security_requests
language plpgsql security definer set search_path = '' as $$
declare v_req public.security_requests;
begin
  if auth.uid() is null or not private.is_any_admin() then
    raise exception 'NOT_ADMIN: admin rights required' using errcode = '42501';
  end if;
  select * into v_req from public.security_requests where id = p_id for update;
  if not found then raise exception 'UNKNOWN_REQUEST' using errcode = '22023'; end if;
  if v_req.status <> 'PENDING' then
    raise exception 'ALREADY_DECIDED: this request is %', v_req.status using errcode = '22023';
  end if;
  update public.security_requests
     set status = case when p_approve then 'APPROVED' else 'REJECTED' end,
         reason = nullif(left(btrim(coalesce(p_note, '')), 300), ''), decided_by = auth.uid(), decided_at = now()
   where id = p_id returning * into v_req;
  perform private.audit(null, 'DECIDE_SECURITY_REQUEST',
                        jsonb_build_object('id', p_id, 'symbol', v_req.symbol, 'approved', p_approve, 'note', p_note));
  return v_req;
end $$;

revoke execute on function public.request_security(text, text), public.admin_decide_security_request(bigint, boolean, text)
  from public, anon;
grant execute on function public.request_security(text, text), public.admin_decide_security_request(bigint, boolean, text)
  to authenticated;
