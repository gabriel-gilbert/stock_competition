# Going online (milestone 5)

Everything stays free: **Supabase** (database and logins), **Vercel** (website), **GitHub Actions** (daily jobs).
Do the steps in order. Steps marked 🔑 need your own accounts, so only you can do them; Claude can do the rest
once you have given it the values. Never paste passwords or keys into a GitHub issue, a commit or a chat with
classmates.

## 1. 🔑 Create the online database (Supabase, free)
1. Sign up at supabase.com (GitHub login is easiest) and create a **new project**.
   - Name: `emf-challenge`. Region: the one closest to most students (for example Tokyo or Singapore).
   - Choose a strong **database password** and keep it in your password manager.
2. In the project, note three things (Claude needs the first two, GitHub the third):
   - **Project URL** (Project Settings → API), e.g. `https://abcd1234.supabase.co`
   - **Anon / publishable key** (same page). This one is public by design: row-level security protects the data.
   - **Connection string**: the **Connect** button → **Session pooler** (port 5432). Use the *pooler*, not the
     "direct connection": GitHub's servers can't reach the direct address (IPv6 only on free projects).
     Replace `[YOUR-PASSWORD]` with the database password.
3. Authentication settings:
   - **Email provider → turn off "Confirm email".** The free plan only sends a few emails per hour, which would
     block 50 students signing up at once. Joining still needs an invite code **and** an organizer's approval.
   - **Site URL**: set it to the website address from step 3 once you have it.

## 2. Put the database structure online
On this Mac, in the project folder (Claude can run these with you):
```
supabase login                         # opens the browser once
supabase link --project-ref abcd1234   # the part before .supabase.co
supabase db push --remote              # creates every table, rule and function from supabase/migrations/
supabase migration list --remote       # check: every migration appears in both columns
```
`db push` only applies migrations; it never deletes data. Run it again after future database changes.
⚠️ Without `--remote`, this version of the Supabase CLI pushes to the **local** database on your Mac instead
(it then just says "up to date").

## 3. 🔑 Put the website online (Vercel, free)
1. Sign up at vercel.com with GitHub, **Add New → Project**, and import the `stock_competition` repository.
2. **Root Directory: `web`**. Framework: Next.js (detected automatically).
3. Environment variables (Production and Preview):
   - `NEXT_PUBLIC_SUPABASE_URL` = the Project URL
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` = the anon / publishable key

   Never add the service-role / secret key to Vercel: the website doesn't need it.
4. Deploy. Vercel gives an address like `emf-challenge.vercel.app`. Put it in Supabase's **Site URL** (step 1.3).

## 4. 🔑 Let GitHub run the daily jobs
GitHub → the repository → **Settings → Secrets and variables → Actions → New repository secret**:
- Name `DATABASE_URL`, value: the Session pooler connection string from step 1.2.

The schedules (`daily.yml`, `intraday.yml`, `backup.yml`) only run from the **main** branch, so they start after
step 5.

### 4b. 🔑 Let Supabase start the jobs on time
GitHub's own timer is "best effort": runs can start hours late or not at all (25 Nov 2026: the morning run came
8.5 h late, the Asia runs never came). So Supabase's timer asks GitHub to start each job at the right moment;
GitHub's timer stays as a backup.
1. GitHub → your picture → **Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token**.
   - Name: `emf-scheduler`. Expiration: after the competition ends.
   - Repository access: **Only select repositories** → `stock_competition`.
   - Permissions → Repository permissions → **Actions: Read and write**. Nothing else.
   - Generate, and copy the token (it starts with `github_pat_`).
2. Supabase dashboard → **SQL Editor** → run this. Replace only `PASTE-TOKEN-HERE`; leave the other two lines
   exactly as they are (the second one is the name, which is NOT encrypted, so the token must never go there):
   ```sql
   select vault.create_secret(
     'PASTE-TOKEN-HERE',
     'github_actions_token',
     'starts the GitHub jobs');
   ```
   Check: `select name from vault.secrets;` shows `github_actions_token` and nothing starting with `github_pat_`.
   The token is stored encrypted in Supabase Vault. It is never in the code, `.env` or GitHub.
   To replace it later: `select vault.update_secret((select id from vault.secrets where name = 'github_actions_token'), 'new token');`
3. Check: in the SQL Editor, `select private.start_github_job('intraday.yml');` then, a few seconds later,
   `select status_code, content from net._http_response order by created desc limit 1;` shows **204** and a new
   run appears under GitHub → Actions. (401 means the token is wrong or expired.)

**Catch up after a missed run:** GitHub → Actions → "Execute orders after each market close" → Run workflow,
with *lookback hours* 12 (closes up to 12 hours ago count). Orders still fill at the right close.

## 5. Merge into main (needs your explicit OK)
The finished work is on `feature/trading-and-catalog` (it contains milestones 1–4 and everything after).
Claude merges it into `main` only when you say so, then deletes the old branches.

## 6. Fill the catalog and create the real competition
1. GitHub → **Actions → "Daily market data and valuation" → Run workflow**. The first run lists about 31,000
   stocks and ETFs (about 3 minutes). From then on it runs every morning at 08:30 Beijing time.
2. Both organizers **sign up on the website** (so their emails exist).
3. Create the competition (on this Mac, with `DATABASE_URL` set to the online connection string):
   ```
   python -m engine.db.setup_competition --dry-run \
     --name "Fudan EMF Global Investment Challenge 2027" --slug emf-2027 \
     --launch 2027-03-01 --end 2027-06-30 \
     --admin you@example.com --admin other.organizer@example.com \
     --invite EMF-2027 --uses 60
   ```
   Check the summary, then run the same command without `--dry-run`.
   - The launch must be a Monday. The initial-portfolio deadline defaults to that Monday 07:00 Beijing time;
     the initial portfolio fills at the previous Friday's close.
   - Rules default to: trading any time, every order at its market's next close, fractional shares,
     fee 0.05% capped at USD 10, max 10 holdings, USD 1,000,000 each. Organizer → Settings can change them
     until the deadline (launch rules lock after it).
4. Give students the website address and the invite code. Approve them in **Organizer → Participants**.

## 7. Check that everything works
- Log in, join, approve a test student, place a small order: the order page says when it will fill.
- GitHub → Actions: the morning run and the runs after each market close show green ticks.
- Organizer → **Job runs** and **Data issues** on the website show the same runs and any problems.

## Good to know
- **Free Supabase projects pause after a week without activity.** The daily job keeps it active once it runs
  from main. If it ever pauses, "Restore" in the Supabase dashboard brings it back with all data.
- **Backups:** `backup.yml` saves an **encrypted** copy of all competition data every Sunday as a GitHub artifact,
  kept for 90 days. The repository is public, so anyone with a GitHub account can download the file; without the
  passphrase it is useless. Login accounts live in Supabase's separate `auth` area and are not in it; after a full
  restore, people would sign up again with the same emails.
  - 🔑 **Passphrase (once):** make up a long passphrase (at least 20 characters, e.g. five random words), save it in
    your password manager, then on this Mac run `! gh secret set BACKUP_PASSPHRASE` and paste it when asked.
    **Lose it and the backups can't be opened.** Without the secret the backup job fails on purpose: it never
    saves an unencrypted copy.
  - **Restore:** GitHub → Actions → "Weekly database backup" → a run → download `database-backup` and unzip it.
    Then `brew install gnupg` and `gpg -d backup-YYYY-MM-DD.sql.gz.gpg | gunzip > backup.sql` (asks for the passphrase).
- **Public repository:** the code is public (it contains no secrets: those live only in GitHub secrets, Supabase
  Vault and `.env`). GitHub Actions minutes are then free and unlimited. GitHub switches off scheduled workflows
  in public repositories after 60 days without commits; the daily job switches them back on every morning
  (`keep-jobs-enabled`). If GitHub ever emails that a workflow was disabled: Actions → the workflow →
  **Enable workflow**.
- **Size:** the catalog uses a few MB; prices are only stored for securities someone holds or ordered. Far below
  the free 500 MB.
- **Demo and practice competitions** are local only; they are not created online.
