"""Live currency conversion with explicit provider evidence and no fallback rate."""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import httpx
from pydantic import Field

from tourist_companion_ai.schemas import ContractModel

MONEY = Decimal("0.01")
RATE = Decimal("0.000001")
DEFAULT_EXCHANGE_RATE_API_URL = "https://open.er-api.com/v6"
TRANSIENT_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}
MAX_PROVIDER_ATTEMPTS = 3


class CurrencyConversion(ContractModel):
    """A converted amount and the live rate evidence used to calculate it."""

    base_currency: str = Field(pattern=r"^[A-Z]{3}$")
    target_currency: str = Field(pattern=r"^[A-Z]{3}$")
    original_amount: Decimal = Field(gt=0, decimal_places=2)
    converted_amount: Decimal = Field(gt=0, decimal_places=2)
    exchange_rate: Decimal = Field(gt=0)
    provider: str = Field(min_length=1)
    source_url: str = Field(pattern=r"^https://")
    provider_updated_at: datetime
    retrieved_at: datetime
    approximate: bool = True


def _currency_code(value: str) -> str:
    """Normalize and validate an ISO-style currency code."""
    code = value.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise ValueError(f"invalid currency code: {value}")
    return code


def parse_exchange_rate_payload(
    payload: dict[str, Any],
    *,
    amount: Decimal,
    base_currency: str,
    target_currency: str,
    source_url: str,
    retrieved_at: datetime | None = None,
) -> CurrencyConversion:
    """Validate a provider payload and calculate the approximate converted amount."""
    base = _currency_code(base_currency)
    target = _currency_code(target_currency)
    if payload.get("result") != "success":
        raise RuntimeError("exchange-rate provider did not return a successful result")
    if str(payload.get("base_code", "")).upper() != base:
        raise RuntimeError("exchange-rate provider returned an unexpected base currency")
    rates = payload.get("rates")
    if not isinstance(rates, dict) or target not in rates:
        raise RuntimeError(f"exchange-rate provider does not supply {target}")
    rate = Decimal(str(rates[target])).quantize(RATE, rounding=ROUND_HALF_UP)
    if rate <= 0:
        raise RuntimeError("exchange-rate provider returned a non-positive rate")
    original = Decimal(str(amount)).quantize(MONEY, rounding=ROUND_HALF_UP)
    converted = (original * rate).quantize(MONEY, rounding=ROUND_HALF_UP)
    updated_unix = payload.get("time_last_update_unix")
    if not isinstance(updated_unix, int):
        raise RuntimeError("exchange-rate provider omitted its update timestamp")
    return CurrencyConversion(
        base_currency=base,
        target_currency=target,
        original_amount=original,
        converted_amount=converted,
        exchange_rate=rate,
        provider=str(payload.get("provider") or "ExchangeRate-API"),
        source_url=source_url,
        provider_updated_at=datetime.fromtimestamp(updated_unix, tz=timezone.utc),
        retrieved_at=retrieved_at or datetime.now(timezone.utc),
    )


def convert_currency(
    amount: Decimal,
    base_currency: str,
    target_currency: str = "LKR",
) -> CurrencyConversion:
    """Fetch a live rate and convert an amount without cached or fabricated fallback data."""
    base = _currency_code(base_currency)
    target = _currency_code(target_currency)
    root = os.getenv("CURRENCY_API_BASE_URL", DEFAULT_EXCHANGE_RATE_API_URL).rstrip("/")
    if not root.startswith("https://"):
        raise RuntimeError("CURRENCY_API_BASE_URL must use HTTPS")
    source_url = f"{root}/latest/{base}"
    payload = _request_live_rate(source_url, base=base, target=target)
    if not isinstance(payload, dict):
        raise RuntimeError("exchange-rate provider returned a non-object response")
    return parse_exchange_rate_payload(
        payload,
        amount=amount,
        base_currency=base,
        target_currency=target,
        source_url=source_url,
    )


def _request_live_rate(source_url: str, *, base: str, target: str) -> dict[str, Any]:
    """Request one provider with bounded transient retries and no rate fallback."""
    last_error: Exception | None = None
    last_status: int | None = None
    attempts_used = 0
    with httpx.Client(timeout=20.0, follow_redirects=False) as client:
        for attempt in range(1, MAX_PROVIDER_ATTEMPTS + 1):
            attempts_used = attempt
            try:
                response = client.get(source_url)
                last_status = response.status_code
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise RuntimeError("exchange-rate provider returned a non-object response")
                return payload
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code not in TRANSIENT_HTTP_STATUSES:
                    break
                retry_after = exc.response.headers.get("Retry-After")
                delay = _retry_delay(attempt, retry_after)
            except httpx.RequestError as exc:
                last_error = exc
                delay = _retry_delay(attempt, None)
            except ValueError as exc:
                raise RuntimeError(
                    f"exchange-rate provider returned invalid JSON for {base} to {target}"
                ) from exc

            if attempt < MAX_PROVIDER_ATTEMPTS:
                time.sleep(delay)

    status_note = f" (HTTP {last_status})" if last_status is not None else ""
    raise RuntimeError(
        f"live currency conversion failed for {base} to {target}{status_note} "
        f"after {attempts_used} attempt(s)"
    ) from last_error


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    """Return a short bounded retry delay, respecting numeric Retry-After values."""
    if retry_after:
        try:
            return min(max(float(retry_after), 0.0), 5.0)
        except ValueError:
            pass
    return min(0.5 * (2 ** (attempt - 1)), 2.0)
