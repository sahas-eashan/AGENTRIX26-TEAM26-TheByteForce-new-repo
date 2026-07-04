"""Read and write traveller data stored in Supabase."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from tourist_companion_ai.db.client import get_authenticated_client, get_supabase_client
from tourist_companion_ai.db.config import is_supabase_configured
from tourist_companion_ai.db.session_store import load_session
from tourist_companion_ai.security import (
    redact_text,
    sanitize_for_llm,
    validate_user_owned_identifier,
)
from tourist_companion_ai.schemas import TouristProfile, TravellerType, UserFeedbackSignal


class UserDataRepository:
    """Repository for profile, context, feedback, and trip history records."""

    def __init__(self, *, authenticated: bool = True) -> None:
        self._authenticated = authenticated

    @staticmethod
    def _single_row(response: Any) -> dict[str, Any] | None:
        """Return one row from a Supabase response, including empty maybe_single results."""
        if response is None:
            return None
        data = getattr(response, "data", None)
        if not isinstance(data, dict):
            return None
        return data

    @staticmethod
    def _many_rows(response: Any) -> list[dict[str, Any]]:
        """Return all rows from a Supabase response."""
        if response is None:
            return []
        data = getattr(response, "data", None)
        if not isinstance(data, list):
            return []
        return data

    def _client(self):
        if self._authenticated:
            return get_authenticated_client()
        return get_supabase_client()

    @staticmethod
    def is_available() -> bool:
        return is_supabase_configured()

    def get_profile(self, user_id: str) -> TouristProfile | None:
        self._assert_safe_user_fetch(user_id)
        row = self._single_row(
            self._client()
            .table("profiles")
            .select("*")
            .eq("id", user_id)
            .maybe_single()
            .execute()
        )
        if not row:
            return None
        return self._row_to_profile(row)

    def get_current_profile(self) -> TouristProfile | None:
        session = load_session()
        if session is None:
            return None
        return self.get_profile(session.user_id)

    def upsert_profile(self, profile: TouristProfile) -> TouristProfile:
        session = load_session()
        if session is None:
            raise RuntimeError("Not signed in")
        if profile.user_id != session.user_id:
            raise ValueError("profile user_id must match the signed-in user")
        payload = {
            "id": session.user_id,
            "email": session.email,
            "nationality": redact_text(profile.nationality),
            "traveller_type": profile.traveller_type.value,
            "budget": str(profile.budget),
            "currency": profile.currency,
            "trip_days": profile.trip_days,
            "interests": _redact_string_list(profile.interests),
            "travel_style": redact_text(profile.travel_style),
            "disliked_activities": _redact_string_list(profile.disliked_activities),
            "food_preferences": _redact_string_list(profile.food_preferences),
            "mobility_constraints": _redact_string_list(profile.mobility_constraints),
            "previous_feedback": _redact_string_list(profile.previous_feedback),
        }
        self._client().table("profiles").upsert(payload).execute()
        return profile

    def get_user_context(self, user_id: str) -> dict[str, Any]:
        self._assert_safe_user_fetch(user_id)
        row = self._single_row(
            self._client()
            .table("user_context_signals")
            .select("*")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        if not row:
            return {}
        return {
            "user_id": user_id,
            "recent_searches": _redact_string_list(row.get("recent_searches") or []),
            "saved_places": _redact_string_list(row.get("saved_places") or []),
            "inferred_interests": _redact_string_list(row.get("inferred_interests") or []),
            "travel_style_hint": (
                redact_text(row["travel_style_hint"])
                if row.get("travel_style_hint")
                else None
            ),
            "transport_preference": (
                redact_text(row["transport_preference"])
                if row.get("transport_preference")
                else None
            ),
            "avoid_expensive_hotels": bool(row.get("avoid_expensive_hotels")),
            "avoid_tiring_activities": bool(row.get("avoid_tiring_activities")),
            "food_signals": _redact_string_list(row.get("food_signals") or []),
        }

    def upsert_user_context(self, user_id: str, context: dict[str, Any]) -> dict[str, Any]:
        session = load_session()
        if session is None:
            raise RuntimeError("Not signed in")
        if user_id != session.user_id:
            raise ValueError("user_id must match the signed-in user")
        payload = {
            "user_id": user_id,
            "recent_searches": _redact_string_list(context.get("recent_searches", [])),
            "saved_places": _redact_string_list(context.get("saved_places", [])),
            "inferred_interests": _redact_string_list(
                context.get("inferred_interests", [])
            ),
            "travel_style_hint": (
                redact_text(context["travel_style_hint"])
                if context.get("travel_style_hint")
                else None
            ),
            "transport_preference": (
                redact_text(context["transport_preference"])
                if context.get("transport_preference")
                else None
            ),
            "avoid_expensive_hotels": bool(context.get("avoid_expensive_hotels", False)),
            "avoid_tiring_activities": bool(context.get("avoid_tiring_activities", False)),
            "food_signals": _redact_string_list(context.get("food_signals", [])),
        }
        self._client().table("user_context_signals").upsert(payload).execute()
        return self.get_user_context(user_id)

    def save_feedback(
        self,
        feedback: UserFeedbackSignal,
        *,
        user_id: str | None = None,
        trip_id: str | None = None,
    ) -> None:
        session = load_session()
        if session is None:
            raise RuntimeError("Not signed in")
        owner_id = user_id or session.user_id
        validate_user_owned_identifier(owner_id, session.user_id)
        self._client().table("feedback_entries").insert(
            {
                "user_id": owner_id,
                "trip_id": trip_id,
                "activity_or_location": redact_text(feedback.activity_or_location),
                "rating": redact_text(feedback.rating),
                "reason": redact_text(feedback.reason),
                "sentiment": feedback.sentiment,
            }
        ).execute()
        profile = self.get_profile(owner_id)
        if profile is not None:
            note = redact_text(f"{feedback.activity_or_location}: {feedback.reason}")
            updated_notes = list(dict.fromkeys([*profile.previous_feedback, note]))
            self.upsert_profile(profile.model_copy(update={"previous_feedback": updated_notes}))

    def list_feedback(self, user_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        self._assert_safe_user_fetch(user_id)
        return self._many_rows(
            self._client()
            .table("feedback_entries")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )

    def save_trip_record(
        self,
        *,
        request_summary: str,
        payload: dict[str, Any],
        record_type: str = "planning",
        trip_id: str | None = None,
        user_id: str | None = None,
    ) -> None:
        session = load_session()
        if session is None:
            raise RuntimeError("Not signed in")
        owner_id = user_id or session.user_id
        if owner_id != session.user_id:
            raise ValueError("user_id must match the signed-in user")
        self._client().table("trip_history").insert(
            {
                "user_id": owner_id,
                "trip_id": trip_id,
                "record_type": record_type,
                "request_summary": redact_text(request_summary),
                "payload": sanitize_for_llm(payload),
            }
        ).execute()

    def _row_to_profile(self, row: dict[str, Any]) -> TouristProfile:
        return TouristProfile(
            user_id=str(row["id"]),
            nationality=redact_text(row.get("nationality") or "Unknown"),
            traveller_type=TravellerType(row["traveller_type"]),
            budget=Decimal(str(row.get("budget") or "1")),
            currency=row.get("currency") or "LKR",
            trip_days=int(row.get("trip_days") or 1),
            interests=_redact_string_list(row.get("interests") or ["culture"]),
            travel_style=redact_text(row.get("travel_style") or "balanced"),
            disliked_activities=_redact_string_list(row.get("disliked_activities") or []),
            food_preferences=_redact_string_list(row.get("food_preferences") or []),
            mobility_constraints=_redact_string_list(row.get("mobility_constraints") or []),
            previous_feedback=_redact_string_list(row.get("previous_feedback") or []),
        )

    def _assert_safe_user_fetch(self, user_id: str) -> None:
        """Prevent authenticated DB clients from fetching arbitrary user rows."""
        if not self._authenticated:
            return
        session = load_session()
        if session is not None:
            validate_user_owned_identifier(user_id, session.user_id)


def _redact_string_list(values: list[Any]) -> list[str]:
    """Return a string list with PII removed and non-string values normalized."""
    return [redact_text(str(value)) for value in values]
