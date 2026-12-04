"""Narrow adapter contracts for the single-URL vertical slice."""

from typing import Protocol

from .models import (
    ExtractionResult,
    FetchOutcome,
    FetchRequest,
    Paragraph,
    RankedEvidence,
    SourceDocument,
)


class MonotonicClock(Protocol):
    """Clock supplied by the caller that owns the total fetch deadline."""

    def monotonic(self) -> float:
        """Return monotonic seconds in the same domain as the request deadline."""
        ...


class FetchAdapter(Protocol):
    """Fetch one absolute HTTP or HTTPS URL without defining transport here."""

    def fetch(self, request: FetchRequest) -> FetchOutcome:
        """Return one allowlisted fetch outcome for ``request``."""
        ...


class ExtractionAdapter(Protocol):
    """Convert admitted content into an ordered local document."""

    def extract(self, outcome: FetchOutcome) -> ExtractionResult:
        """Extract locally or return an allowlisted terminal failure outcome."""
        ...


class LegacyRetrievalWrapper(Protocol):
    """Rank paragraphs through the existing retrieval path without reimplementing it."""

    def rank(
        self,
        question: str,
        source: SourceDocument,
        paragraphs: tuple[Paragraph, ...],
        *,
        limit: int = 10,
    ) -> tuple[RankedEvidence, ...]:
        """Return paragraph identities and ranks, but no fabricated BM25 scores."""
        ...
