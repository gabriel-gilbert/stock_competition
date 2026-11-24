-- =============================================================================================
-- Trading any time (2026-11-24). New values first, in their own migration: Postgres only lets
-- functions use a new enum value once it is committed.
-- =============================================================================================
alter type public.order_kind add value if not exists 'CONTINUOUS';

create type public.trading_mode as enum ('WINDOWS', 'CONTINUOUS');
