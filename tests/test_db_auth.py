from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tourist_companion_ai.db.auth import login_user, logout_user, signup_user, whoami
from tourist_companion_ai.db.config import is_supabase_configured
from tourist_companion_ai.db.session_store import AuthSession, clear_session, save_session
from tourist_companion_ai.schemas import TouristProfile, TravellerType


@pytest.fixture(autouse=True)
def _clear_session() -> None:
    clear_session()
    yield
    clear_session()


def test_supabase_config_requires_real_values(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    assert is_supabase_configured() is True


def test_login_persists_session(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.user.id = "11111111-1111-1111-1111-111111111111"
    mock_response.user.email = "traveller@example.com"
    mock_response.session.access_token = "header.payload.signature"
    mock_response.session.refresh_token = "refresh-token-value"
    mock_client.auth.sign_in_with_password.return_value = mock_response

    with patch("tourist_companion_ai.db.auth.get_supabase_client", return_value=mock_client):
        session = login_user("traveller@example.com", "password123")

    assert session.email == "traveller@example.com"
    assert whoami() is not None
    mock_client.auth.sign_in_with_password.assert_called_once()


def test_signup_requires_session(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.session = None
    mock_client.auth.sign_up.return_value = mock_response

    with patch("tourist_companion_ai.db.auth.get_supabase_client", return_value=mock_client):
        with pytest.raises(RuntimeError, match="no login session was returned"):
            signup_user("traveller@example.com", "password123")


def test_login_maps_disabled_email_error(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    mock_client = MagicMock()

    class FakeAuthError(Exception):
        pass

    mock_client.auth.sign_in_with_password.side_effect = FakeAuthError("Email logins are disabled")

    with patch("tourist_companion_ai.db.auth.get_supabase_client", return_value=mock_client):
        with pytest.raises(RuntimeError, match="Email/password login is disabled"):
            login_user("traveller@example.com", "password123")


def test_logout_clears_invalid_session_without_remote_sign_out(monkeypatch) -> None:
    save_session(
        AuthSession(
            user_id="11111111-1111-1111-1111-111111111111",
            email="traveller@example.com",
            access_token="not-a-jwt",
            refresh_token="refresh",
        )
    )
    with patch("tourist_companion_ai.db.auth.get_supabase_client") as get_client:
        logout_user()
    get_client.assert_not_called()
    assert whoami() is None


def test_logout_clears_local_session(monkeypatch) -> None:
    save_session(
        AuthSession(
            user_id="11111111-1111-1111-1111-111111111111",
            email="traveller@example.com",
            access_token="header.payload.signature",
            refresh_token="refresh-token-value",
        )
    )
    mock_client = MagicMock()
    with patch("tourist_companion_ai.db.auth.get_supabase_client", return_value=mock_client):
        logout_user()
    assert whoami() is None


def test_profile_save_requires_signed_in_user(monkeypatch, tmp_path: Path) -> None:
    from tourist_companion_ai.cli import main

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(
        TouristProfile(
            user_id="11111111-1111-1111-1111-111111111111",
            nationality="British",
            traveller_type=TravellerType.FOREIGN,
            budget="180000.00",
            currency="LKR",
            trip_days=6,
            interests=["beaches"],
            travel_style="comfortable",
        ).model_dump_json(),
        encoding="utf-8",
    )
    assert main(["profile", "save", "--input", str(profile_path)]) == 2
