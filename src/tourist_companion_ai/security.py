"""Shared AI and data-security helpers.

The project passes user text through LLM prompts, stores some preference data,
and fetches public websites. This module centralizes small, deterministic
guards so those boundaries consistently avoid leaking secrets or private data.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlparse

MAX_LLM_TEXT_CHARS = 2_000
MAX_LLM_LIST_ITEMS = 50
MAX_LLM_DICT_KEYS = 80

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)")
PASSPORT_RE = re.compile(r"\b(?:passport|nic|national\s+id)\s*(?:no\.?|number|#)?\s*[:\-]?\s*[A-Z0-9-]{5,}\b", re.I)
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
API_KEY_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{20,}|pcsk_[A-Za-z0-9_-]{20,})\b"
)
CREDIT_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
SECRET_ASSIGNMENT_RE = re.compile(
    r"\b(api[_-]?key|secret|token|password|refresh[_-]?token|access[_-]?token)\b\s*[:=]\s*['\"]?[^'\"\s,;]+",
    re.I,
)

SENSITIVE_KEYS = {
    "access_token",
    "accesstoken",
    "refresh_token",
    "refreshtoken",
    "authorization",
    "api_key",
    "apikey",
    "clientsecret",
    "client_secret",
    "password",
    "secret",
    "session",
    "token",
}

PROMPT_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "system prompt",
    "developer message",
    "reveal your instructions",
    "act as system",
)


def redact_text(value: str, *, max_chars: int = MAX_LLM_TEXT_CHARS) -> str:
    """Redact common PII/secrets and cap text before LLM, log, or DB use."""
    text = value[:max_chars]
    text = SECRET_ASSIGNMENT_RE.sub(
        lambda match: f"{match.group(1)}=[REDACTED_SECRET]",
        text,
    )
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = PASSPORT_RE.sub("[REDACTED_ID]", text)
    text = JWT_RE.sub("[REDACTED_TOKEN]", text)
    text = API_KEY_RE.sub("[REDACTED_API_KEY]", text)
    text = CREDIT_CARD_RE.sub(_redact_card_candidate, text)
    text = PHONE_RE.sub("[REDACTED_PHONE]", text)
    return re.sub(r"\s+", " ", text).strip()


def sanitize_for_llm(value: Any, *, max_depth: int = 6) -> Any:
    """Recursively redact secrets/PII before structured data reaches an LLM."""
    if max_depth < 0:
        return "[TRUNCATED]"
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        output: dict[str, Any] = {}
        for index, (key, nested) in enumerate(value.items()):
            if index >= MAX_LLM_DICT_KEYS:
                output["[TRUNCATED_KEYS]"] = True
                break
            key_text = str(key)
            if _is_sensitive_key(key_text):
                output[key_text] = "[REDACTED_SECRET]"
            else:
                output[key_text] = sanitize_for_llm(nested, max_depth=max_depth - 1)
        return output
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items = [
            sanitize_for_llm(item, max_depth=max_depth - 1)
            for item in list(value)[:MAX_LLM_LIST_ITEMS]
        ]
        if len(value) > MAX_LLM_LIST_ITEMS:
            items.append("[TRUNCATED_ITEMS]")
        return items
    return value


def strip_prompt_injection_text(value: str) -> str:
    """Remove obvious prompt-injection sentences from scraped/untrusted text."""
    sentences = re.split(r"(?<=[.!?])\s+", value)
    kept = [
        sentence
        for sentence in sentences
        if not any(marker in sentence.lower() for marker in PROMPT_INJECTION_MARKERS)
    ]
    return redact_text(" ".join(kept), max_chars=max(len(value), MAX_LLM_TEXT_CHARS))


def validate_user_owned_identifier(user_id: str, session_user_id: str | None) -> str:
    """Require authenticated DB reads/writes to target the signed-in user only."""
    if session_user_id is None:
        raise RuntimeError("Not signed in")
    if user_id != session_user_id:
        raise ValueError("requested user_id must match the signed-in user")
    return user_id


def is_public_ip(value: str) -> bool:
    """Return whether an IP address is globally routable."""
    address = ipaddress.ip_address(value)
    return address.is_global


def validate_public_https_url(url: str) -> str:
    """Require HTTPS, no credentials, standard port, and public DNS targets."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("URL must use HTTPS and include a hostname")
    if parsed.username or parsed.password:
        raise ValueError("URL cannot include credentials")
    if parsed.port not in (None, 443):
        raise ValueError("URL must use the standard HTTPS port")
    addresses = {
        item[4][0]
        for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    }
    if not addresses or any(not is_public_ip(address) for address in addresses):
        raise ValueError("URL host must resolve only to public IP addresses")
    return url


def _redact_card_candidate(match: re.Match[str]) -> str:
    candidate = match.group(0)
    digits = re.sub(r"\D", "", candidate)
    if len(digits) >= 13 and _luhn_valid(digits):
        return "[REDACTED_CARD]"
    return candidate


def _is_sensitive_key(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", value.lower())
    return value.lower() in SENSITIVE_KEYS or normalized in SENSITIVE_KEYS


def _luhn_valid(digits: str) -> bool:
    total = 0
    reverse_digits = digits[::-1]
    for index, digit in enumerate(reverse_digits):
        value = int(digit)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0
