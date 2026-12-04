"""Loopback-only Web handler for the isolated single-URL vertical slice.

This module connects the existing fetch, extraction, and legacy retrieval adapters.
It is intentionally smaller than the formal M0 application and does not claim
fixed-IP SSRF protection, bilingual retrieval quality, or complete provenance.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
from pathlib import Path
import secrets
import time
from typing import Any

from .interfaces import ExtractionAdapter, FetchAdapter, LegacyRetrievalWrapper
from .markdown import (
    SLICE_FORMAT_VERSION,
    VERIFICATION_NOTICE,
    format_utc_timestamp,
    render_markdown_slice,
)
from .models import (
    ExtractedDocument,
    FetchOutcome,
    FetchRequest,
    MarkdownSlice,
    RankedEvidence,
    SliceResearchInput,
)


LISTEN_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
TOTAL_DEADLINE_SECONDS = 20.0
MAX_REQUEST_BYTES = 16 * 1024
MAX_QUESTION_CHARACTERS = 2_000
MAX_URL_CHARACTERS = 8_192
MAX_EVIDENCE_ITEMS = 10

_STATIC_ROOT = Path(__file__).with_name("static")
_STATIC_FILES = {
    "/": (_STATIC_ROOT / "index.html", "text/html; charset=utf-8"),
    "/styles.css": (_STATIC_ROOT / "styles.css", "text/css; charset=utf-8"),
    "/app.js": (_STATIC_ROOT / "app.js", "text/javascript; charset=utf-8"),
}
_STATUS_MESSAGES = {
    "success": "The source was fetched and extracted successfully.",
    "no_matches": "No extracted paragraph shares searchable terms with the question.",
    "blocked": "The URL did not pass this prototype's admission checks.",
    "timeout": "The fetch exceeded the total time budget.",
    "redirect_error": "The redirect chain was invalid or exceeded the hop limit.",
    "http_error": "The source returned a non-success HTTP status.",
    "unsupported_content_type": "The source is not supported HTML or plain text.",
    "transfer_too_large": "The network response exceeded the transfer limit.",
    "decoded_too_large": "The decoded response exceeded the content limit.",
    "empty_content": "No searchable paragraphs could be extracted from the source.",
    "fetch_error": "The fetch, extraction, or retrieval pipeline could not complete.",
}
_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SliceApplication:
    """Run the one-question, one-URL adapter pipeline synchronously."""

    def __init__(
        self,
        fetch_adapter: FetchAdapter,
        extraction_adapter: ExtractionAdapter,
        retrieval_wrapper: LegacyRetrievalWrapper,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        utc_now: Callable[[], datetime] = _utc_now,
        total_deadline_seconds: float = TOTAL_DEADLINE_SECONDS,
    ) -> None:
        if (
            not math.isfinite(total_deadline_seconds)
            or total_deadline_seconds <= 0
            or total_deadline_seconds > TOTAL_DEADLINE_SECONDS
        ):
            raise ValueError("total_deadline_seconds must be in (0, 20]")
        self._fetch_adapter = fetch_adapter
        self._extraction_adapter = extraction_adapter
        self._retrieval_wrapper = retrieval_wrapper
        self._monotonic = monotonic
        self._utc_now = utc_now
        self._total_deadline_seconds = total_deadline_seconds
        self._markdown_snapshot: tuple[
            str,
            str,
            tuple[RankedEvidence, ...],
        ] | None = None

    def research(self, research_input: SliceResearchInput) -> dict[str, Any]:
        """Validate input and return a browser-safe pipeline result."""

        self._markdown_snapshot = None
        question = research_input.question.strip()
        submitted_url = research_input.submitted_url.strip()
        validation_errors: dict[str, str] = {}
        if not question:
            validation_errors["question"] = "The research question is required."
        elif len(question) > MAX_QUESTION_CHARACTERS:
            validation_errors["question"] = "The research question cannot exceed 2,000 characters."
        if not submitted_url:
            validation_errors["submitted_url"] = "The source URL is required."
        elif len(submitted_url) > MAX_URL_CHARACTERS:
            validation_errors["submitted_url"] = "The source URL cannot exceed 8,192 characters."
        if validation_errors:
            return {
                "ok": False,
                "status": "validation_error",
                "status_message": "Correct the input and try again.",
                "validation_errors": validation_errors,
                "evidence": [],
            }

        request = FetchRequest(
            original_url=submitted_url,
            deadline_monotonic=self._monotonic() + self._total_deadline_seconds,
        )
        try:
            fetch_outcome = self._fetch_adapter.fetch(request)
            extracted = self._extraction_adapter.extract(fetch_outcome)
            if isinstance(extracted, FetchOutcome):
                return _failure_view(extracted)

            ranked = self._retrieval_wrapper.rank(
                question,
                extracted.source,
                extracted.paragraphs,
                limit=MAX_EVIDENCE_ITEMS,
            )
        except Exception:
            return _fixed_failure_view("fetch_error", "pipeline_failed")

        if not ranked:
            return _no_matches_view(extracted)

        snapshot_id = secrets.token_urlsafe(24)
        ranked_items = tuple(ranked[:MAX_EVIDENCE_ITEMS])
        self._markdown_snapshot = (snapshot_id, question, ranked_items)
        result = _success_view(extracted, ranked_items)
        result["snapshot_id"] = snapshot_id
        return result

    def render_selected_markdown(
        self,
        snapshot_id: str,
        selected_ranks: tuple[int, ...],
    ) -> dict[str, str]:
        """Render selected ranks from the latest immutable browser result."""

        snapshot = self._markdown_snapshot
        if snapshot is None or not secrets.compare_digest(snapshot_id, snapshot[0]):
            raise ValueError("The retrieval result has expired. Run the research step again.")
        if not selected_ranks:
            raise ValueError("Select at least one evidence paragraph.")
        if any(isinstance(rank, bool) or not isinstance(rank, int) for rank in selected_ranks):
            raise ValueError("The selection contains an invalid rank.")
        if len(set(selected_ranks)) != len(selected_ranks):
            raise ValueError("The same rank cannot be selected more than once.")

        items_by_rank = {item.rank: item for item in snapshot[2]}
        try:
            selected_items = tuple(items_by_rank[rank] for rank in selected_ranks)
        except KeyError as exc:
            raise ValueError("The selection contains a rank outside the current result.") from exc

        generated_at_utc = format_utc_timestamp(self._utc_now())
        markdown = render_markdown_slice(
            MarkdownSlice(
                format_version=SLICE_FORMAT_VERSION,
                research_question=snapshot[1],
                generated_at_utc=generated_at_utc,
                items=selected_items,
                verification_notice=VERIFICATION_NOTICE,
            )
        )
        return {
            "markdown": markdown,
            "format_version": SLICE_FORMAT_VERSION,
            "generated_at_utc": generated_at_utc,
        }


def _success_view(
    document: ExtractedDocument,
    ranked: tuple[Any, ...],
) -> dict[str, Any]:
    return {
        "ok": True,
        "status": "success",
        "status_message": _STATUS_MESSAGES["success"],
        "paragraph_count": len(document.paragraphs),
        "final_url": document.source.final_url,
        "evidence": [
            {
                "rank": item.rank,
                "paragraph_ordinal": item.paragraph.ordinal,
                "paragraph_text": item.paragraph.text,
                "source_title": item.source.title,
                "original_url": item.source.original_url,
                "final_url": item.source.final_url,
            }
            for item in ranked[:MAX_EVIDENCE_ITEMS]
        ],
    }


def _no_matches_view(document: ExtractedDocument) -> dict[str, Any]:
    return {
        "ok": True,
        "status": "no_matches",
        "status_message": _STATUS_MESSAGES["no_matches"],
        "reason_code": "no_lexical_overlap",
        "paragraph_count": len(document.paragraphs),
        "final_url": document.source.final_url,
        "evidence": [],
    }


def _failure_view(outcome: FetchOutcome) -> dict[str, Any]:
    return {
        "ok": False,
        "status": outcome.status,
        "status_message": _STATUS_MESSAGES.get(
            outcome.status,
            _STATUS_MESSAGES["fetch_error"],
        ),
        "reason_code": outcome.reason_code,
        "http_status": outcome.http_status,
        "evidence": [],
    }


def _fixed_failure_view(status: str, reason_code: str) -> dict[str, Any]:
    return {
        "ok": False,
        "status": status,
        "status_message": _STATUS_MESSAGES[status],
        "reason_code": reason_code,
        "http_status": None,
        "evidence": [],
    }


def create_server(
    port: int,
    application: SliceApplication | None = None,
) -> HTTPServer:
    """Create a server bound only to IPv4 loopback."""

    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65_535:
        raise ValueError("port must be an integer from 0 through 65535")
    app = application or _build_default_application()
    server = HTTPServer((LISTEN_HOST, port), _handler_for(app))
    expected_host = f"{LISTEN_HOST}:{server.server_port}"
    server.RequestHandlerClass.expected_host = expected_host
    server.RequestHandlerClass.expected_origin = f"http://{expected_host}"
    return server


def _build_default_application() -> SliceApplication:
    from .httpx_fetch import HttpxFetchAdapter
    from .legacy_retrieval import ReadOnlyLegacyRetrievalWrapper
    from .trafilatura_extraction import TrafilaturaExtractionAdapter

    return SliceApplication(
        HttpxFetchAdapter(),
        TrafilaturaExtractionAdapter(),
        ReadOnlyLegacyRetrievalWrapper(),
    )


def _handler_for(application: SliceApplication) -> type[BaseHTTPRequestHandler]:
    class SliceRequestHandler(BaseHTTPRequestHandler):
        server_version = "WhaleYingSlice/0.1"
        sys_version = ""
        expected_host = ""
        expected_origin = ""

        def do_GET(self) -> None:
            if not self._host_is_valid():
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_host"})
                return
            static_file = _STATIC_FILES.get(self.path)
            if static_file is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return
            path, content_type = static_file
            try:
                body = path.read_bytes()
            except OSError:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "static_file_unavailable"},
                )
                return
            self._send_bytes(HTTPStatus.OK, body, content_type)

        def do_POST(self) -> None:
            if not self._host_is_valid():
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_host"})
                return
            if self.path not in {"/api/research", "/api/markdown"}:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return
            if self.headers.get("Origin") != self.expected_origin:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "invalid_origin"})
                return
            media_type = self.headers.get("Content-Type", "").partition(";")[0].strip().lower()
            if media_type != "application/json":
                self._send_json(
                    HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                    {"error": "application_json_required"},
                )
                return
            try:
                content_length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
                return
            if not 0 < content_length <= MAX_REQUEST_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": "request_too_large"},
                )
                return
            try:
                payload = json.loads(self.rfile.read(content_length))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
                return
            if not isinstance(payload, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "json_object_required"})
                return

            if self.path == "/api/research":
                self._handle_research(payload)
            else:
                self._handle_markdown(payload)

        def _handle_research(self, payload: dict[str, Any]) -> None:
            question = payload.get("question")
            submitted_url = payload.get("submitted_url")
            if not isinstance(question, str) or not isinstance(submitted_url, str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_input_types"})
                return
            result = application.research(SliceResearchInput(question, submitted_url))
            self._send_json(HTTPStatus.OK, result)

        def _handle_markdown(self, payload: dict[str, Any]) -> None:
            snapshot_id = payload.get("snapshot_id")
            selected_ranks = payload.get("selected_ranks")
            if not isinstance(snapshot_id, str) or not isinstance(selected_ranks, list):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_input_types"})
                return
            try:
                result = application.render_selected_markdown(
                    snapshot_id,
                    tuple(selected_ranks),
                )
            except ValueError as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "invalid_selection", "message": str(exc)},
                )
                return
            self._send_json(HTTPStatus.OK, result)

        def do_PUT(self) -> None:
            self._method_not_allowed()

        def do_PATCH(self) -> None:
            self._method_not_allowed()

        def do_DELETE(self) -> None:
            self._method_not_allowed()

        def _method_not_allowed(self) -> None:
            self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
            self.send_header("Allow", "GET, POST")
            self._send_common_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _host_is_valid(self) -> bool:
            return self.headers.get("Host") == self.expected_host

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            self._send_bytes(status, body, "application/json; charset=utf-8")

        def _send_bytes(
            self,
            status: HTTPStatus,
            body: bytes,
            content_type: str,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self._send_common_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_common_headers(self) -> None:
            for name, value in _SECURITY_HEADERS.items():
                self.send_header(name, value)

    return SliceRequestHandler


def _parse_port(raw_value: str) -> int:
    try:
        port = int(raw_value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65_535:
        raise argparse.ArgumentTypeError("port must be from 1 through 65535")
    return port


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the loopback-only WhaleYing candidate-evidence slice.",
    )
    parser.add_argument("--port", type=_parse_port, default=DEFAULT_PORT)
    arguments = parser.parse_args()
    server = create_server(arguments.port)
    url = f"http://{LISTEN_HOST}:{server.server_port}"
    print(f"Candidate-evidence slice listening at {url}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
