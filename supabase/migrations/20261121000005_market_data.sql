-- =============================================================================================
-- Milestone 3: market-data problems are often not tied to one competition (e.g. "Yahoo returned
-- no price for 2330.TW"). Allow global exceptions and system recompute requests.
-- =============================================================================================

alter table public.data_exceptions alter column competition_id drop not null;
drop index public.data_exceptions_open_uniq;
create unique index data_exceptions_open_uniq on public.data_exceptions
  (coalesce(competition_id::text, ''), kind, coalesce(security_id, ''), coalesce(date, '1900-01-01'),
   coalesce(participant_id::text, '')) where status = 'OPEN';

drop policy admin_only on public.data_exceptions;
create policy admin_only on public.data_exceptions for select to authenticated
  using (private.is_admin(competition_id) or (competition_id is null and private.is_any_admin()));

-- requested_by is null when the system itself requests a recompute (e.g. after a price correction)
alter table public.recompute_requests alter column requested_by drop not null;

-- admin_resolve_exception must also work for global exceptions
create or replace function public.admin_resolve_exception(p_exception_id bigint, p_note text)
returns public.data_exceptions
language plpgsql security definer set search_path = '' as $$
declare v_e public.data_exceptions;
begin
  select * into v_e from public.data_exceptions where id = p_exception_id for update;
  if not found then raise exception 'UNKNOWN_EXCEPTION' using errcode = '22023'; end if;
  if v_e.competition_id is null then
    if auth.uid() is null or not private.is_any_admin() then
      raise exception 'NOT_ADMIN: admin rights required' using errcode = '42501';
    end if;
  else
    perform private.require_admin(v_e.competition_id);
  end if;
  update public.data_exceptions set status = 'RESOLVED', resolved_by = auth.uid(), resolved_at = now(),
         resolution_note = p_note where id = p_exception_id returning * into v_e;
  perform private.audit(v_e.competition_id, 'RESOLVE_EXCEPTION', jsonb_build_object('id', p_exception_id, 'note', p_note));
  return v_e;
end $$;
revoke execute on function public.admin_resolve_exception(bigint, text) from public, anon;
grant execute on function public.admin_resolve_exception(bigint, text) to authenticated;

-- ---- keep SYNTHETIC (demo/test) and REAL market data strictly apart -------------------------------
-- Prices are per security (synthetic securities have ids "SYN:..."), but FX and the risk-free rate
-- are per currency/date, so they carry a data-set label. Each competition reads only its own data set.
alter table public.competitions add column dataset text not null default 'REAL'
  check (dataset ~ '^[A-Z0-9_-]{2,20}$');

alter table public.fx_rates add column dataset text not null default 'REAL';
alter table public.fx_rates drop constraint fx_rates_pkey;
alter table public.fx_rates add primary key (dataset, currency, date);

alter table public.risk_free_rates add column dataset text not null default 'REAL';
alter table public.risk_free_rates drop constraint risk_free_rates_pkey;
alter table public.risk_free_rates add primary key (dataset, date);

-- ---- accepted data gaps -------------------------------------------------------------------------
-- A session the exchange calendar expected but the provider never delivered (after a grace period):
-- on the exchange level ("inferred holiday", when no security of that exchange has a close) or for
-- one security (suspension / provider gap). Valuation carries the last close forward on these days.
alter table public.exchange_holidays add column source text not null default 'CALENDAR';

create table public.security_no_trade_days (
  security_id text not null references public.securities(id),
  date        date not null,
  reason      text not null,
  created_at  timestamptz not null default now(),
  primary key (security_id, date)
);
alter table public.security_no_trade_days enable row level security;
revoke insert, update, delete, truncate, references, trigger on public.security_no_trade_days from anon, authenticated;
create policy read_logged_in on public.security_no_trade_days for select to authenticated using (true);

-- ---- where each security's prices come from -----------------------------------------------------
-- Only 'YAHOO' securities are ever downloaded. Demo ('SYNTHETIC') and test ('TEST') securities are
-- never touched by the market-data job, even if their ticker happens to exist on Yahoo.
alter table public.securities add column feed text not null default 'YAHOO'
  check (feed in ('YAHOO', 'SYNTHETIC', 'TEST'));
