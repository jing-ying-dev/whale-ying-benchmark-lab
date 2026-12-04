"""Read-only adapter for the vertical slice's existing retrieval path.

This module delegates tokenization, BM25 construction/scoring, and ranking to
``demo系统/our_system.py``. It translates slice paragraphs into the legacy row
schema, removes rows with no searchable query-token overlap, and translates the
remaining row indexes back into slice DTOs.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

from .models import Paragraph, RankedEvidence, SourceDocument


_LegacyRetrieve = Callable[[object, str, list[dict[str, str]]], list[int]]
_LegacyTokenize = Callable[[str], list[str]]
_LEGACY_MODULE_PATH = (
    Path(__file__).resolve().parents[2] / "demo系统" / "our_system.py"
)


class ReadOnlyLegacyRetrievalWrapper:
    """Rank slice paragraphs by calling the existing legacy retrieval function.

    A fresh minimal agent is created for every non-empty query. Its embedding
    path is disabled and its retrieval cache starts empty, so no cache or vector
    state is shared across wrapper calls.
    """

    def __init__(
        self,
        retrieve: _LegacyRetrieve | None = None,
        tokenize: _LegacyTokenize | None = None,
    ) -> None:
        if retrieve is None or tokenize is None:
            legacy_retrieve, legacy_tokenize = _load_legacy_functions()
            retrieve = retrieve or legacy_retrieve
            tokenize = tokenize or legacy_tokenize
        self._retrieve = retrieve
        self._tokenize = tokenize

    def rank(
        self,
        question: str,
        source: SourceDocument,
        paragraphs: tuple[Paragraph, ...],
        *,
        limit: int = 10,
    ) -> tuple[RankedEvidence, ...]:
        """Return ranked paragraph identities without inventing retrieval scores."""

        if not question.strip():
            return ()
        if limit < 0:
            raise ValueError("limit must be non-negative")

        query_tokens = frozenset(self._tokenize(question))
        if not query_tokens or limit == 0:
            return ()
        paragraph_tokens = tuple(
            frozenset(self._tokenize(paragraph.text)) for paragraph in paragraphs
        )
        if not any(query_tokens & tokens for tokens in paragraph_tokens):
            return ()

        rows = [
            {
                "table": "facts",
                "左值指标名": paragraph.text,
                "等式": paragraph.text,
            }
            for paragraph in paragraphs
        ]
        agent = SimpleNamespace(
            _emb_failed=True,
            _emb_model=None,
            _retr_cache=None,
        )
        order = self._retrieve(agent, question, rows)

        ranked: list[RankedEvidence] = []
        for row_index in order:
            if query_tokens.isdisjoint(paragraph_tokens[row_index]):
                continue
            ranked.append(
                RankedEvidence(
                    rank=len(ranked) + 1,
                    source=source,
                    paragraph=paragraphs[row_index],
                )
            )
            if len(ranked) == limit:
                break
        return tuple(ranked)


def _load_legacy_functions() -> tuple[_LegacyRetrieve, _LegacyTokenize]:
    """Load protected retrieval functions without retaining path edits."""

    module = _load_module_from_path(_LEGACY_MODULE_PATH)
    retrieve = getattr(module, "_hybrid_retrieve", None)
    tokenize = getattr(module, "_tokenize", None)
    if not callable(retrieve) or not callable(tokenize):
        raise ImportError(
            f"legacy retrieval functions are unavailable in {_LEGACY_MODULE_PATH}"
        )
    return retrieve, tokenize


def _load_module_from_path(path: Path) -> ModuleType:
    module_name = "_whaleying_vertical_slice_legacy_retrieval"
    spec = spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load legacy retrieval module from {path}")

    module = module_from_spec(spec)
    original_path = sys.path.copy()
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = original_path
    return module
