-- Start the GitHub jobs on time from Supabase.
--
-- GitHub's own schedule is "best effort": on 25 Nov 2026 the morning run started 8.5 hours late and the
-- three Asia runs never started. Supabase's timer (pg_cron) is reliable, so at the same times it asks
-- GitHub to start the workflow (the "workflow_dispatch" API, through pg_net). GitHub's own schedule
-- stays in the workflow files as a backup: the jobs are locked and idempotent, so a second run is harmless.
--
-- The GitHub token lives only in Supabase Vault (encrypted), under the name 'github_actions_token'.
-- Without it (e.g. the local database) the timer runs but does nothing. See docs/DEPLOY.md.

create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

create or replace function private.start_github_job(p_workflow text)
returns bigint
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_token text;
begin
  if p_workflow is null or p_workflow not in ('intraday.yml', 'daily.yml') then
    raise exception 'unknown workflow %', p_workflow;
  end if;
  select s.decrypted_secret into v_token from vault.decrypted_secrets s where s.name = 'github_actions_token';
  if v_token is null or btrim(v_token) = '' then
    return null;
  end if;
  -- Queued; pg_net sends it after this transaction commits. GitHub answers 204 when the run starts.
  return net.http_post(
    url := 'https://api.github.com/repos/gabriel-gilbert/stock_competition/actions/workflows/' || p_workflow || '/dispatches',
    body := jsonb_build_object('ref', 'main'),
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || btrim(v_token),
      'Accept', 'application/vnd.github+json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', 'emf-competition-scheduler',
      'Content-Type', 'application/json'),
    timeout_milliseconds := 15000);
end $$;

revoke all on function private.start_github_job(text) from public, anon, authenticated;

-- Times in UTC, the same as the workflow files (intraday.yml, daily.yml); a test keeps them in sync.
--   07:35 Tokyo/Seoul/Taipei/Sydney  08:05 Shanghai/Shenzhen  09:05 Hong Kong
--   16:35 / 17:35 Europe (summer/winter)  21:05 / 22:05 New York (summer/winter)  00:30 morning run
select cron.schedule('github-intraday-35', '35 7,16,17 * * 1-5', $$select private.start_github_job('intraday.yml')$$);
select cron.schedule('github-intraday-05', '5 8,9,21,22 * * 1-5', $$select private.start_github_job('intraday.yml')$$);
select cron.schedule('github-daily', '30 0 * * 2-6', $$select private.start_github_job('daily.yml')$$);
