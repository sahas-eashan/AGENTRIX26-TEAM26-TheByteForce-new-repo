"""Supabase client factory."""

from __future__ import annotations

from functools import lru_cache

from tourist_companion_ai.db.config import is_supabase_configured, supabase_anon_key, supabase_url
from tourist_companion_ai.db.session_store import AuthSession, clear_session, load_session, save_session


def _looks_like_jwt(token: str) -> bool:
    """Return whether a token has the header.payload.signature JWT shape."""
    return token.count(".") >= 2


@lru_cache(maxsize=1)
def get_supabase_client():
    """Return a cached Supabase client configured from environment variables."""
    if not is_supabase_configured():
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_ANON_KEY in .env"
        )
    try:
        from supabase import create_client
    except ImportError as exc:
        raise RuntimeError("Install the supabase package: pip install supabase") from exc
    return create_client(supabase_url(), supabase_anon_key())


def reset_supabase_client() -> None:
    """Drop the cached client after auth state changes."""
    get_supabase_client.cache_clear()


def session_from_auth_response(response) -> AuthSession:
    """Convert a Supabase auth response into a persisted CLI session."""
    if response.user is None or response.session is None:
        raise RuntimeError("Authentication did not return a user session")
    email = response.user.email or ""
    if not email:
        raise RuntimeError("Authenticated user is missing an email address")
    access_token = response.session.access_token or ""
    refresh_token = response.session.refresh_token or ""
    if not _looks_like_jwt(access_token):
        raise RuntimeError("Authentication returned an invalid access token")
    if not refresh_token:
        raise RuntimeError("Authentication returned an invalid refresh token")
    return AuthSession(
        user_id=str(response.user.id),
        email=email,
        access_token=access_token,
        refresh_token=refresh_token,
    )


def attach_session(client, session: AuthSession):
    """Attach a saved session to a client, refreshing it when needed."""
    try:
        client.auth.set_session(session.access_token, session.refresh_token)
        return client
    except Exception:
        response = client.auth.refresh_session(session.refresh_token)
        refreshed = session_from_auth_response(response)
        save_session(refreshed)
        client.auth.set_session(refreshed.access_token, refreshed.refresh_token)
        return client


def get_authenticated_client():
    """Return a Supabase client with the saved CLI session attached."""
    session = load_session()
    if session is None:
        raise RuntimeError("Not signed in. Run: tourist-companion auth login")
    if not _looks_like_jwt(session.access_token) or not session.refresh_token:
        clear_session()
        raise RuntimeError(
            "Saved session is invalid. Run: tourist-companion auth logout, then auth login"
        )
    client = get_supabase_client()
    try:
        return attach_session(client, session)
    except Exception as exc:
        clear_session()
        reset_supabase_client()
        raise RuntimeError(
            "Session expired or invalid. Run: tourist-companion auth login"
        ) from exc
