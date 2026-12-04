"""Offline body extraction for the isolated single-URL vertical slice.

The adapter accepts only bytes already admitted by the fetch adapter. It uses
Trafilatura's extraction cascade for HTML and never invokes its download APIs.
Plain text follows a local deterministic normalization path.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
import re
import unicodedata
from typing import Any

import trafilatura

from .models import (
    ExtractedDocument,
    ExtractionResult,
    FetchOutcome,
    FetchStatus,
    Paragraph,
    SourceDocument,
)


TRAFILATURA_REQUIRED_VERSION = "2.4.0"
_ALLOWED_MEDIA_TYPES = frozenset({"text/html", "text/plain"})
_BODY_BLOCK_TAGS = frozenset({"head", "p", "quote", "item", "code", "cell"})
_BLANK_LINE_PATTERN = re.compile(r"\n[^\S\n]*\n+")
_WHITESPACE_PATTERN = re.compile(r"\s+")


class TrafilaturaExtractionAdapter:
    """Extract an admitted HTML or plain-text response without network access."""

    def extract(self, outcome: FetchOutcome) -> ExtractionResult:
        """Return an extracted document or an allowlisted terminal failure.

        Existing non-success outcomes pass through unchanged. Invalid success
        inputs become ``fetch_error``; extraction exceptions and content with no
        usable paragraphs become ``empty_content`` with stable reason codes.
        """

        if outcome.status != "success":
            return outcome
        if (
            outcome.final_url is None
            or outcome.media_type not in _ALLOWED_MEDIA_TYPES
            or outcome.decoded_content is None
        ):
            return _failure(outcome, "fetch_error", "extraction_input_invalid")

        try:
            if outcome.media_type == "text/html":
                title_candidate, raw_blocks = _extract_html(
                    outcome.decoded_content,
                    outcome.final_url,
                )
            else:
                title_candidate = None
                plain_text = _decode_plain_text(
                    outcome.decoded_content,
                    outcome.charset,
                )
                raw_blocks = (plain_text,)
            paragraphs = _make_paragraphs(raw_blocks)
        except Exception:
            return _failure(outcome, "empty_content", "extraction_failed")

        if not paragraphs:
            return _failure(outcome, "empty_content", "no_extractable_content")

        title = _normalize_inline(title_candidate)
        if not title:
            title = _normalize_inline(outcome.title_candidate)
        if not title:
            title = outcome.final_url

        return ExtractedDocument(
            source=SourceDocument(
                original_url=outcome.original_url,
                final_url=outcome.final_url,
                title=title,
            ),
            paragraphs=paragraphs,
        )


def _extract_html(content: bytes, final_url: str) -> tuple[str | None, tuple[str, ...]]:
    """Run Trafilatura's normal cascade and retain its body block boundaries."""

    document = trafilatura.bare_extraction(
        content,
        url=final_url,
        fast=False,
        no_fallback=False,
        include_comments=False,
        output_format="python",
        include_tables=True,
        include_images=False,
        include_formatting=False,
        include_links=False,
        deduplicate=False,
        with_metadata=True,
    )
    if document is None:
        return None, ()

    blocks = _document_body_blocks(document.body)
    if not blocks and isinstance(document.text, str):
        blocks = (document.text,)
    title = document.title if isinstance(document.title, str) else None
    return title, blocks


def _document_body_blocks(body: Any) -> tuple[str, ...]:
    """Read semantic blocks from Trafilatura's extracted body tree in order."""

    if body is None or not callable(getattr(body, "iter", None)):
        return ()

    blocks: list[str] = []
    for element in body.iter():
        if _local_tag(element) not in _BODY_BLOCK_TAGS:
            continue
        if any(
            descendant is not element and _local_tag(descendant) in _BODY_BLOCK_TAGS
            for descendant in element.iter()
        ):
            continue
        itertext = getattr(element, "itertext", None)
        if callable(itertext):
            blocks.append("".join(itertext()))

    if blocks:
        return tuple(blocks)

    for child in body:
        itertext = getattr(child, "itertext", None)
        if callable(itertext):
            blocks.append("".join(itertext()))
    return tuple(blocks)


def _local_tag(element: Any) -> str:
    tag = getattr(element, "tag", "")
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def _decode_plain_text(content: bytes, charset: str | None) -> str:
    encoding = charset or "utf-8"
    return content.decode(encoding, errors="replace")


def _make_paragraphs(raw_blocks: Iterable[str]) -> tuple[Paragraph, ...]:
    texts: list[str] = []
    for raw_block in raw_blocks:
        normalized = unicodedata.normalize(
            "NFKC",
            raw_block.replace("\r\n", "\n").replace("\r", "\n"),
        )
        for segment in _BLANK_LINE_PATTERN.split(normalized):
            text = _WHITESPACE_PATTERN.sub(" ", segment).strip()
            if text:
                texts.append(text)
    return tuple(Paragraph(ordinal=index, text=text) for index, text in enumerate(texts))


def _normalize_inline(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize(
        "NFKC",
        value.replace("\r\n", "\n").replace("\r", "\n"),
    )
    return _WHITESPACE_PATTERN.sub(" ", normalized).strip()


def _failure(
    outcome: FetchOutcome,
    status: FetchStatus,
    reason_code: str,
) -> FetchOutcome:
    return replace(
        outcome,
        status=status,
        title_candidate=None,
        decoded_content=None,
        reason_code=reason_code,
    )
