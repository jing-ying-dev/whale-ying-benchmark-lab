"""Data-transfer objects for the single-URL vertical slice.

These types describe boundaries only. They do not fetch, extract, rank, or render
content, and they are intentionally separate from the formal M0 data models.
"""

from dataclasses import dataclass
from typing import Literal


FetchStatus = Literal[
    "success",
    "blocked",
    "timeout",
    "redirect_error",
    "http_error",
    "unsupported_content_type",
    "transfer_too_large",
    "decoded_too_large",
    "empty_content",
    "fetch_error",
]


@dataclass(frozen=True, slots=True)
class SliceResearchInput:
    """One research question and one absolute HTTP or HTTPS URL."""

    question: str
    submitted_url: str


@dataclass(frozen=True, slots=True)
class FetchRequest:
    """Input for one adapter fetch under an outer absolute deadline."""

    original_url: str
    deadline_monotonic: float


@dataclass(frozen=True, slots=True)
class FetchOutcome:
    """Allowlisted result of one fetch attempt.

    ``decoded_content`` is present only for admitted successful content. Failure
    details use a stable reason code rather than exception or environment text.
    """

    status: FetchStatus
    original_url: str
    final_url: str | None = None
    media_type: str | None = None
    charset: str | None = None
    title_candidate: str | None = None
    decoded_content: bytes | None = None
    reason_code: str | None = None
    http_status: int | None = None
    redirect_chain: tuple[str, ...] = ()
    transfer_bytes: int = 0
    decoded_bytes_count: int = 0


@dataclass(frozen=True, slots=True)
class SourceDocument:
    """Minimal source identity displayed by the vertical slice."""

    original_url: str
    final_url: str
    title: str


@dataclass(frozen=True, slots=True)
class Paragraph:
    """One extracted paragraph in source order."""

    ordinal: int
    text: str


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """A source and its ordered paragraphs after adapter extraction."""

    source: SourceDocument
    paragraphs: tuple[Paragraph, ...]


type ExtractionResult = ExtractedDocument | FetchOutcome


@dataclass(frozen=True, slots=True)
class RankedEvidence:
    """One ranked paragraph without a fabricated BM25 score."""

    rank: int
    source: SourceDocument
    paragraph: Paragraph


@dataclass(frozen=True, slots=True)
class MarkdownSlice:
    """Input DTO for the later slice-specific Markdown renderer."""

    format_version: str
    research_question: str
    generated_at_utc: str
    items: tuple[RankedEvidence, ...]
    verification_notice: str
