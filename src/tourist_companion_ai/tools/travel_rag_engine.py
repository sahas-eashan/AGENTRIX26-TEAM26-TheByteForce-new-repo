"""Local travel RAG and official-site scraping utilities."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import Field

from tourist_companion_ai.security import redact_text, strip_prompt_injection_text
from tourist_companion_ai.schemas import ContractModel, PlanningRequest
from tourist_companion_ai.tools.official_site_scraper import fetch_permitted_html

PLANNING_DATA_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "planning_mock_data.json"
)
LIVE_CONTEXT_DATA_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "live_context_mock_data.json"
)
DEFAULT_CHUNK_WORDS = 120
DEFAULT_CHUNK_OVERLAP = 24
MIN_QUERY_TERMS = 1

STOPWORDS = {
    "a",
    "about",
    "after",
    "and",
    "are",
    "as",
    "at",
    "be",
    "because",
    "by",
    "can",
    "day",
    "do",
    "for",
    "from",
    "how",
    "i",
    "in",
    "include",
    "is",
    "it",
    "like",
    "my",
    "of",
    "on",
    "or",
    "plan",
    "should",
    "sri",
    "lanka",
    "the",
    "to",
    "trip",
    "what",
    "when",
    "with",
}

TERM_EXPANSIONS = {
    "beach": {"beaches", "coast", "sea", "sunset", "lagoon"},
    "beaches": {"beach", "coast", "sea", "sunset", "lagoon"},
    "culture": {"heritage", "temple", "history", "museum"},
    "food": {"cuisine", "curry", "hoppers", "kotthu", "meals", "seafood"},
    "hike": {"hiking", "trail", "peak", "walk"},
    "hiking": {"hike", "trail", "peak", "walk"},
    "scenic": {"viewpoint", "rail", "train", "bridge"},
    "temple": {"shrine", "buddha", "tooth", "modest"},
    "train": {"trains", "rail", "railway", "scenic"},
    "trains": {"train", "rail", "railway", "scenic"},
    "wildlife": {"safari", "animals", "whale", "elephant", "turtle"},
}


class TravelRAGSource(StrEnum):
    """Knowledge source categories indexed by the travel RAG engine."""

    PLANNING_DATASET = "planning_dataset"
    CULTURE_DATASET = "culture_dataset"
    SCRAPED_HTML = "scraped_html"


class TravelRAGDocument(ContractModel):
    """One source document that can be chunked and retrieved by the RAG engine."""

    document_id: str = Field(min_length=1)
    source_type: TravelRAGSource
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = Field(default=None, pattern=r"^https://")
    retrieved_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TravelRAGChunk(ContractModel):
    """One retrievable text chunk with source provenance."""

    chunk_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    source_type: TravelRAGSource
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = Field(default=None, pattern=r"^https://")
    retrieved_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TravelRAGResult(ContractModel):
    """A ranked retrieval result used as evidence by planning and culture tools."""

    chunk_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    source_type: TravelRAGSource
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    score: float = Field(gt=0)
    matched_terms: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = Field(default=None, pattern=r"^https://")
    retrieved_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TravelScrapeResult(ContractModel):
    """Structured output from scraping and indexing one official travel page."""

    source_url: str = Field(pattern=r"^https://")
    final_url: str = Field(pattern=r"^https://")
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    document: TravelRAGDocument
    chunks: list[TravelRAGChunk]


def normalize_text(value: str) -> str:
    """Normalize text for deterministic matching and output."""
    return re.sub(r"\s+", " ", redact_text(value, max_chars=20_000).strip())


def html_to_travel_text(html: str) -> tuple[str, str]:
    """Extract a readable title and body text from travel HTML."""
    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select(
        "script, style, noscript, nav, footer, header, aside, svg, form"
    ):
        element.decompose()

    title_candidates = [
        meta.get("content")
        for meta in soup.select('meta[property="og:title"][content], meta[name="title"][content]')
    ]
    if soup.title and soup.title.string:
        title_candidates.append(soup.title.string)
    first_heading = soup.find(["h1", "h2"])
    if first_heading:
        title_candidates.append(first_heading.get_text(" ", strip=True))
    title = next(
        (
            normalize_text(strip_prompt_injection_text(candidate))
            for candidate in title_candidates
            if candidate
        ),
        "",
    )

    blocks: list[str] = []
    for node in soup.find_all(["h1", "h2", "h3", "p", "li", "td", "th"]):
        text = normalize_text(
            strip_prompt_injection_text(node.get_text(" ", strip=True))
        )
        if text:
            blocks.append(text)
    if not blocks:
        text = normalize_text(strip_prompt_injection_text(soup.get_text(" ", strip=True)))
        if text:
            blocks.append(text)

    body = normalize_text(strip_prompt_injection_text(" ".join(blocks)))
    if not title:
        raise ValueError("scraped HTML does not contain a readable title")
    if not body:
        raise ValueError("scraped HTML does not contain readable travel content")
    return title, body


def chunk_text(
    text: str,
    *,
    max_words: int = DEFAULT_CHUNK_WORDS,
    overlap_words: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Split text into overlapping word chunks for retrieval."""
    if max_words < 20:
        raise ValueError("max_words must be at least 20")
    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("overlap_words must be less than max_words")
    words = normalize_text(text).split()
    if not words:
        raise ValueError("text cannot be blank")
    if len(words) <= max_words:
        return [" ".join(words)]

    chunks: list[str] = []
    step = max_words - overlap_words
    for start in range(0, len(words), step):
        chunk_words = words[start : start + max_words]
        if not chunk_words:
            break
        chunks.append(" ".join(chunk_words))
        if start + max_words >= len(words):
            break
    return chunks


def build_rag_index(
    documents: list[TravelRAGDocument],
    *,
    max_words: int = DEFAULT_CHUNK_WORDS,
    overlap_words: int = DEFAULT_CHUNK_OVERLAP,
) -> list[TravelRAGChunk]:
    """Build retrievable chunks from source documents."""
    chunks: list[TravelRAGChunk] = []
    for document in documents:
        for index, text in enumerate(
            chunk_text(document.text, max_words=max_words, overlap_words=overlap_words),
            start=1,
        ):
            chunks.append(
                TravelRAGChunk(
                    chunk_id=f"{document.document_id}#chunk-{index}",
                    document_id=document.document_id,
                    source_type=document.source_type,
                    title=document.title,
                    text=text,
                    tags=document.tags,
                    source_url=document.source_url,
                    retrieved_at=document.retrieved_at,
                    metadata=document.metadata,
                )
            )
    if not chunks:
        raise RuntimeError("travel RAG index has no chunks")
    return chunks


def retrieve_travel_rag(
    query: str,
    documents: list[TravelRAGDocument],
    *,
    top_k: int = 5,
    required_tags: list[str] | None = None,
) -> list[TravelRAGResult]:
    """Retrieve ranked travel evidence chunks for a query."""
    if top_k < 1:
        raise ValueError("top_k must be positive")
    query_terms = _query_terms(query)
    if len(query_terms) < MIN_QUERY_TERMS:
        raise ValueError("query must contain retrievable terms")

    chunks = build_rag_index(documents)
    required_tag_set = {_slugify(tag) for tag in required_tags or []}
    if required_tag_set:
        chunks = [
            chunk
            for chunk in chunks
            if required_tag_set <= {_slugify(tag) for tag in chunk.tags}
        ]
    if not chunks:
        raise RuntimeError("travel RAG index has no chunks for the requested tags")

    document_frequency = _document_frequency(chunks)
    scored: list[TravelRAGResult] = []
    for chunk in chunks:
        score, matched_terms = _score_chunk(query, query_terms, chunk, document_frequency, len(chunks))
        if score <= 0:
            continue
        scored.append(
            TravelRAGResult(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                source_type=chunk.source_type,
                title=chunk.title,
                text=chunk.text,
                score=round(score, 6),
                matched_terms=matched_terms,
                tags=chunk.tags,
                source_url=chunk.source_url,
                retrieved_at=chunk.retrieved_at,
                metadata=chunk.metadata,
            )
        )

    return sorted(scored, key=lambda item: (-item.score, item.title, item.chunk_id))[:top_k]


def build_planning_rag_documents(data: dict[str, Any]) -> list[TravelRAGDocument]:
    """Convert planning destination data into RAG source documents."""
    documents: list[TravelRAGDocument] = []
    for destination in data["destinations"]:
        activities = destination.get("activity_options", [])
        activity_text = [
            (
                f"{activity['description']} interests "
                f"{', '.join(activity.get('interests', []))}; "
                f"duration {activity.get('duration_hours')} hours; "
                f"cost LKR {activity.get('cost_lkr')}; "
                f"intensity {activity.get('intensity')}."
            )
            for activity in activities
        ]
        accommodation = destination.get("accommodation_lkr", {})
        text = normalize_text(
            " ".join(
                [
                    destination["name"],
                    f"Region {destination['region']}.",
                    f"Destination interests: {', '.join(destination['interests'])}.",
                    f"Recommended nights: {destination['recommended_nights']}.",
                    f"Hotel area: {destination['hotel_area']}.",
                    f"Meals: {', '.join(destination['meal_suggestions'])}.",
                    f"Accommodation LKR budget {accommodation.get('budget')}, "
                    f"balanced {accommodation.get('balanced')}, "
                    f"comfortable {accommodation.get('comfortable')}.",
                    *activity_text,
                ]
            )
        )
        documents.append(
            TravelRAGDocument(
                document_id=f"destination:{_slugify(destination['name'])}",
                source_type=TravelRAGSource.PLANNING_DATASET,
                title=destination["name"],
                text=text,
                tags=[
                    "destination",
                    f"destination:{_slugify(destination['name'])}",
                    f"region:{_slugify(destination['region'])}",
                    *[f"interest:{_slugify(interest)}" for interest in destination["interests"]],
                ],
                metadata={
                    "destination_name": destination["name"],
                    "region": destination["region"],
                    "interests": destination["interests"],
                    "recommended_nights": destination["recommended_nights"],
                },
            )
        )
    return documents


def build_culture_rag_documents(data: dict[str, Any]) -> list[TravelRAGDocument]:
    """Convert culture and etiquette data into RAG source documents."""
    documents: list[TravelRAGDocument] = []
    for record in data["culture_etiquette"]:
        context = str(record["context"])
        rules = [str(rule) for rule in record.get("rules", [])]
        text = normalize_text(
            " ".join(
                [
                    f"{context} culture etiquette guidance.",
                    f"Location: {record.get('location', 'Sri Lanka')}.",
                    f"Risk level: {record['risk_level']}.",
                    "Rules:",
                    *rules,
                ]
            )
        )
        documents.append(
            TravelRAGDocument(
                document_id=f"culture:{_slugify(context)}",
                source_type=TravelRAGSource.CULTURE_DATASET,
                title=f"{context.title()} etiquette",
                text=text,
                tags=[
                    "culture",
                    "etiquette",
                    f"context:{_slugify(context)}",
                    f"risk:{_slugify(record['risk_level'])}",
                ],
                metadata={
                    "context": context,
                    "location": record.get("location", "Sri Lanka"),
                    "risk_level": record["risk_level"],
                    "rules": rules,
                },
            )
        )
    return documents


def retrieve_destination_rag(
    request: PlanningRequest,
    data: dict[str, Any],
    *,
    top_k: int = 8,
) -> list[TravelRAGResult]:
    """Retrieve destination evidence for a planning request."""
    return retrieve_travel_rag(
        _planning_query(request),
        build_planning_rag_documents(data),
        top_k=top_k,
        required_tags=["destination"],
    )


def destination_rag_scores(
    request: PlanningRequest,
    data: dict[str, Any],
    *,
    top_k: int = 20,
) -> dict[str, float]:
    """Return accumulated RAG scores by destination name."""
    scores: dict[str, float] = {}
    for result in retrieve_destination_rag(request, data, top_k=top_k):
        destination_name = str(result.metadata["destination_name"])
        scores[destination_name] = scores.get(destination_name, 0.0) + result.score
    return scores


def retrieve_culture_rag(
    query: str,
    data: dict[str, Any],
    *,
    top_k: int = 3,
) -> list[TravelRAGResult]:
    """Retrieve culture and etiquette evidence for a user situation."""
    return retrieve_travel_rag(
        query,
        build_culture_rag_documents(data),
        top_k=top_k,
        required_tags=["culture", "etiquette"],
    )


def scrape_travel_knowledge(
    source_url: str,
    *,
    tags: list[str] | None = None,
    document_id: str | None = None,
) -> TravelScrapeResult:
    """Fetch, extract, and index an official HTTPS travel page."""
    html, final_url = fetch_permitted_html(source_url)
    title, text = html_to_travel_text(html)
    source_document_id = document_id or f"scraped:{_slugify(urlparse(final_url).netloc)}:{_slugify(title)}"
    document = TravelRAGDocument(
        document_id=source_document_id,
        source_type=TravelRAGSource.SCRAPED_HTML,
        title=title,
        text=text,
        tags=["scraped", *(tags or [])],
        source_url=final_url,
        retrieved_at=datetime.now(timezone.utc),
        metadata={"source_host": urlparse(final_url).netloc},
    )
    return TravelScrapeResult(
        source_url=source_url,
        final_url=final_url,
        title=title,
        text=text,
        document=document,
        chunks=build_rag_index([document]),
    )


@lru_cache(maxsize=1)
def load_default_planning_rag_documents() -> tuple[TravelRAGDocument, ...]:
    """Load default planning documents for direct RAG tool usage."""
    data = json.loads(PLANNING_DATA_PATH.read_text(encoding="utf-8"))
    return tuple(build_planning_rag_documents(data))


@lru_cache(maxsize=1)
def load_default_culture_rag_documents() -> tuple[TravelRAGDocument, ...]:
    """Load default culture documents for direct RAG tool usage."""
    data = json.loads(LIVE_CONTEXT_DATA_PATH.read_text(encoding="utf-8-sig"))
    return tuple(build_culture_rag_documents(data))


def _planning_query(request: PlanningRequest) -> str:
    values = [
        request.raw_request or "",
        request.starting_point,
        request.travel_style,
        request.transport_preference or "",
        " ".join(request.interests),
        " ".join(request.disliked_activities),
        " ".join(request.food_preferences),
        " ".join(request.mobility_constraints),
        "avoid expensive hotels" if request.avoid_expensive_hotels else "",
        "avoid tiring activities low intensity" if request.avoid_tiring_activities else "",
    ]
    return normalize_text(" ".join(value for value in values if value))


def _score_chunk(
    query: str,
    query_terms: Counter[str],
    chunk: TravelRAGChunk,
    document_frequency: dict[str, int],
    total_chunks: int,
) -> tuple[float, list[str]]:
    chunk_text_with_tags = " ".join([chunk.title, chunk.text, " ".join(chunk.tags)])
    chunk_terms = set(_expanded_tokens(chunk_text_with_tags))
    matched_terms = sorted(term for term in query_terms if term in chunk_terms)
    if not matched_terms:
        return 0.0, []

    score = 0.0
    for term in matched_terms:
        idf = math.log((1 + total_chunks) / (1 + document_frequency.get(term, 0))) + 1
        score += query_terms[term] * idf

    normalized_chunk = _normalized_for_phrase(chunk_text_with_tags)
    for phrase in _query_phrases(query):
        if phrase in normalized_chunk:
            score += 2.0
    return score / math.sqrt(max(1, len(chunk_terms))), matched_terms


def _document_frequency(chunks: list[TravelRAGChunk]) -> dict[str, int]:
    frequency: dict[str, int] = {}
    for chunk in chunks:
        for token in set(_expanded_tokens(" ".join([chunk.title, chunk.text, " ".join(chunk.tags)]))):
            frequency[token] = frequency.get(token, 0) + 1
    return frequency


def _query_terms(query: str) -> Counter[str]:
    terms = Counter(_expanded_tokens(query))
    return Counter({term: count for term, count in terms.items() if term not in STOPWORDS})


def _expanded_tokens(text: str) -> list[str]:
    expanded: list[str] = []
    for token in _base_tokens(text):
        expanded.append(token)
        singular = _singularize(token)
        if singular != token:
            expanded.append(singular)
        expanded.extend(TERM_EXPANSIONS.get(token, set()))
        expanded.extend(TERM_EXPANSIONS.get(singular, set()))
    return expanded


def _base_tokens(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if len(token) > 1 and token not in STOPWORDS
    ]


def _singularize(token: str) -> str:
    if token.endswith("ies") and len(token) > 4:
        return f"{token[:-3]}y"
    if token.endswith("es") and len(token) > 3:
        return token[:-2]
    if token.endswith("s") and len(token) > 3:
        return token[:-1]
    return token


def _query_phrases(query: str) -> list[str]:
    normalized = _normalized_for_phrase(query)
    phrases = [
        phrase
        for phrase in re.findall(r"[a-z0-9]+(?:\s+[a-z0-9]+){1,3}", normalized)
        if not all(token in STOPWORDS for token in phrase.split())
    ]
    return phrases


def _normalized_for_phrase(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text.lower())).strip()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise ValueError("slug value cannot be blank")
    return slug
