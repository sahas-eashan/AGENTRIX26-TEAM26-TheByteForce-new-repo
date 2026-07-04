from decimal import Decimal

from tourist_companion_ai.tools.commerce_clients import _estimated_nightly_rate_lkr


def test_unrated_hotels_use_conservative_star_estimate() -> None:
    assert _estimated_nightly_rate_lkr(None) == Decimal("10000.00")


def test_explicit_stars_scale_nightly_rate() -> None:
    assert _estimated_nightly_rate_lkr(4) == Decimal("15000.00")
