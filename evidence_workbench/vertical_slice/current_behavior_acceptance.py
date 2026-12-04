"""Persist and report the current Task 19 vertical-slice behavior.

This module is a regression and diagnostic lane only. It does not claim formal
SSRF protection, worker isolation, bilingual retrieval quality, or complete
EvidencePackage acceptance.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import importlib
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import platform
import select
import socket
import sys
import threading
import time
from typing import Any, Callable
from unittest.mock import patch

import httpx

from .app import SliceApplication
from .httpx_fetch import HttpxFetchAdapter, HttpxFetchConfig
from .legacy_retrieval import ReadOnlyLegacyRetrievalWrapper
from .markdown import (
    SLICE_FORMAT_VERSION,
    VERIFICATION_NOTICE,
    render_markdown_slice,
)
from .models import (
    ExtractedDocument,
    FetchOutcome,
    FetchRequest,
    MarkdownSlice,
    Paragraph,
    RankedEvidence,
    SliceResearchInput,
    SourceDocument,
)
from .trafilatura_extraction import TrafilaturaExtractionAdapter


REPORT_SCHEMA_VERSION = "vertical-slice-current-behavior-report-v1"
REPORT_EXPERIMENT_NAME = "vertical_slice_current_behavior"
ABSOLUTE_DEADLINE_CASE = "absolute_deadline_loopback"
ABSOLUTE_DEADLINE_BUDGET_SECONDS = 0.75
ABSOLUTE_DEADLINE_TOLERANCE_SECONDS = 0.35
OUTER_JOIN_SECONDS = 2.0
SERVER_MAX_WAIT_SECONDS = 1.5
LOOPBACK_HOST = "127.0.0.1"
LOOPBACK_PORT = 80

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENTRY_PATH = Path(__file__).resolve()
_PRODUCTION_SOURCE_PATHS = (
    _ENTRY_PATH.with_name("httpx_fetch.py"),
    _ENTRY_PATH.with_name("trafilatura_extraction.py"),
    _ENTRY_PATH.with_name("legacy_retrieval.py"),
    _ENTRY_PATH.with_name("markdown.py"),
    _ENTRY_PATH.with_name("app.py"),
)


@dataclass(slots=True)
class CaseResult:
    """One recorded behavior observation."""

    name: str
    status: str
    assertion_or_reason: str
    elapsed_seconds: float
    absolute_deadline_budget_seconds: float | None = None
    timeout_deviation_seconds: float | None = None
    timeout_tolerance_seconds: float | None = None
    terminal_status: str | None = None
    terminal_reason: str | None = None
    timeout_exception_class: str | None = None
    real_socket_path_evidence: dict[str, Any] | None = None
    response_socket_released: bool | None = None
    response_socket_released_at_monotonic: float | None = None
    handler_server_thread_exited: bool | None = None
    client_thread_exited: bool | None = None
    outer_control_triggered: bool | None = None
    details: dict[str, Any] = field(default_factory=dict)


class _FixedClock:
    def __init__(self, value: float = 0.0) -> None:
        self.value = value

    def monotonic(self) -> float:
        return self.value


class _BytesStream(httpx.SyncByteStream):
    def __init__(self, content: bytes) -> None:
        self._content = content

    def __iter__(self):
        yield self._content


class _RecordingClientFactory:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> httpx.Client:
        self.calls.append(dict(kwargs))
        return httpx.Client(**kwargs)


class _LoopbackState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.release_handler = threading.Event()
        self.first_body_flushed = threading.Event()
        self.request_observed = False
        self.request_target: str | None = None
        self.first_body_flushed_at: float | None = None
        self.client_release_observed = False
        self.client_release_observed_at: float | None = None
        self.response_socket_released = False
        self.response_socket_released_at: float | None = None
        self.handler_exception_class: str | None = None

    def set_value(self, name: str, value: Any) -> None:
        with self.lock:
            setattr(self, name, value)


class _DeadlineHandler(importlib.import_module("http.server").BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        state: _LoopbackState = self.server.loopback_state  # type: ignore[attr-defined]
        state.set_value("request_observed", True)
        state.set_value("request_target", self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", "2")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(b"A")
            self.wfile.flush()
            flushed_at = time.monotonic()
            state.set_value("first_body_flushed_at", flushed_at)
            state.first_body_flushed.set()

            bounded_end = flushed_at + SERVER_MAX_WAIT_SECONDS
            while time.monotonic() < bounded_end:
                if state.release_handler.wait(0.01):
                    break
                readable, _, _ = select.select([self.connection], [], [], 0)
                if readable:
                    try:
                        if self.connection.recv(1, socket.MSG_PEEK) == b"":
                            state.set_value("client_release_observed", True)
                            state.set_value(
                                "client_release_observed_at",
                                time.monotonic(),
                            )
                            break
                    except OSError:
                        state.set_value("client_release_observed", True)
                        state.set_value(
                            "client_release_observed_at",
                            time.monotonic(),
                        )
                        break

            try:
                self.wfile.write(b"B")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        except Exception as exc:  # pragma: no cover - reported as diagnostic data
            state.set_value("handler_exception_class", type(exc).__name__)
        finally:
            self.close_connection = True

    def log_message(self, format: str, *args: Any) -> None:
        del format, args


class _TrackingHTTPServer(importlib.import_module("http.server").HTTPServer):
    allow_reuse_address = False

    def __init__(
        self,
        server_address: tuple[str, int],
        state: _LoopbackState,
    ) -> None:
        self.loopback_state = state
        super().__init__(server_address, _DeadlineHandler)

    def shutdown_request(self, request: socket.socket) -> None:
        try:
            super().shutdown_request(request)
        finally:
            self.loopback_state.set_value("response_socket_released", True)
            self.loopback_state.set_value(
                "response_socket_released_at",
                time.monotonic(),
            )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def _fetch_with_transport(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    config: HttpxFetchConfig | None = None,
    original_url: str = "http://example.test/start",
) -> tuple[FetchOutcome, list[httpx.Request], list[dict[str, Any]]]:
    requests: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client_factory = _RecordingClientFactory()
    adapter = HttpxFetchAdapter(
        clock=_FixedClock(),
        config=config,
        transport=httpx.MockTransport(recording_handler),
        client_factory=client_factory,
    )
    outcome = adapter.fetch(FetchRequest(original_url, 10.0))
    return outcome, requests, client_factory.calls


def _case_http_relative_redirect() -> dict[str, Any]:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "../article?x=1"})
        return httpx.Response(
            200,
            headers={"Content-Type": "text/plain; charset=UTF-8"},
            content=b"body",
        )

    outcome, requests, factory_calls = _fetch_with_transport(handler)
    assert outcome.status == "success", "relative redirect status changed"
    assert outcome.final_url == "http://example.test/article?x=1", (
        "relative redirect final URL changed"
    )
    assert outcome.redirect_chain == (
        "http://example.test/start",
        "http://example.test/article?x=1",
    ), "relative redirect chain changed"
    assert len(requests) == 2, "relative redirect call count changed"
    assert factory_calls[0]["trust_env"] is False, "trust_env changed"
    assert factory_calls[0]["follow_redirects"] is False, (
        "automatic redirect setting changed"
    )
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "request_count": len(requests),
        "redirect_chain": list(outcome.redirect_chain),
        "trust_env": factory_calls[0]["trust_env"],
        "follow_redirects": factory_calls[0]["follow_redirects"],
    }


def _case_http_illegal_redirect_scheme() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(302, headers={"Location": "ftp://example.test/file"})
    )
    assert outcome.status == "redirect_error", "illegal scheme status changed"
    assert outcome.reason_code == "redirect_url_rejected", (
        "illegal scheme reason changed"
    )
    assert len(requests) == 1, "illegal scheme should not issue another request"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "request_count": len(requests),
    }


def _case_http_redirect_limit() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(302, headers={"Location": "/again"}),
        config=HttpxFetchConfig(max_redirect_hops=1),
    )
    assert outcome.status == "redirect_error", "redirect limit status changed"
    assert outcome.reason_code == "too_many_redirects", (
        "redirect limit reason changed"
    )
    assert len(requests) == 2, "redirect limit request count changed"
    assert len(outcome.redirect_chain) == 2, "redirect chain length changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "request_count": len(requests),
        "redirect_chain_length": len(outcome.redirect_chain),
    }


def _case_http_transfer_limit_plus_one() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(
            200,
            headers={"Content-Type": "text/plain"},
            stream=_BytesStream(b"12345"),
        ),
        config=HttpxFetchConfig(
            max_transfer_bytes=4,
            max_decoded_bytes=100,
            read_chunk_bytes=5,
        ),
    )
    assert outcome.status == "transfer_too_large", "transfer limit status changed"
    assert outcome.reason_code == "transfer_limit_exceeded", (
        "transfer limit reason changed"
    )
    assert outcome.transfer_bytes == 5, "transfer limit+1 count changed"
    assert len(requests) == 1, "transfer limit call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "transfer_bytes": outcome.transfer_bytes,
        "request_count": len(requests),
    }


def _case_http_decoded_limit_plus_one() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(
            200,
            headers={"Content-Type": "text/plain"},
            stream=_BytesStream(b"12345"),
        ),
        config=HttpxFetchConfig(
            max_transfer_bytes=100,
            max_decoded_bytes=4,
            read_chunk_bytes=5,
        ),
    )
    assert outcome.status == "decoded_too_large", "decoded limit status changed"
    assert outcome.reason_code == "decoded_limit_exceeded", (
        "decoded limit reason changed"
    )
    assert outcome.decoded_bytes_count == 5, "decoded limit+1 count changed"
    assert len(requests) == 1, "decoded limit call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "decoded_bytes_count": outcome.decoded_bytes_count,
        "request_count": len(requests),
    }


def _case_http_non_2xx() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(
            503,
            headers={"Content-Type": "text/plain"},
            content=b"not recorded",
        )
    )
    assert outcome.status == "http_error", "non-2xx status mapping changed"
    assert outcome.reason_code == "http_status_not_success", (
        "non-2xx reason changed"
    )
    assert outcome.http_status == 503, "HTTP status recording changed"
    assert len(requests) == 1, "non-2xx call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "http_status": outcome.http_status,
        "request_count": len(requests),
    }


def _case_http_unsupported_media_type() -> dict[str, Any]:
    outcome, requests, _ = _fetch_with_transport(
        lambda request: httpx.Response(
            200,
            headers={"Content-Type": "application/json"},
            content=b"{}",
        )
    )
    assert outcome.status == "unsupported_content_type", (
        "unsupported media status changed"
    )
    assert outcome.reason_code == "unsupported_media_type", (
        "unsupported media reason changed"
    )
    assert len(requests) == 1, "unsupported media call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "request_count": len(requests),
    }


def _successful_html_outcome() -> FetchOutcome:
    return FetchOutcome(
        status="success",
        original_url="https://example.test/original",
        final_url="https://example.test/final",
        media_type="text/html",
        charset="utf-8",
        decoded_content=b"<html><body>content</body></html>",
        http_status=200,
        redirect_chain=("https://example.test/final",),
        transfer_bytes=33,
        decoded_bytes_count=33,
    )


def _case_extraction_empty_result() -> dict[str, Any]:
    adapter = TrafilaturaExtractionAdapter()
    with patch(
        "evidence_workbench.vertical_slice.trafilatura_extraction._extract_html",
        return_value=(None, ()),
    ) as extraction:
        outcome = adapter.extract(_successful_html_outcome())
    assert isinstance(outcome, FetchOutcome), "empty extraction result type changed"
    assert outcome.status == "empty_content", "empty extraction status changed"
    assert outcome.reason_code == "no_extractable_content", (
        "empty extraction reason changed"
    )
    assert extraction.call_count == 1, "empty extraction call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "extract_call_count": extraction.call_count,
    }


def _case_extraction_exception_mapping() -> dict[str, Any]:
    adapter = TrafilaturaExtractionAdapter()
    with patch(
        "evidence_workbench.vertical_slice.trafilatura_extraction._extract_html",
        side_effect=RuntimeError("diagnostic sentinel"),
    ) as extraction:
        outcome = adapter.extract(_successful_html_outcome())
    assert isinstance(outcome, FetchOutcome), "exception extraction result type changed"
    assert outcome.status == "empty_content", "exception extraction status changed"
    assert outcome.reason_code == "extraction_failed", (
        "exception extraction reason changed"
    )
    assert extraction.call_count == 1, "exception extraction call count changed"
    return {
        "status": outcome.status,
        "reason": outcome.reason_code,
        "extract_call_count": extraction.call_count,
    }


def _sample_source_and_paragraphs() -> tuple[SourceDocument, tuple[Paragraph, ...]]:
    source = SourceDocument(
        original_url="https://example.test/original",
        final_url="https://example.test/final",
        title="Source",
    )
    paragraphs = (
        Paragraph(ordinal=0, text="First"),
        Paragraph(ordinal=1, text="Second"),
        Paragraph(ordinal=2, text="Third"),
    )
    return source, paragraphs


def _case_legacy_empty_query_zero_call() -> dict[str, Any]:
    calls: list[tuple[object, str, list[dict[str, str]]]] = []

    def retrieve(
        agent: object,
        question: str,
        rows: list[dict[str, str]],
    ) -> list[int]:
        calls.append((agent, question, rows))
        return [0]

    source, paragraphs = _sample_source_and_paragraphs()
    result = ReadOnlyLegacyRetrievalWrapper(
        retrieve=retrieve,
        tokenize=lambda text: text.lower().split(),
    ).rank(
        " \t\r\n ",
        source,
        paragraphs,
    )
    assert result == (), "trimmed empty query result changed"
    assert len(calls) == 0, "trimmed empty query called legacy retrieval"
    return {"result_count": len(result), "legacy_call_count": len(calls)}


def _case_legacy_rank_mapping() -> dict[str, Any]:
    calls: list[dict[str, Any]] = []

    def retrieve(
        agent: object,
        question: str,
        rows: list[dict[str, str]],
    ) -> list[int]:
        calls.append(
            {
                "question": question,
                "row_count": len(rows),
                "embedding_disabled": getattr(agent, "_emb_failed"),
                "embedding_model": getattr(agent, "_emb_model"),
                "initial_cache": getattr(agent, "_retr_cache"),
            }
        )
        return [2, 0, 1]

    source, paragraphs = _sample_source_and_paragraphs()
    result = ReadOnlyLegacyRetrievalWrapper(
        retrieve=retrieve,
        tokenize=lambda text: text.lower().split(),
    ).rank(
        "third first second",
        source,
        paragraphs,
    )
    assert len(calls) == 1, "non-empty query legacy call count changed"
    assert [item.rank for item in result] == [1, 2, 3], "rank numbering changed"
    assert [item.paragraph.ordinal for item in result] == [2, 0, 1], (
        "legacy row-order mapping changed"
    )
    assert calls[0]["embedding_disabled"] is True, "embedding disable flag changed"
    assert calls[0]["embedding_model"] is None, "embedding model initial state changed"
    assert calls[0]["initial_cache"] is None, "retrieval cache initial state changed"
    return {
        "legacy_call_count": len(calls),
        "ranks": [item.rank for item in result],
        "paragraph_ordinals": [item.paragraph.ordinal for item in result],
        "fresh_agent_state": calls[0],
    }


def _case_legacy_no_lexical_overlap() -> dict[str, Any]:
    calls: list[str] = []

    def retrieve(
        agent: object,
        question: str,
        rows: list[dict[str, str]],
    ) -> list[int]:
        del agent, rows
        calls.append(question)
        return [0, 1, 2]

    source, paragraphs = _sample_source_and_paragraphs()
    result = ReadOnlyLegacyRetrievalWrapper(
        retrieve=retrieve,
        tokenize=lambda text: text.lower().split(),
    ).rank(
        "quantum photons",
        source,
        paragraphs,
    )
    assert result == (), "zero-overlap query returned evidence"
    assert calls == [], "zero-overlap query called legacy BM25 retrieval"
    return {"result_count": len(result), "legacy_call_count": len(calls)}


def _markdown_value() -> MarkdownSlice:
    source, paragraphs = _sample_source_and_paragraphs()
    return MarkdownSlice(
        format_version=SLICE_FORMAT_VERSION,
        research_question="Question?",
        generated_at_utc="2026-01-02T03:04:05.123456Z",
        items=(
            RankedEvidence(rank=2, source=source, paragraph=paragraphs[1]),
            RankedEvidence(rank=1, source=source, paragraph=paragraphs[0]),
        ),
        verification_notice=VERIFICATION_NOTICE,
    )


def _case_markdown_byte_identity() -> dict[str, Any]:
    expected = """# Candidate Evidence Slice

- Slice format version: `candidate-evidence-slice-v1`
- Generated at UTC: `2026-01-02T03:04:05.123456Z`

> **Candidate evidence — verify before use**

## Research Question

```text
Question?
```

## Rank 1

### Source title

```text
Source
```

### Original URL

```text
https://example.test/original
```

### Final URL

```text
https://example.test/final
```

- Paragraph ordinal: `0`

### Retrieval Hit

```text
First
```

## Rank 2

### Source title

```text
Source
```

### Original URL

```text
https://example.test/original
```

### Final URL

```text
https://example.test/final
```

- Paragraph ordinal: `1`

### Retrieval Hit

```text
Second
```
"""
    first = render_markdown_slice(_markdown_value()).encode("utf-8")
    second = render_markdown_slice(_markdown_value()).encode("utf-8")
    assert first == second, "same-input Markdown is not byte-identical"
    assert first == expected.encode("utf-8"), "Markdown bytes changed"
    assert first.find(b"## Rank 1") < first.find(b"## Rank 2"), (
        "Markdown rank sorting changed"
    )
    return {
        "byte_length": len(first),
        "sha256": hashlib.sha256(first).hexdigest(),
        "rank_order": [1, 2],
    }


class _SelectionFetchAdapter:
    def fetch(self, request: FetchRequest) -> FetchOutcome:
        return FetchOutcome(
            status="success",
            original_url=request.original_url,
            final_url="https://example.test/final",
            media_type="text/plain",
            charset="utf-8",
            decoded_content=b"First",
            http_status=200,
            redirect_chain=("https://example.test/final",),
            transfer_bytes=5,
            decoded_bytes_count=5,
        )


class _SelectionExtractionAdapter:
    def extract(self, outcome: FetchOutcome) -> ExtractedDocument:
        return ExtractedDocument(
            source=SourceDocument(
                original_url=outcome.original_url,
                final_url=outcome.final_url or "",
                title="Source",
            ),
            paragraphs=(Paragraph(ordinal=0, text="First"),),
        )


class _NoMatchRetrievalWrapper:
    def rank(
        self,
        question: str,
        source: SourceDocument,
        paragraphs: tuple[Paragraph, ...],
        *,
        limit: int = 10,
    ) -> tuple[RankedEvidence, ...]:
        del question, source, paragraphs, limit
        return ()


class _SelectionRetrievalWrapper:
    def rank(
        self,
        question: str,
        source: SourceDocument,
        paragraphs: tuple[Paragraph, ...],
        *,
        limit: int = 10,
    ) -> tuple[RankedEvidence, ...]:
        del question
        return (
            RankedEvidence(rank=1, source=source, paragraph=paragraphs[0]),
        )[:limit]


def _case_application_no_matches_view() -> dict[str, Any]:
    application = SliceApplication(
        _SelectionFetchAdapter(),
        _SelectionExtractionAdapter(),
        _NoMatchRetrievalWrapper(),
        monotonic=lambda: 100.0,
    )
    result = application.research(
        SliceResearchInput("quantum photons", "https://example.test/original")
    )
    assert result["ok"] is True, "no-match outcome should be a completed search"
    assert result["status"] == "no_matches", "no-match status changed"
    assert result["reason_code"] == "no_lexical_overlap", "no-match reason changed"
    assert result["evidence"] == [], "no-match outcome returned evidence"
    assert "snapshot_id" not in result, "no-match outcome created an export snapshot"
    return {
        "status": result["status"],
        "reason": result["reason_code"],
        "evidence_count": len(result["evidence"]),
    }


def _selection_application() -> tuple[SliceApplication, str]:
    application = SliceApplication(
        _SelectionFetchAdapter(),
        _SelectionExtractionAdapter(),
        _SelectionRetrievalWrapper(),
        monotonic=lambda: 100.0,
        utc_now=lambda: datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc),
    )
    result = application.research(
        SliceResearchInput("Question?", "https://example.test/original")
    )
    assert result["ok"] is True, "selection fixture research setup changed"
    return application, result["snapshot_id"]


def _case_markdown_empty_selection_rejected() -> dict[str, Any]:
    application, snapshot_id = _selection_application()
    try:
        application.render_selected_markdown(snapshot_id, ())
    except ValueError as exc:
        message = str(exc)
    else:
        raise AssertionError("empty selection was accepted")
    assert message == "Select at least one evidence paragraph.", (
        "empty-selection message changed"
    )
    return {"exception_class": "ValueError", "message": message}


def _case_markdown_unknown_rank_rejected() -> dict[str, Any]:
    application, snapshot_id = _selection_application()
    try:
        application.render_selected_markdown(snapshot_id, (99,))
    except ValueError as exc:
        message = str(exc)
    else:
        raise AssertionError("unknown rank was accepted")
    assert message == "The selection contains a rank outside the current result.", (
        "unknown-rank message changed"
    )
    return {"exception_class": "ValueError", "message": message}


def _environment_blocked_loopback_result(
    started_at: float,
    exc: OSError,
) -> dict[str, Any]:
    return {
        "_status": "environment_blocked",
        "_reason": "required 127.0.0.1:80 bind was unavailable; no fake transport fallback used",
        "absolute_deadline_budget_seconds": ABSOLUTE_DEADLINE_BUDGET_SECONDS,
        "timeout_tolerance_seconds": ABSOLUTE_DEADLINE_TOLERANCE_SECONDS,
        "outer_control_triggered": False,
        "real_socket_path_evidence": {
            "bind_authority": "127.0.0.1:80",
            "bind_attempted": True,
            "bind_succeeded": False,
            "port_occupancy_or_permission_precheck": {
                "result": "blocked",
                "exception_class": type(exc).__name__,
                "errno": exc.errno,
                "winerror": getattr(exc, "winerror", None),
            },
            "mock_transport_used": False,
            "public_network_used": False,
        },
        "details": {
            "started_at_monotonic": started_at,
            "ended_at_monotonic": time.monotonic(),
        },
    }


def _case_absolute_deadline_loopback() -> dict[str, Any]:
    state = _LoopbackState()
    bind_started_at = time.monotonic()
    try:
        server = _TrackingHTTPServer((LOOPBACK_HOST, LOOPBACK_PORT), state)
    except OSError as exc:
        return _environment_blocked_loopback_result(bind_started_at, exc)

    adapter = HttpxFetchAdapter()
    server.timeout = 0.75
    server_thread = threading.Thread(
        target=server.handle_request,
        name="task21-loopback-server",
        daemon=True,
    )
    client_result: dict[str, Any] = {}
    started_at = 0.0
    deadline = 0.0

    def run_client() -> None:
        client_started = time.monotonic()
        try:
            outcome = adapter.fetch(
                FetchRequest("http://127.0.0.1/", deadline)
            )
            client_result["outcome"] = outcome
        except Exception as exc:  # pragma: no cover - adapter normally maps exceptions
            client_result["exception_class"] = type(exc).__name__
        finally:
            client_result["client_started_at_monotonic"] = client_started
            client_result["client_ended_at_monotonic"] = time.monotonic()

    client_thread = threading.Thread(
        target=run_client,
        name="task21-loopback-client",
        daemon=True,
    )
    outer_control_triggered = False

    try:
        server_thread.start()
        started_at = time.monotonic()
        deadline = started_at + ABSOLUTE_DEADLINE_BUDGET_SECONDS
        client_thread.start()
        allowed_end = started_at + (
            ABSOLUTE_DEADLINE_BUDGET_SECONDS
            + ABSOLUTE_DEADLINE_TOLERANCE_SECONDS
        )
        client_thread.join(max(0.0, allowed_end - time.monotonic()))
        if client_thread.is_alive():
            outer_control_triggered = True
        state.release_handler.set()
        client_thread.join(OUTER_JOIN_SECONDS)
        server_thread.join(OUTER_JOIN_SECONDS)
    finally:
        state.release_handler.set()
        server.server_close()
        if client_thread.is_alive():
            client_thread.join(0.1)
        if server_thread.is_alive():
            server_thread.join(0.1)

    client_thread_exited = not client_thread.is_alive()
    server_thread_exited = not server_thread.is_alive()
    ended_at = client_result.get("client_ended_at_monotonic", time.monotonic())
    elapsed = ended_at - started_at
    deviation = elapsed - ABSOLUTE_DEADLINE_BUDGET_SECONDS
    outcome = client_result.get("outcome")
    terminal_status = outcome.status if isinstance(outcome, FetchOutcome) else None
    terminal_reason = outcome.reason_code if isinstance(outcome, FetchOutcome) else None
    exception_class = client_result.get("exception_class")

    cleanup_ok = (
        client_thread_exited
        and server_thread_exited
        and state.response_socket_released
    )
    socket_path_ok = (
        state.request_observed
        and state.request_target == "/"
        and state.first_body_flushed.is_set()
    )
    within_tolerance = deviation <= ABSOLUTE_DEADLINE_TOLERANCE_SECONDS

    if not cleanup_ok:
        status = "fail"
        reason = "bounded loopback cleanup did not release the socket and exit all threads"
    elif not socket_path_ok:
        status = "fail"
        reason = "the required real loopback request path was not observed"
    elif exception_class is not None:
        status = "fail"
        reason = "production adapter leaked an unexpected exception"
    elif outer_control_triggered or not within_tolerance:
        status = "expected_known_failure"
        reason = (
            "production adapter exceeded absolute deadline plus tolerance; "
            "outer control released the bounded server wait"
        )
    elif terminal_status != "timeout" or terminal_reason not in {
        "network_timeout",
        "deadline_exceeded",
    }:
        status = "fail"
        reason = "timely completion did not return the current timeout status/reason"
    else:
        status = "pass"
        reason = "real loopback fetch respected the absolute deadline within tolerance"

    return {
        "_status": status,
        "_reason": reason,
        "absolute_deadline_budget_seconds": ABSOLUTE_DEADLINE_BUDGET_SECONDS,
        "timeout_deviation_seconds": deviation,
        "timeout_tolerance_seconds": ABSOLUTE_DEADLINE_TOLERANCE_SECONDS,
        "terminal_status": terminal_status,
        "terminal_reason": terminal_reason,
        "timeout_exception_class": exception_class,
        "real_socket_path_evidence": {
            "bind_authority": "127.0.0.1:80",
            "bind_attempted": True,
            "bind_succeeded": True,
            "port_occupancy_or_permission_precheck": {"result": "available"},
            "production_adapter": "HttpxFetchAdapter",
            "httpx_transport": "default production transport",
            "httpcore_path_expected": True,
            "os_socket_path_expected": True,
            "mock_transport_used": False,
            "public_network_used": False,
            "request_observed_by_loopback_handler": state.request_observed,
            "request_target": state.request_target,
            "first_body_flushed": state.first_body_flushed.is_set(),
            "first_body_flushed_at_monotonic": state.first_body_flushed_at,
            "client_release_observed_before_server_release": (
                state.client_release_observed
            ),
            "client_release_observed_at_monotonic": (
                state.client_release_observed_at
            ),
        },
        "response_socket_released": state.response_socket_released,
        "response_socket_released_at_monotonic": (
            state.response_socket_released_at
        ),
        "handler_server_thread_exited": server_thread_exited,
        "client_thread_exited": client_thread_exited,
        "outer_control_triggered": outer_control_triggered,
        "details": {
            "configured_absolute_deadline_monotonic": deadline,
            "started_at_monotonic": started_at,
            "client_started_at_monotonic": client_result.get(
                "client_started_at_monotonic"
            ),
            "ended_at_monotonic": ended_at,
            "elapsed_seconds": elapsed,
            "server_max_wait_seconds": SERVER_MAX_WAIT_SECONDS,
            "outer_join_seconds": OUTER_JOIN_SECONDS,
            "handler_exception_class": state.handler_exception_class,
            "server_thread_daemon": server_thread.daemon,
            "client_thread_daemon": client_thread.daemon,
        },
    }


_CASES: tuple[tuple[str, Callable[[], dict[str, Any]]], ...] = (
    ("http_relative_redirect", _case_http_relative_redirect),
    ("http_illegal_redirect_scheme", _case_http_illegal_redirect_scheme),
    ("http_redirect_limit", _case_http_redirect_limit),
    ("http_transfer_limit_plus_one", _case_http_transfer_limit_plus_one),
    ("http_decoded_limit_plus_one", _case_http_decoded_limit_plus_one),
    ("http_non_2xx", _case_http_non_2xx),
    ("http_unsupported_media_type", _case_http_unsupported_media_type),
    ("extraction_empty_result", _case_extraction_empty_result),
    ("extraction_exception_mapping", _case_extraction_exception_mapping),
    ("legacy_empty_query_zero_call", _case_legacy_empty_query_zero_call),
    ("legacy_rank_mapping", _case_legacy_rank_mapping),
    ("legacy_no_lexical_overlap", _case_legacy_no_lexical_overlap),
    ("application_no_matches_view", _case_application_no_matches_view),
    ("markdown_byte_identity", _case_markdown_byte_identity),
    ("markdown_empty_selection_rejected", _case_markdown_empty_selection_rejected),
    ("markdown_unknown_rank_rejected", _case_markdown_unknown_rank_rejected),
    (ABSOLUTE_DEADLINE_CASE, _case_absolute_deadline_loopback),
)


def _execute_case(name: str, function: Callable[[], dict[str, Any]]) -> CaseResult:
    started_at = time.monotonic()
    try:
        observation = function()
        status = observation.pop("_status", "pass")
        reason = observation.pop("_reason", "all current-behavior assertions passed")
        details = observation.pop("details", {})
        result_fields = {
            "absolute_deadline_budget_seconds",
            "timeout_deviation_seconds",
            "timeout_tolerance_seconds",
            "terminal_status",
            "terminal_reason",
            "timeout_exception_class",
            "real_socket_path_evidence",
            "response_socket_released",
            "response_socket_released_at_monotonic",
            "handler_server_thread_exited",
            "client_thread_exited",
            "outer_control_triggered",
        }
        result_values = {
            key: observation.pop(key)
            for key in tuple(observation)
            if key in result_fields
        }
        elapsed = time.monotonic() - started_at
        if name == ABSOLUTE_DEADLINE_CASE:
            elapsed = details.get("elapsed_seconds", elapsed)
        return CaseResult(
            name=name,
            status=status,
            assertion_or_reason=reason,
            elapsed_seconds=elapsed,
            details={**details, **observation},
            **result_values,
        )
    except AssertionError as exc:
        return CaseResult(
            name=name,
            status="fail",
            assertion_or_reason=str(exc) or "assertion failed",
            elapsed_seconds=time.monotonic() - started_at,
        )
    except Exception as exc:  # fail closed without serializing exception messages
        return CaseResult(
            name=name,
            status="fail",
            assertion_or_reason=f"unexpected exception category: {type(exc).__name__}",
            elapsed_seconds=time.monotonic() - started_at,
        )


def _source_location(symbol_name: str, value: Any, version: str) -> dict[str, Any]:
    try:
        source_file = inspect.getsourcefile(value)
        lines, start = inspect.getsourcelines(value)
    except (OSError, TypeError):
        return {
            "symbol": symbol_name,
            "version": version,
            "location": "unavailable",
        }
    return {
        "symbol": symbol_name,
        "version": version,
        "file": str(Path(source_file).resolve()) if source_file else "unavailable",
        "line_start": start,
        "line_end": start + len(lines) - 1,
    }


def _deadline_source_review(case: CaseResult) -> dict[str, Any]:
    if case.status not in {"fail", "expected_known_failure"}:
        return {
            "status": "not_applicable",
            "reason": "absolute deadline loopback case did not fail",
            "no_fix_implemented": True,
        }

    locations: list[dict[str, Any]] = []
    from . import httpx_fetch

    locations.extend(
        (
            _source_location(
                "HttpxFetchAdapter.fetch",
                httpx_fetch.HttpxFetchAdapter.fetch,
                "workspace current source",
            ),
            _source_location(
                "HttpxFetchAdapter._read_body",
                httpx_fetch.HttpxFetchAdapter._read_body,
                "workspace current source",
            ),
            _source_location(
                "_set_httpx_read_timeout",
                httpx_fetch._set_httpx_read_timeout,
                "workspace current source",
            ),
        )
    )

    third_party_targets = (
        ("httpx._transports.default", "HTTPTransport", "handle_request", "httpx"),
        ("httpx._transports.default", "ResponseStream", "__iter__", "httpx"),
        ("httpcore._sync.http11", "HTTP11Connection", "_receive_event", "httpcore"),
        ("httpcore._backends.sync", "SyncStream", "read", "httpcore"),
    )
    evidence_gaps: list[str] = []
    for module_name, class_name, method_name, distribution in third_party_targets:
        try:
            module = importlib.import_module(module_name)
            value = getattr(getattr(module, class_name), method_name)
        except (ImportError, AttributeError):
            evidence_gaps.append(f"{module_name}.{class_name}.{method_name}")
            continue
        locations.append(
            _source_location(
                f"{module_name}.{class_name}.{method_name}",
                value,
                importlib.metadata.version(distribution),
            )
        )

    assessment = (
        "observed_not_bounded_by_same_absolute_deadline"
        if case.outer_control_triggered
        or (
            case.timeout_deviation_seconds is not None
            and case.timeout_tolerance_seconds is not None
            and case.timeout_deviation_seconds > case.timeout_tolerance_seconds
        )
        else "undetermined"
    )
    return {
        "status": "completed_read_only",
        "reviewed_locations": locations,
        "observed_facts": {
            "terminal_status": case.terminal_status,
            "terminal_reason": case.terminal_reason,
            "elapsed_seconds": case.elapsed_seconds,
            "absolute_deadline_budget_seconds": (
                case.absolute_deadline_budget_seconds
            ),
            "timeout_deviation_seconds": case.timeout_deviation_seconds,
            "timeout_tolerance_seconds": case.timeout_tolerance_seconds,
            "outer_control_triggered": case.outer_control_triggered,
        },
        "network_stream_absolute_deadline_assessment": assessment,
        "current_mechanism_comparison": {
            "vertical_slice": (
                "The adapter computes remaining time and mutates the HTTPX request "
                "read-timeout extension before advancing the response iterator. The "
                "loopback observation determines whether that chain actually enforced "
                "the same absolute deadline for the blocked socket read."
            ),
            "planned_formal_worker_watchdog": (
                "The design calls for an independently timed parent process to "
                "invalidate late results and perform bounded terminate, kill, join, "
                "and reap. Task 21 does not implement that watchdog."
            ),
        },
        "root_cause": "undetermined" if evidence_gaps else (
            "No causal claim beyond the listed source and loopback observation."
        ),
        "missing_evidence": evidence_gaps,
        "no_fix_implemented": True,
    }


def _dependency_versions() -> dict[str, str]:
    return {
        name: importlib.metadata.version(name)
        for name in ("httpx", "httpcore", "trafilatura")
    }


def _test_inventory() -> dict[str, Any]:
    return {
        "existing_test_directories_found": [],
        "existing_test_or_acceptance_files_found": [],
        "frameworks_detected": [],
        "repository_result_convention": "results/<experiment>_<YYYY-MM-DD>_results.json",
        "selected_approach": "ordinary Python module with standard-library assertions",
        "selection_reason": (
            "The repository had no existing test framework or acceptance entry; "
            "one module preserves current behavior without pytest, plugins, installs, "
            "or additional test infrastructure."
        ),
    }


def _summary(results: list[CaseResult]) -> dict[str, Any]:
    counts = {
        status: sum(result.status == status for result in results)
        for status in (
            "pass",
            "fail",
            "expected_known_failure",
            "environment_blocked",
        )
    }
    if counts["fail"]:
        conclusion = "regression_failure"
    elif counts["expected_known_failure"]:
        conclusion = "completed_with_expected_known_failure"
    elif counts["environment_blocked"]:
        conclusion = "completed_with_environment_block"
    else:
        conclusion = "pass"
    return {"counts": counts, "total": len(results), "overall_conclusion": conclusion}


def _build_run(
    selected_case: str | None,
    results: list[CaseResult],
    before_hashes: dict[str, str],
    after_hashes: dict[str, str],
) -> dict[str, Any]:
    command = "py -3.14 -m evidence_workbench.vertical_slice.current_behavior_acceptance"
    if selected_case is not None:
        command += f" --case {selected_case}"
    deadline_case = next(
        (result for result in results if result.name == ABSOLUTE_DEADLINE_CASE),
        None,
    )
    source_review = (
        _deadline_source_review(deadline_case)
        if deadline_case is not None
        else {
            "status": "not_run_in_filtered_execution",
            "no_fix_implemented": True,
        }
    )
    return {
        "utc_run_timestamp": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ"
        ),
        "exact_execution_command": command,
        "case_filter": selected_case,
        "runtime": {
            "python_patch_version": platform.python_version(),
            "platform": {
                "system": platform.system(),
                "release": platform.release(),
                "architecture": platform.machine(),
            },
            "dependencies": _dependency_versions(),
        },
        "test_entry": {
            "path": _relative(_ENTRY_PATH),
            "sha256": _sha256(_ENTRY_PATH),
        },
        "source_sha256": [
            {"path": _relative(path), "sha256": after_hashes[str(path)]}
            for path in _PRODUCTION_SOURCE_PATHS
        ],
        "test_inventory": _test_inventory(),
        "cases": [asdict(result) for result in results],
        "summary": _summary(results),
        "production_source_integrity": {
            "byte_identical_during_execution": before_hashes == after_hashes,
            "before": {
                _relative(Path(path)): digest for path, digest in before_hashes.items()
            },
            "after": {
                _relative(Path(path)): digest for path, digest in after_hashes.items()
            },
        },
        "deadline_source_review": source_review,
        "scope_notice": (
            "Task 21 current-behavior regression/diagnostic evidence only; not formal "
            "SSRF, worker, Chinese retrieval, or complete EvidencePackage acceptance."
        ),
    }


def _report_path() -> Path:
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return _REPO_ROOT / "results" / f"{REPORT_EXPERIMENT_NAME}_{date}_results.json"


def _persist_run(run: dict[str, Any]) -> tuple[Path, str]:
    path = _report_path()
    document: dict[str, Any]
    action: str
    if path.exists():
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("report_schema_version") != REPORT_SCHEMA_VERSION:
            raise RuntimeError("existing report uses a different schema; not overwritten")
        runs = document.get("runs")
        if not isinstance(runs, list):
            raise RuntimeError("existing report has no appendable runs list; not overwritten")
        runs.append(run)
        action = "appended without overwriting prior run evidence"
    else:
        document = {
            "report_schema_version": REPORT_SCHEMA_VERSION,
            "experiment_name": REPORT_EXPERIMENT_NAME,
            "copyable_commands": [
                "py -3.14 -m evidence_workbench.vertical_slice.current_behavior_acceptance",
                (
                    "py -3.14 -m evidence_workbench.vertical_slice."
                    "current_behavior_acceptance --case absolute_deadline_loopback"
                ),
            ],
            "runs": [run],
        }
        action = "created"
    path.write_text(
        json.dumps(
            document,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return path, action


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run and report Task 21 vertical-slice behavior diagnostics."
    )
    parser.add_argument(
        "--case",
        choices=(ABSOLUTE_DEADLINE_CASE,),
        help="Run only the real loopback absolute-deadline diagnostic.",
    )
    return parser.parse_args()


def main() -> None:
    arguments = _parse_arguments()
    before_hashes = {str(path): _sha256(path) for path in _PRODUCTION_SOURCE_PATHS}
    selected = (
        tuple(item for item in _CASES if item[0] == arguments.case)
        if arguments.case
        else _CASES
    )
    results = [_execute_case(name, function) for name, function in selected]
    after_hashes = {str(path): _sha256(path) for path in _PRODUCTION_SOURCE_PATHS}
    run = _build_run(arguments.case, results, before_hashes, after_hashes)
    report_path, action = _persist_run(run)

    for result in results:
        print(
            f"{result.name}: {result.status} "
            f"({result.assertion_or_reason}; elapsed={result.elapsed_seconds:.6f}s)"
        )
    print(f"Report {action}: {_relative(report_path)}")
    print(f"Overall conclusion: {run['summary']['overall_conclusion']}")
    if run["summary"]["counts"]["fail"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
