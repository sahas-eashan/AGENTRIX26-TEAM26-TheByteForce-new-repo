"""Local session persistence for CLI authentication."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class AuthSession(BaseModel):
    """Serialized Supabase session stored on disk for CLI reuse."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1)
    email: str = Field(min_length=3)
    access_token: str = Field(min_length=1)
    refresh_token: str = Field(min_length=1)


def session_path() -> Path:
    return Path.home() / ".tourist_companion" / "session.json"


def load_session() -> AuthSession | None:
    path = session_path()
    if not path.is_file():
        return None
    return AuthSession.model_validate_json(path.read_text(encoding="utf-8"))


def save_session(session: AuthSession) -> None:
    path = session_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(session.model_dump_json(indent=2), encoding="utf-8")


def clear_session() -> None:
    path = session_path()
    if path.is_file():
        path.unlink()
