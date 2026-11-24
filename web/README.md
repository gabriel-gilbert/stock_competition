# Website (`web/`)

The students' and organizers' website for the Fudan EMF Global Investment Challenge.
It is only a window onto the database: it never calculates money and never decides whether an
order is allowed. It calls the database's secure functions with the user's own login, and reads
tables that row-level security already filters.

## Run it locally
```
# from the project root, once
supabase start
supabase db reset
python -m engine.db.local_env       # also writes web/.env.local (public key only)
python -m engine.db.seed_demo       # demo competition (synthetic data, finished)
python -m engine.db.seed_practice   # practice competition (real prices, open for trading; needs internet)
python -m engine.db.catalog refresh  # optional: the full catalog of ~31,000 stocks and ETFs (~3 min)

cd web
npm install
npm run dev                          # http://localhost:3000
```
Log in as `alice@demo.local` (student) or `admin1@demo.local` (organizer), password `demo-password-123`.
Switch competition with the picker at the top.

## Checks
```
npm run typecheck && npm run lint && npm test && npm run build
npx playwright install chromium     # once
npm run test:e2e                     # browser tests; needs the local database seeded as above
```

## Where things are
- `app/(app)/…` the logged-in pages; `app/page.tsx` landing; `app/login|signup|join` accounts
- `lib/data.ts` every database read (the catalog is searched page by page with `search_securities`) · `lib/actions.ts` every change (calls the secure functions)
- `components/security-picker.tsx` the search box for choosing a security · `lib/fees.ts` the fee estimate shown before ordering
- `lib/format.ts` numbers and Beijing time · `lib/windows.ts` window open/closed · `lib/updown.ts` red/green setting
- `components/` shared parts (cards, tables, charts, forms, navigation)
- `app/globals.css` all colours (light and dark) and the red/green convention
- Design: `../PRODUCT.md`, `../DESIGN.md`, `../.impeccable/`

## If `npm install` fails with UNABLE_TO_GET_ISSUER_CERT_LOCALLY
On some networks Node does not trust the certificate chain the Mac trusts. Export the Mac's
certificates once and point Node at them (security checks stay on):
```
security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain \
  /Library/Keychains/System.keychain ~/Library/Keychains/login.keychain-db > ~/mac-roots.pem
export NODE_EXTRA_CA_CERTS=~/mac-roots.pem
```
