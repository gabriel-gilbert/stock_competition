-- Every exchange's next official close after a moment, in one call (the website's order form and
-- schedule). Read-only calendar facts, the same rule as public.next_close.
create function public.next_closes(p_at timestamptz default now())
returns table (mic text, name text, tz text, close_time time, next_close timestamptz)
language sql stable security definer set search_path = '' as $$
  select e.mic, e.name, e.tz, e.close_time, private.next_close(e.mic, p_at)
  from public.exchanges e order by 5, 1
$$;
revoke execute on function public.next_closes(timestamptz) from public;
grant execute on function public.next_closes(timestamptz) to anon, authenticated;
