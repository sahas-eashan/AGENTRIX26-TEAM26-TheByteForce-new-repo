"""Environment configuration for Supabase connectivity."""

from __future__ import annotations

import os


def supabase_url() -> str:
    return os.getenv("SUPABASE_URL", "").strip()


def supabase_anon_key() -> str:
    return os.getenv("SUPABASE_ANON_KEY", "").strip()


def database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def is_supabase_configured() -> bool:
    """Return whether auth and data API credentials are available."""
    url = supabase_url()
    key = supabase_anon_key()
    if not url or not key:
        return False
    if "replace" in url.lower() or "replace" in key.lower():
        return False
    return True
