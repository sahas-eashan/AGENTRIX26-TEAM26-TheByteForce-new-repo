"""Supabase email/password authentication for the CLI."""

from __future__ import annotations

from tourist_companion_ai.db.client import (
    get_supabase_client,
    reset_supabase_client,
    session_from_auth_response,
)
from tourist_companion_ai.db.config import is_supabase_configured
from tourist_companion_ai.db.session_store import AuthSession, clear_session, load_session, save_session


def _friendly_auth_error(exc: Exception) -> RuntimeError:
    """Convert Supabase auth API failures into actionable CLI errors."""
    message = str(exc)
    if "Email logins are disabled" in message:
        return RuntimeError(
            "Email/password login is disabled in Supabase. "
            "Enable it under Authentication → Providers → Email."
        )
    if "Invalid login credentials" in message:
        return RuntimeError("Invalid email or password.")
    if "Email not confirmed" in message:
        return RuntimeError(
            "Email is not confirmed yet. Check your inbox or disable "
            "email confirmation under Authentication → Providers → Email."
        )
    return RuntimeError(f"Authentication failed: {message}")


def _auth_call(action):
    try:
        return action()
    except RuntimeError:
        raise
    except Exception as exc:
        raise _friendly_auth_error(exc) from exc


def signup_user(email: str, password: str) -> AuthSession:
    """Create a Supabase Auth user and persist the returned session."""
    if not is_supabase_configured():
        raise RuntimeError("Supabase is not configured")
    client = get_supabase_client()
    response = _auth_call(lambda: client.auth.sign_up({"email": email, "password": password}))
    if response.session is None:
        raise RuntimeError(
            "Account created, but no login session was returned. "
            "Confirm your email in your inbox, or disable 'Confirm email' under "
            "Supabase → Authentication → Providers → Email, then run auth login."
        )
    session = session_from_auth_response(response)
    save_session(session)
    reset_supabase_client()
    return session


def login_user(email: str, password: str) -> AuthSession:
    """Sign in with email/password and persist the session."""
    if not is_supabase_configured():
        raise RuntimeError("Supabase is not configured")
    client = get_supabase_client()
    response = _auth_call(
        lambda: client.auth.sign_in_with_password({"email": email, "password": password})
    )
    session = session_from_auth_response(response)
    save_session(session)
    reset_supabase_client()
    return session


def logout_user() -> None:
    """Clear the local CLI session and revoke the remote session when possible."""
    from tourist_companion_ai.db.client import _looks_like_jwt

    session = load_session()
    if session is not None and _looks_like_jwt(session.access_token) and session.refresh_token:
        try:
            client = get_supabase_client()
            client.auth.set_session(session.access_token, session.refresh_token)
            client.auth.sign_out()
        except Exception:
            pass
    clear_session()
    reset_supabase_client()


def whoami() -> AuthSession | None:
    """Return the current CLI session, if any."""
    return load_session()
