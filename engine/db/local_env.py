"""Write the LOCAL Supabase connection settings into .env (never committed).

  python -m engine.db.local_env

Reads them from `supabase status`. These are the standard local-development keys that every
local Supabase uses; real keys for the online project are added in milestone 5.
"""
from __future__ import annotations

import json
import subprocess

from .connection import ROOT

KEYS = {"DB_URL": "DATABASE_URL", "API_URL": "SUPABASE_URL",
        "SERVICE_ROLE_KEY": "SUPABASE_SERVICE_ROLE_KEY", "ANON_KEY": "SUPABASE_ANON_KEY"}


def main() -> int:
    out = subprocess.run(["supabase", "status", "-o", "json"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        print("Local Supabase is not running. Start it with: supabase start")
        return 1
    status = json.loads(out.stdout[out.stdout.index("{"):])
    env = ROOT / ".env"
    lines = [l for l in (env.read_text().splitlines() if env.exists() else []) if l.split("=")[0] not in KEYS.values()]
    lines += [f"{dst}={status[src]}" for src, dst in KEYS.items()]
    env.write_text("\n".join(lines) + "\n")
    print(f"Wrote local settings to {env}")
    # The website only ever gets the PUBLIC anon key, never the service key.
    web_env = ROOT / "web" / ".env.local"
    if web_env.parent.exists():
        web_env.write_text(f"NEXT_PUBLIC_SUPABASE_URL={status['API_URL']}\n"
                           f"NEXT_PUBLIC_SUPABASE_ANON_KEY={status['ANON_KEY']}\n")
        print(f"Wrote website settings to {web_env}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
