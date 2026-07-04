import inspect

import pytest

pytest.importorskip("crewai")

from tourist_companion_ai.agents.booking_commerce import BookingCommerceCrew
from tourist_companion_ai.commerce_schemas import CommerceNarrative
from tourist_companion_ai.tools import commerce_tools


def test_commerce_tools_are_decorator_defined_and_proposal_only() -> None:
    expected = {
        "search_hotel_offers",
        "query_hotel_policy",
        "enrich_hotel",
        "search_restaurants",
        "extract_official_menu",
        "create_booking_proposal",
    }
    actual = {
        value.name
        for _, value in inspect.getmembers(commerce_tools)
        if hasattr(value, "name") and hasattr(value, "run")
    }
    assert expected <= actual
    assert not any("confirm" in name or name in {"book_hotel", "create_booking"} for name in actual)


def test_commerce_task_requires_narrative_schema(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", "gemini/gemini-3.5-flash")
    task = BookingCommerceCrew().rank_commerce_options()
    assert task.output_pydantic is CommerceNarrative

