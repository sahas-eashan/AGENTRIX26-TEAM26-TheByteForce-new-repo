"""Verify Supabase connectivity from environment variables."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def main() -> int:
    url = os.getenv("SUPABASE_URL", "").strip()
    anon = os.getenv("SUPABASE_ANON_KEY", "").strip()
    database_url = os.getenv("DATABASE_URL", "").strip()

    print("=" * 60)
    print("SUPABASE CONFIGURATION")
    print("=" * 60)
    print(f"SUPABASE_URL set: {bool(url)}")
    print(f"SUPABASE_ANON_KEY set: {bool(anon)}")
    print(f"DATABASE_URL set: {bool(database_url)}")

    if not url or not anon:
        print("\nMissing SUPABASE_URL or SUPABASE_ANON_KEY.")
        return 1

    try:
        from supabase import create_client

        client = create_client(url, anon)
        health = client.table("profiles").select("id", count="exact").limit(1).execute()
        print(f"\nAPI reachable. profiles table count: {health.count}")
    except Exception as exc:
        print(f"\nSupabase API check failed: {exc}")
        print("Run supabase/migrations/001_initial_schema.sql in the SQL editor first.")
        return 1

    if database_url and "replace" not in database_url.lower():
        try:
            import psycopg

            with psycopg.connect(database_url) as conn:
                with conn.cursor() as cur:
                    cur.execute("select 1")
                    cur.fetchone()
            print("Direct PostgreSQL connection: OK")
        except Exception as exc:
            print(f"Direct PostgreSQL connection failed: {exc}")
            return 1

    print("\nSupabase looks ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
