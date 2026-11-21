-- =============================================================================================
-- Fudan EMF Global Investment Challenge: core schema
-- Conventions: money in exact numeric, timestamps in timestamptz (UTC), dates are local
-- exchange trading dates. See docs/CONVENTIONS.md.
-- =============================================================================================

create schema if not exists private;  -- helper functions, NOT exposed through the REST API

create type public.security_kind as enum ('EQUITY', 'ETF', 'LEVERAGED_ETF', 'FUND');
create type public.order_side as enum ('BUY', 'SELL');
create type public.order_kind as enum ('INITIAL', 'WINDOW');
create type public.order_status as enum ('PENDING', 'ACCEPTED', 'EXECUTED', 'REJECTED', 'CANCELLED');
create type public.ledger_kind as enum ('INITIAL_CAPITAL', 'BUY', 'SELL', 'FEE', 'DIVIDEND_REINVEST',
                                        'DIVIDEND_RESIDUAL_CASH', 'DIVIDEND_CASH', 'SPLIT');
create type public.action_kind as enum ('SPLIT', 'DIVIDEND');
create type public.initial_price_mode as enum ('PREVIOUS_FRIDAY_CLOSE', 'NEXT_CLOSE');
create type public.window_price_mode as enum ('NEXT_CLOSE', 'DESIGNATED_DAY_CLOSE');
create type public.participant_status as enum ('PENDING', 'APPROVED', 'WITHDRAWN');
create type public.snapshot_status as enum ('FINAL', 'PROVISIONAL');
create type public.visibility as enum ('PRIVATE', 'AFTER_WINDOW', 'PUBLIC');

-- ---------------------------------------------------------------------------------------------
-- Competition setup
-- ---------------------------------------------------------------------------------------------
create table public.competitions (
  id          uuid primary key default gen_random_uuid(),
  slug        text not null unique check (slug ~ '^[a-z0-9-]{3,40}$'),
  name        text not null,
  created_at  timestamptz not null default now()
);

-- Versioned: a change inserts a new row with version + 1; old versions are never modified.
create table public.competition_settings (
  id                      bigint generated always as identity primary key,
  competition_id          uuid not null references public.competitions(id),
  version                 int not null check (version >= 1),
  launch_date             date not null check (extract(isodow from launch_date) = 1),
  initial_deadline        timestamptz not null,
  end_date                date,
  starting_capital        numeric(20,2) not null default 1000000 check (starting_capital > 0),
  max_holdings            int not null default 10 check (max_holdings >= 1),
  max_position_weight     numeric(6,5) check (max_position_weight > 0 and max_position_weight <= 1),
  fractional_shares       boolean not null default false,
  transaction_cost_bps    numeric(8,4) not null default 0 check (transaction_cost_bps >= 0),
  initial_price_mode      public.initial_price_mode not null default 'PREVIOUS_FRIDAY_CLOSE',
  window_price_mode       public.window_price_mode not null default 'NEXT_CLOSE',
  allow_historical_prices boolean not null default false,
  max_stale_days          int not null default 5 check (max_stale_days >= 0),
  max_fill_delay_days     int not null default 5 check (max_fill_delay_days >= 1),
  risk_penalty_lambda     numeric(8,4) not null default 0.5 check (risk_penalty_lambda >= 0),
  min_risk_observations   int not null default 63 check (min_risk_observations >= 2),
  annualization_days      int not null default 252 check (annualization_days > 0),
  allowed_kinds           public.security_kind[] not null default '{EQUITY,ETF,LEVERAGED_ETF}',
  holdings_visibility     public.visibility not null default 'PRIVATE',
  leaderboard_public      boolean not null default false,
  created_by              uuid,
  created_at              timestamptz not null default now(),
  unique (competition_id, version)
);

create table public.competition_admins (
  competition_id uuid not null references public.competitions(id),
  user_id        uuid not null references auth.users(id),
  primary key (competition_id, user_id)
);

create table public.participants (
  id             uuid primary key default gen_random_uuid(),
  competition_id uuid not null references public.competitions(id),
  user_id        uuid references auth.users(id),
  display_name   text not null check (length(display_name) between 1 and 40),
  status         public.participant_status not null default 'PENDING',
  is_benchmark   boolean not null default false,
  joined_at      timestamptz not null default now(),
  approved_at    timestamptz,
  unique (competition_id, user_id),
  check (is_benchmark or user_id is not null)
);

create table public.invite_codes (
  code           text primary key check (length(code) >= 6),
  competition_id uuid not null references public.competitions(id),
  max_uses       int not null check (max_uses >= 1),
  uses           int not null default 0 check (uses >= 0 and uses <= max_uses),
  expires_at     timestamptz,
  created_by     uuid,
  created_at     timestamptz not null default now()
);

create table public.trading_windows (
  id              uuid primary key default gen_random_uuid(),
  competition_id  uuid not null references public.competitions(id),
  label           text not null,
  opens_at        timestamptz not null,
  closes_at       timestamptz not null,
  designated_date date,
  created_at      timestamptz not null default now(),
  check (closes_at > opens_at),
  unique (competition_id, label)
);

-- ---------------------------------------------------------------------------------------------
-- Reference data
-- ---------------------------------------------------------------------------------------------
create table public.exchanges (
  mic        text primary key check (mic ~ '^[A-Z0-9]{4}$'),
  name       text not null,
  tz         text not null,
  close_time time not null
);

create table public.exchange_holidays (
  mic  text not null references public.exchanges(mic),
  date date not null,
  primary key (mic, date)
);

create table public.exchange_early_closes (
  mic        text not null references public.exchanges(mic),
  date       date not null,
  close_time time not null,
  primary key (mic, date)
);

create table public.securities (
  id         text primary key,                       -- e.g. "XKRX:005930"
  symbol     text not null,                          -- provider symbol, e.g. "005930.KS"
  mic        text not null references public.exchanges(mic),
  currency   char(3) not null check (currency ~ '^[A-Z]{3}$'),
  name       text not null,
  kind       public.security_kind not null,
  eligible   boolean not null default true,
  created_at timestamptz not null default now(),
  unique (mic, symbol)
);

-- ---------------------------------------------------------------------------------------------
-- Market data (written only by the daily job)
-- ---------------------------------------------------------------------------------------------
create table public.prices (
  security_id text not null references public.securities(id),
  date        date not null,
  close       numeric not null check (close > 0),   -- official close, as traded
  adj_close   numeric check (adj_close > 0),        -- provider's adjusted close (cross-check only)
  source      text not null,
  fetched_at  timestamptz not null default now(),
  primary key (security_id, date)
);

create table public.price_revisions (
  id            bigint generated always as identity primary key,
  security_id   text not null,
  date          date not null,
  old_close     numeric not null,
  old_adj_close numeric,
  old_source    text not null,
  new_close     numeric not null,
  new_source    text not null,
  revised_at    timestamptz not null default now()
);

create table public.price_fetch_status (
  security_id     text primary key references public.securities(id),
  fetched_through date,
  last_attempt_at timestamptz,
  last_error      text
);

create table public.fx_rates (
  currency     char(3) not null check (currency ~ '^[A-Z]{3}$' and currency <> 'USD'),
  date         date not null,
  usd_per_unit numeric not null check (usd_per_unit > 0),   -- USD value of one unit of currency
  source       text not null,
  fetched_at   timestamptz not null default now(),
  primary key (currency, date)
);

create table public.risk_free_rates (
  date        date primary key,
  annual_rate numeric not null check (annual_rate > -0.05 and annual_rate < 0.5),
  source      text not null,
  fetched_at  timestamptz not null default now()
);

create table public.corporate_actions (
  id          text primary key,
  security_id text not null references public.securities(id),
  kind        public.action_kind not null,
  ex_date     date not null,
  amount      numeric check (amount > 0),
  currency    char(3),
  ratio       numeric check (ratio > 0),
  source      text not null,
  fetched_at  timestamptz not null default now(),
  unique (security_id, ex_date, kind),
  check ((kind = 'DIVIDEND' and amount is not null) or (kind = 'SPLIT' and ratio is not null))
);

-- ---------------------------------------------------------------------------------------------
-- Trading
-- ---------------------------------------------------------------------------------------------
create table public.orders (
  id              uuid primary key default gen_random_uuid(),
  seq             bigint generated always as identity unique,  -- deterministic tie-break
  competition_id  uuid not null references public.competitions(id),
  participant_id  uuid not null references public.participants(id),
  security_id     text not null references public.securities(id),
  side            public.order_side not null,
  kind            public.order_kind not null,
  window_id       uuid references public.trading_windows(id),
  amount_usd      numeric,          -- stored exactly as submitted; rejected orders may hold invalid values
  quantity        numeric,
  sell_all        boolean not null default false,
  idempotency_key text check (length(idempotency_key) <= 100),
  status          public.order_status not null,
  reason          text,
  submitted_at    timestamptz not null default now(),          -- server clock only
  updated_at      timestamptz not null default now(),
  unique (participant_id, idempotency_key),
  check (status = 'REJECTED' or amount_usd is null or (amount_usd > 0 and amount_usd = round(amount_usd, 2))),
  check (status = 'REJECTED' or quantity is null or quantity > 0)
);
create index orders_participant_idx on public.orders (participant_id, status);

create table public.executions (
  order_id        uuid primary key references public.orders(id),  -- an order executes at most once
  participant_id  uuid not null references public.participants(id),
  security_id     text not null references public.securities(id),
  side            public.order_side not null,
  fill_date       date not null,
  fill_at         timestamptz not null,
  quantity        numeric not null check (quantity > 0),
  price_local     numeric not null check (price_local > 0),
  currency        char(3) not null,
  fx_usd_per_unit numeric not null check (fx_usd_per_unit > 0),
  gross_usd       numeric(20,2) not null check (gross_usd >= 0),
  fee_usd         numeric(20,2) not null check (fee_usd >= 0),
  price_source    text not null,
  fx_source       text not null,
  note            text not null default '',
  created_at      timestamptz not null default now()
);

create table public.ledger_entries (
  id              bigint generated always as identity primary key,
  participant_id  uuid not null references public.participants(id),
  kind            public.ledger_kind not null,
  ref             text not null,
  effective_date  date not null,
  effective_at    timestamptz not null,
  security_id     text references public.securities(id),
  share_delta     numeric not null default 0,
  cash_delta_usd  numeric(20,2) not null default 0,
  price_local     numeric,
  fx_usd_per_unit numeric,
  note            text not null default '',
  created_at      timestamptz not null default now(),
  unique (participant_id, kind, ref)          -- no double execution, no double dividend
);
create index ledger_participant_idx on public.ledger_entries (participant_id, effective_at);

-- ---------------------------------------------------------------------------------------------
-- Results
-- ---------------------------------------------------------------------------------------------
create table public.nav_snapshots (
  participant_id    uuid not null references public.participants(id),
  date              date not null,
  nav               numeric not null,
  cash              numeric not null,
  securities_value  numeric not null,
  daily_return      numeric,
  cumulative_return numeric,
  status            public.snapshot_status not null,
  holdings          jsonb not null default '[]',
  problems          jsonb not null default '[]',
  computed_at       timestamptz not null default now(),
  primary key (participant_id, date)
);

create table public.nav_snapshot_history (
  id             bigint generated always as identity primary key,
  participant_id uuid not null,
  date           date not null,
  nav            numeric not null,
  status         public.snapshot_status not null,
  holdings       jsonb not null,
  computed_at    timestamptz not null,
  replaced_at    timestamptz not null default now()
);

create table public.stats_snapshots (
  participant_id        uuid not null references public.participants(id),
  as_of                 date not null,
  nav                   numeric not null,
  cumulative_return     numeric not null,
  n_observations        int not null,
  annual_volatility     numeric,
  sharpe                numeric,
  risk_adjusted_score   numeric,
  max_drawdown          numeric,
  holdings_count        int not null,
  risk_ranking_eligible boolean not null,
  computed_at           timestamptz not null default now(),
  primary key (participant_id, as_of)
);

create table public.leaderboard_snapshots (
  competition_id     uuid not null references public.competitions(id),
  as_of              date not null,
  participant_id     uuid not null references public.participants(id),
  display_name       text not null,
  nav                numeric not null,
  total_return       numeric not null,
  annual_volatility  numeric,
  sharpe             numeric,
  risk_adjusted_score numeric,
  holdings_count     int not null,
  n_observations     int not null,
  rank_return        int not null,
  rank_risk_adjusted int,
  rank_combined      int,
  computed_at        timestamptz not null default now(),
  primary key (competition_id, as_of, participant_id)
);

-- ---------------------------------------------------------------------------------------------
-- Operations
-- ---------------------------------------------------------------------------------------------
create table public.audit_log (
  id             bigint generated always as identity primary key,
  at             timestamptz not null default now(),
  competition_id uuid references public.competitions(id),
  actor_user_id  uuid,
  actor          text not null,           -- 'system', 'job', or the user's id
  action         text not null,
  detail         jsonb not null default '{}'
);

create table public.data_exceptions (
  id              bigint generated always as identity primary key,
  competition_id  uuid not null references public.competitions(id),
  kind            text not null,
  security_id     text,
  date            date,
  participant_id  uuid,
  message         text not null,
  status          text not null default 'OPEN' check (status in ('OPEN', 'RESOLVED')),
  occurrences     int not null default 1,
  first_seen      timestamptz not null default now(),
  last_seen       timestamptz not null default now(),
  resolved_by     uuid,
  resolved_at     timestamptz,
  resolution_note text
);
create unique index data_exceptions_open_uniq on public.data_exceptions
  (competition_id, kind, coalesce(security_id, ''), coalesce(date, '1900-01-01'),
   coalesce(participant_id::text, '')) where status = 'OPEN';

create table public.recompute_requests (
  id             bigint generated always as identity primary key,
  competition_id uuid not null references public.competitions(id),
  from_date      date not null,
  reason         text not null,
  requested_by   uuid not null,
  requested_at   timestamptz not null default now(),
  processed_at   timestamptz
);

create table public.job_runs (
  id             bigint generated always as identity primary key,
  competition_id uuid references public.competitions(id),
  job            text not null,
  run_date       date,
  started_at     timestamptz not null default now(),
  finished_at    timestamptz,
  status         text not null check (status in ('RUNNING', 'SUCCESS', 'FAILED', 'SKIPPED')),
  detail         jsonb not null default '{}'
);
