"""Security-constrained extraction from restaurant- and hotel-owned websites."""

from __future__ import annotations

import json
import socket
import time
from decimal import Decimal, InvalidOperation
from threading import Lock
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from tourist_companion_ai.commerce_schemas import MenuPriceEvidence, SourceEvidence, utc_now
from tourist_companion_ai.security import (
    is_public_ip,
    validate_public_https_url as validate_security_https_url,
)
from tourist_companion_ai.tools.commerce_clients import required_env

MAX_RESPONSE_BYTES = 2_000_000
MAX_REDIRECTS = 3
MIN_HOST_INTERVAL_SECONDS = 1.0
_last_request: dict[str, float] = {}
_rate_lock = Lock()


def validate_public_https_url(url: str) -> str:
    """Require HTTPS and reject credentials, unusual ports, and non-public DNS targets."""
    url = validate_security_https_url(url)
    parsed = urlparse(url)
    addresses = {
        item[4][0]
        for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    }
    if not addresses or any(not is_public_ip(address) for address in addresses):
        raise ValueError("official website must resolve only to public IP addresses")
    return url


def _rate_limit(hostname: str) -> None:
    """Apply a process-wide minimum interval between requests to one host."""
    with _rate_lock:
        previous = _last_request.get(hostname, 0.0)
        wait = MIN_HOST_INTERVAL_SECONDS - (time.monotonic() - previous)
        if wait > 0:
            time.sleep(wait)
        _last_request[hostname] = time.monotonic()


def _robots_allows(client: httpx.Client, url: str, user_agent: str) -> bool:
    """Read robots.txt and report whether the configured crawler may fetch the URL."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    _rate_limit(parsed.hostname or "")
    response = client.get(robots_url)
    if response.status_code == 404:
        return True
    response.raise_for_status()
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())
    return parser.can_fetch(user_agent, url)


def fetch_permitted_html(url: str) -> tuple[str, str]:
    """Fetch permitted HTML with redirect, size, DNS, and content-type protections."""
    user_agent = required_env("SCRAPER_USER_AGENT")
    current = validate_public_https_url(url)
    headers = {"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"}
    with httpx.Client(timeout=20.0, follow_redirects=False, headers=headers) as client:
        for _ in range(MAX_REDIRECTS + 1):
            if not _robots_allows(client, current, user_agent):
                raise RuntimeError("robots.txt does not permit scraping this official website")
            parsed = urlparse(current)
            _rate_limit(parsed.hostname or "")
            with client.stream("GET", current) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise RuntimeError("official website returned a redirect without a location")
                    current = validate_public_https_url(urljoin(current, location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                    raise RuntimeError("official website did not return HTML")
                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > MAX_RESPONSE_BYTES:
                    raise RuntimeError("official website response exceeds the allowed size")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > MAX_RESPONSE_BYTES:
                        raise RuntimeError("official website response exceeds the allowed size")
                    chunks.append(chunk)
                encoding = response.encoding or "utf-8"
                return b"".join(chunks).decode(encoding, errors="replace"), current
    raise RuntimeError("official website exceeded the redirect limit")


def _json_ld_documents(soup: BeautifulSoup) -> list[Any]:
    """Parse valid JSON-LD blocks without interpreting malformed scripts."""
    documents: list[Any] = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            documents.append(json.loads(script.string or script.get_text()))
        except (json.JSONDecodeError, TypeError):
            continue
    return documents


def _walk_json(value: Any):
    """Yield every nested JSON object from a decoded JSON-LD document."""
    if isinstance(value, dict):
        yield value
        for nested in value.values():
            yield from _walk_json(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _walk_json(nested)


def extract_image_url(html: str, page_url: str) -> str | None:
    """Extract an explicit Open Graph or Schema.org image URL from official HTML."""
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.select_one('meta[property="og:image"][content]')
    if meta and meta.get("content"):
        candidate = urljoin(page_url, str(meta["content"]))
        return candidate if urlparse(candidate).scheme == "https" else None
    for document in _json_ld_documents(soup):
        for item in _walk_json(document):
            image = item.get("image")
            if isinstance(image, str):
                candidate = urljoin(page_url, image)
                return candidate if urlparse(candidate).scheme == "https" else None
            if isinstance(image, dict) and isinstance(image.get("url"), str):
                candidate = urljoin(page_url, image["url"])
                return candidate if urlparse(candidate).scheme == "https" else None
            if isinstance(image, list) and image and isinstance(image[0], str):
                candidate = urljoin(page_url, image[0])
                return candidate if urlparse(candidate).scheme == "https" else None
    return None


def extract_menu_prices(
    html: str,
    page_url: str,
    *,
    provider_id: str,
    requested_currency: str,
) -> list[MenuPriceEvidence]:
    """Extract only explicit Schema.org menu item offers from official HTML."""
    soup = BeautifulSoup(html, "html.parser")
    output: list[MenuPriceEvidence] = []
    for document in _json_ld_documents(soup):
        for item in _walk_json(document):
            item_type = item.get("@type")
            types = item_type if isinstance(item_type, list) else [item_type]
            if "MenuItem" not in types:
                continue
            name = item.get("name")
            offer = item.get("offers")
            if isinstance(offer, list):
                offer = offer[0] if offer else None
            if not isinstance(name, str) or not isinstance(offer, dict):
                continue
            currency = str(offer.get("priceCurrency") or "").upper()
            if currency != requested_currency:
                continue
            try:
                price = Decimal(str(offer["price"]))
            except (KeyError, InvalidOperation, ValueError):
                continue
            output.append(
                MenuPriceEvidence(
                    item_name=name,
                    price=price,
                    currency=currency,
                    evidence=SourceEvidence(
                        provider="official_restaurant_website",
                        provider_id=provider_id,
                        source_url=page_url,
                        retrieved_at=utc_now(),
                    ),
                )
            )
    existing = {(item.item_name, item.price, item.currency) for item in output}
    for price_node in soup.select('[itemprop="price"]'):
        raw_price = price_node.get("content") or price_node.get_text(strip=True)
        container = price_node.find_parent(attrs={"itemscope": True})
        if container is None:
            continue
        name_node = container.select_one('[itemprop="name"]')
        currency_node = container.select_one('[itemprop="priceCurrency"]')
        if name_node is None or currency_node is None:
            continue
        name = name_node.get("content") or name_node.get_text(strip=True)
        currency = (
            currency_node.get("content") or currency_node.get_text(strip=True)
        ).upper()
        if not name or currency != requested_currency:
            continue
        try:
            price = Decimal(str(raw_price).replace(",", "").strip())
        except (InvalidOperation, ValueError):
            continue
        key = (str(name), price, currency)
        if key in existing:
            continue
        existing.add(key)
        output.append(
            MenuPriceEvidence(
                item_name=str(name),
                price=price,
                currency=currency,
                evidence=SourceEvidence(
                    provider="official_restaurant_website",
                    provider_id=provider_id,
                    source_url=page_url,
                    retrieved_at=utc_now(),
                ),
            )
        )
    return output
