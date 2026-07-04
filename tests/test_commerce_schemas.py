from datetime import date

import pytest
from pydantic import ValidationError

from tourist_companion_ai.commerce_schemas import (
    HotelSearchRequest,
    RestaurantSearchRequest,
    parse_commerce_request_json,
)


def test_hotel_dates_must_be_ordered() -> None:
    with pytest.raises(ValidationError, match="check_out_date"):
        HotelSearchRequest(
            request_id="bad-dates",
            destination="Ella",
            check_in_date=date(2026, 8, 12),
            check_out_date=date(2026, 8, 10),
            adults=2,
            rooms=1,
            currency="LKR",
        )


def test_hotel_request_requires_iso_currency() -> None:
    with pytest.raises(ValidationError):
        HotelSearchRequest(
            request_id="bad-currency",
            destination="Ella",
            check_in_date=date(2026, 8, 10),
            check_out_date=date(2026, 8, 12),
            adults=2,
            rooms=1,
            currency="lkr",
        )


def test_discriminated_restaurant_request() -> None:
    request = parse_commerce_request_json(
        '{"request_type":"restaurant","request_id":"food-1","location":"Galle Fort",'
        '"currency":"LKR"}'
    )
    assert isinstance(request, RestaurantSearchRequest)


def test_counts_and_price_limits_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        RestaurantSearchRequest(
            request_id="food-2",
            location="Galle",
            currency="LKR",
            max_meal_price=0,
        )

