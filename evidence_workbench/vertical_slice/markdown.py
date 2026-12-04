"""Deterministic Markdown rendering for the isolated candidate-evidence slice."""

from __future__ import annotations

from datetime import datetime, timezone
import re

from .models import MarkdownSlice, RankedEvidence


SLICE_FORMAT_VERSION = "candidate-evidence-slice-v1"
VERIFICATION_NOTICE = "Candidate evidence — verify before use"
_UTC_TIMESTAMP = re.compile(r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z")


def format_utc_timestamp(value: datetime) -> str:
    """Return one exact microsecond UTC timestamp for slice output."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("generation time must be timezone-aware")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def render_markdown_slice(value: MarkdownSlice) -> str:
    """Render selected ranked paragraphs as byte-stable slice Markdown."""

    if value.format_version != SLICE_FORMAT_VERSION:
        raise ValueError("unsupported slice format version")
    if not value.research_question.strip():
        raise ValueError("research question must not be empty")
    _validate_timestamp(value.generated_at_utc)
    if value.verification_notice != VERIFICATION_NOTICE:
        raise ValueError("verification notice must use the slice declaration")
    if not value.items:
        raise ValueError("at least one ranked paragraph must be selected")

    ordered_items = tuple(sorted(value.items, key=lambda item: item.rank))
    ranks = tuple(item.rank for item in ordered_items)
    if any(isinstance(rank, bool) or rank < 1 for rank in ranks):
        raise ValueError("evidence ranks must be positive integers")
    if len(set(ranks)) != len(ranks):
        raise ValueError("evidence ranks must be unique")

    lines = [
        "# Candidate Evidence Slice",
        "",
        f"- Slice format version: `{SLICE_FORMAT_VERSION}`",
        f"- Generated at UTC: `{value.generated_at_utc}`",
        "",
        f"> **{VERIFICATION_NOTICE}**",
        "",
        "## Research Question",
        "",
        _text_block(value.research_question),
    ]
    for item in ordered_items:
        lines.extend(_render_item(item))
    return "\n".join(lines) + "\n"


def _render_item(item: RankedEvidence) -> list[str]:
    return [
        "",
        f"## Rank {item.rank}",
        "",
        "### Source title",
        "",
        _text_block(item.source.title),
        "",
        "### Original URL",
        "",
        _text_block(item.source.original_url),
        "",
        "### Final URL",
        "",
        _text_block(item.source.final_url),
        "",
        f"- Paragraph ordinal: `{item.paragraph.ordinal}`",
        "",
        "### Retrieval Hit",
        "",
        _text_block(item.paragraph.text),
    ]


def _text_block(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    longest_run = max((len(match.group(0)) for match in re.finditer(r"`+", normalized)), default=0)
    fence = "`" * max(3, longest_run + 1)
    return f"{fence}text\n{normalized}\n{fence}"


def _validate_timestamp(value: str) -> None:
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise ValueError("generated_at_utc must use exact UTC microsecond format")
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError as exc:
        raise ValueError("generated_at_utc must be a valid calendar timestamp") from exc
