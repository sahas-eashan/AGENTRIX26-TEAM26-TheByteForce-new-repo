from datetime import datetime, timezone
from decimal import Decimal

from tourist_companion_ai.tools.currency_conversion import parse_exchange_rate_payload


def test_provider_payload_converts_usd_to_lkr_with_evidence() -> None:
    conversion = parse_exchange_rate_payload(
        {
            "result": "success",
            "provider": "ExchangeRate-API",
            "base_code": "USD",
            "time_last_update_unix": 1_750_000_000,
            "rates": {"LKR": 333.788859},
        },
        amount=Decimal("2000"),
        base_currency="USD",
        target_currency="LKR",
        source_url="https://open.er-api.com/v6/latest/USD",
        retrieved_at=datetime(2026, 6, 21, tzinfo=timezone.utc),
    )

    assert conversion.converted_amount == Decimal("667577.72")
    assert conversion.exchange_rate == Decimal("333.788859")
    assert conversion.approximate is True
