-- Classmates may see each other's holdings and trades once they are N days old (2026-11-25).
-- New enum value in its own migration: Postgres only lets later statements use it once committed.
alter type public.visibility add value if not exists 'DELAYED';
