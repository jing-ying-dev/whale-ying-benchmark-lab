"""Public contracts for the isolated single-URL vertical slice."""

from .httpx_fetch import (
    HttpxFetchAdapter,
    HttpxFetchConfig,
    SystemMonotonicClock,
    USER_AGENT,
)
from .trafilatura_extraction import (
    TRAFILATURA_REQUIRED_VERSION,
    TrafilaturaExtractionAdapter,
)
from .interfaces import (
    ExtractionAdapter,
    FetchAdapter,
    LegacyRetrievalWrapper,
    MonotonicClock,
)
from .legacy_retrieval import ReadOnlyLegacyRetrievalWrapper
from .models import (
    ExtractedDocument,
    ExtractionResult,
    FetchOutcome,
    FetchRequest,
    FetchStatus,
    MarkdownSlice,
    Paragraph,
    RankedEvidence,
    SliceResearchInput,
    SourceDocument,
)

__all__ = (
    "ExtractedDocument",
    "ExtractionAdapter",
    "ExtractionResult",
    "FetchAdapter",
    "FetchOutcome",
    "FetchRequest",
    "FetchStatus",
    "HttpxFetchAdapter",
    "HttpxFetchConfig",
    "LegacyRetrievalWrapper",
    "MarkdownSlice",
    "MonotonicClock",
    "Paragraph",
    "RankedEvidence",
    "ReadOnlyLegacyRetrievalWrapper",
    "SliceResearchInput",
    "SourceDocument",
    "SystemMonotonicClock",
    "TRAFILATURA_REQUIRED_VERSION",
    "TrafilaturaExtractionAdapter",
    "USER_AGENT",
)
