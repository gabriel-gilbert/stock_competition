"""Database connection settings, read from environment variables or the local .env file.

.env is never committed (see .gitignore). Variables:
  DATABASE_URL               postgres connection string (the daily job's database login)
  SUPABASE_URL               API base URL, e.g. http://127.0.0.1:54321
  SUPABASE_SERVICE_ROLE_KEY  admin API key (local seed only)
  SUPABASE_ANON_KEY          public API key (tests of the REST API)
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row

LOCAL_DATABASE_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def setting(name: str, default: str | None = None) -> str | None:
    _load_dotenv()
    return os.environ.get(name, default)


def database_url() -> str:
    return setting("DATABASE_URL", LOCAL_DATABASE_URL)


def is_local(url: str) -> bool:
    return urlparse(url).hostname in ("127.0.0.1", "localhost")


def connect(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or database_url(), row_factory=dict_row, autocommit=False)
