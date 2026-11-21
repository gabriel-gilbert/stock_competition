-- =============================================================================================
-- Database-level safety rules. These hold for EVERY role, including the daily job and admins,
-- so a bug in application code can never corrupt the financial record.
-- =============================================================================================

-- ---- append-only tables ---------------------------------------------------------------------
create function private.forbid_change() returns trigger
language plpgsql as $$
begin
  raise exception 'APPEND_ONLY: % on % is not allowed', tg_op, tg_table_name
    using errcode = 'P0001';
end $$;

do $$
declare t text;
begin
  foreach t in array array['ledger_entries', 'executions', 'audit_log', 'price_revisions',
                           'nav_snapshot_history', 'competition_settings']
  loop
    execute format('create trigger %I_no_update_delete before update or delete on public.%I
                    for each row execute function private.forbid_change()', t, t);
    execute format('create trigger %I_no_truncate before truncate on public.%I
                    for each statement execute function private.forbid_change()', t, t);
  end loop;
end $$;

-- ---- ledger invariant: cash and positions never negative at ANY point in time ----------------
-- Same ordering as engine/ledger.py _chrono_key: (effective_at, kind order, ref).
create function private.ledger_kind_order(k public.ledger_kind) returns int
language sql immutable as $$
  select case k
    when 'INITIAL_CAPITAL' then 0 when 'SPLIT' then 1 when 'DIVIDEND_REINVEST' then 2
    when 'DIVIDEND_RESIDUAL_CASH' then 3 when 'DIVIDEND_CASH' then 3
    when 'SELL' then 4 when 'BUY' then 5 when 'FEE' then 6 end
$$;

create function private.check_ledger_invariants() returns trigger
language plpgsql as $$
declare bad record;
begin
  with ordered as (
    select security_id,
           sum(cash_delta_usd) over w_all as cash_run,
           sum(share_delta) over w_sec as share_run
    from public.ledger_entries
    where participant_id = new.participant_id
    window w_all as (order by effective_at, private.ledger_kind_order(kind), ref collate "C", id
                     rows unbounded preceding),
           w_sec as (partition by security_id
                     order by effective_at, private.ledger_kind_order(kind), ref collate "C", id
                     rows unbounded preceding)
  )
  select * into bad from ordered
  where cash_run < 0 or (security_id is not null and share_run < 0)
  limit 1;
  if found then
    raise exception 'LEDGER_INVARIANT: participant % would have negative % (%)',
      new.participant_id,
      case when bad.cash_run < 0 then 'cash' else 'position' end,
      coalesce(bad.security_id, 'USD')
      using errcode = 'P0001';
  end if;
  return null;
end $$;

-- Checked at COMMIT (deferred), after all entries of one execution batch are in.
create constraint trigger ledger_invariants
  after insert on public.ledger_entries
  deferrable initially deferred
  for each row execute function private.check_ledger_invariants();

-- ---- orders: fixed fields never change; only legal status transitions ----------------------------
create function private.guard_order_update() returns trigger
language plpgsql as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'APPEND_ONLY: orders cannot be deleted' using errcode = 'P0001';
  end if;
  if (new.id, new.competition_id, new.participant_id, new.security_id, new.side, new.kind,
      new.window_id, new.amount_usd, new.quantity, new.sell_all, new.idempotency_key,
      new.submitted_at, new.seq)
     is distinct from
     (old.id, old.competition_id, old.participant_id, old.security_id, old.side, old.kind,
      old.window_id, old.amount_usd, old.quantity, old.sell_all, old.idempotency_key,
      old.submitted_at, old.seq) then
    raise exception 'ORDER_IMMUTABLE: only status and reason may change' using errcode = 'P0001';
  end if;
  if new.status is distinct from old.status and not (
       (old.status = 'PENDING' and new.status in ('ACCEPTED', 'REJECTED')) or
       (old.status = 'ACCEPTED' and new.status in ('EXECUTED', 'REJECTED', 'CANCELLED'))) then
    raise exception 'ORDER_STATUS: % -> % is not allowed', old.status, new.status
      using errcode = 'P0001';
  end if;
  new.updated_at := now();
  return new;
end $$;

create trigger orders_guard before update or delete on public.orders
  for each row execute function private.guard_order_update();
create trigger orders_no_truncate before truncate on public.orders
  for each statement execute function private.forbid_change();

-- ---- prices: corrections are allowed (provider fixes) but every old value is kept -------------
create function private.keep_price_revision() returns trigger
language plpgsql as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'APPEND_ONLY: prices cannot be deleted' using errcode = 'P0001';
  end if;
  if (new.close, new.adj_close, new.source) is distinct from (old.close, old.adj_close, old.source) then
    insert into public.price_revisions (security_id, date, old_close, old_adj_close, old_source,
                                        new_close, new_source)
    values (old.security_id, old.date, old.close, old.adj_close, old.source, new.close, new.source);
  end if;
  return new;
end $$;

create trigger prices_keep_revision before update or delete on public.prices
  for each row execute function private.keep_price_revision();

-- ---- NAV snapshots: recomputation keeps the previous value in history -------------------------
create function private.keep_nav_history() returns trigger
language plpgsql as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'APPEND_ONLY: NAV snapshots cannot be deleted' using errcode = 'P0001';
  end if;
  if (new.nav, new.status, new.holdings) is distinct from (old.nav, old.status, old.holdings) then
    insert into public.nav_snapshot_history (participant_id, date, nav, status, holdings, computed_at)
    values (old.participant_id, old.date, old.nav, old.status, old.holdings, old.computed_at);
  end if;
  return new;
end $$;

create trigger nav_keep_history before update or delete on public.nav_snapshots
  for each row execute function private.keep_nav_history();

-- ---------------------------------------------------------------------------------------------
-- Derived views (security_invoker: the reader's own permissions apply)
-- ---------------------------------------------------------------------------------------------
create view public.current_settings with (security_invoker = true) as
  select distinct on (competition_id) *
  from public.competition_settings
  order by competition_id, version desc;

create view public.positions with (security_invoker = true) as
  select participant_id, security_id, sum(share_delta) as shares
  from public.ledger_entries
  where security_id is not null
  group by participant_id, security_id
  having sum(share_delta) <> 0;

create view public.cash_balances with (security_invoker = true) as
  select participant_id, sum(cash_delta_usd) as cash_usd
  from public.ledger_entries
  group by participant_id;
