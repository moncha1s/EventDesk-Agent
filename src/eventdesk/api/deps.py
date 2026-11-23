"""Shared FastAPI dependencies."""

from functools import lru_cache

from eventdesk.config import get_settings
from supabase import Client, create_client


@lru_cache
def get_db() -> Client:
    """Backend Supabase client using the secret key. It bypasses RLS: callers must check roles."""
    settings = get_settings()
    key = settings.supabase_secret_key.get_secret_value()
    if not key:
        raise RuntimeError("SUPABASE_SECRET_KEY is not set (see `supabase status` for local keys)")
    return create_client(settings.supabase_url, key)
