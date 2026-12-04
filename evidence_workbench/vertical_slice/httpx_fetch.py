"""HTTPX fetch adapter for the isolated single-URL vertical slice.

This adapter deliberately does not claim DNS all-address validation, fixed-socket
connections, or peer-IP pinning. Those controls belong to the formal worker and
FetchGuard work in Tasks 9, 10, and 17.3.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from email.message import Message
import ipaddress
import math
import time
from typing import Any
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import httpx

from .interfaces import MonotonicClock
from .models import FetchOutcome, FetchRequest, FetchStatus


USER_AGENT = "WhaleYing-Evidence-Workbench/vertical-slice-0.1 (+local research tool)"
_ALLOWED_MEDIA_TYPES = frozenset({"text/html", "text/plain"})


@dataclass(frozen=True, slots=True)
class HttpxFetchConfig:
    """Bounded settings for one vertical-slice fetch."""

    connect_timeout_seconds: float = 5.0
    max_transfer_bytes: int = 5 * 1024 * 1024
    max_decoded_bytes: int = 20 * 1024 * 1024
    max_redirect_hops: int = 5
    read_chunk_bytes: int = 64 * 1024

    def __post_init__(self) -> None:
        if not math.isfinite(self.connect_timeout_seconds) or self.connect_timeout_seconds <= 0:
            raise ValueError("connect_timeout_seconds must be finite and positive")
        for name in ("max_transfer_bytes", "max_decoded_bytes", "read_chunk_bytes"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if (
            isinstance(self.max_redirect_hops, bool)
            or not isinstance(self.max_redirect_hops, int)
            or not 0 <= self.max_redirect_hops <= 5
        ):
            raise ValueError("max_redirect_hops must be an integer from 0 through 5")


class SystemMonotonicClock:
    """Production monotonic clock using the Python standard library."""

    def monotonic(self) -> float:
        return time.monotonic()


class _URLRejected(ValueError):
    """Internal marker for a URL that cannot enter the HTTPX path."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


class HttpxFetchAdapter:
    """Fetch one HTTP(S) URL through a non-proxying, non-redirecting client.

    HTTPX performs HTTP, TLS, and Content-Encoding decoding. This adapter owns
    URL admission, redirect policy, deadline checks, and transfer/decoded limits.
    The caller supplies one absolute monotonic deadline in each ``FetchRequest``.
    """

    def __init__(
        self,
        *,
        clock: MonotonicClock | None = None,
        config: HttpxFetchConfig | None = None,
        transport: httpx.BaseTransport | None = None,
        client_factory: Callable[..., httpx.Client] = httpx.Client,
    ) -> None:
        self._clock = clock or SystemMonotonicClock()
        self._config = config or HttpxFetchConfig()
        self._transport = transport
        self._client_factory = client_factory

    def fetch(self, request: FetchRequest) -> FetchOutcome:
        """Return one allowlisted terminal outcome without leaking exception text."""

        if not math.isfinite(request.deadline_monotonic):
            return self._failure("fetch_error", request, reason_code="invalid_deadline")

        try:
            current_url = _normalize_url(request.original_url)
        except _URLRejected as exc:
            return self._failure("blocked", request, reason_code=exc.reason_code)

        redirect_chain = [current_url]
        client_arguments: dict[str, Any] = {
            "trust_env": False,
            "follow_redirects": False,
        }
        if self._transport is not None:
            client_arguments["transport"] = self._transport

        try:
            with self._client_factory(**client_arguments) as client:
                redirects_followed = 0
                while True:
                    remaining = self._remaining(request.deadline_monotonic)
                    if remaining <= 0:
                        return self._failure(
                            "timeout",
                            request,
                            final_url=current_url,
                            reason_code="deadline_exceeded",
                            redirect_chain=redirect_chain,
                        )

                    timeout = httpx.Timeout(
                        remaining,
                        connect=min(self._config.connect_timeout_seconds, remaining),
                    )
                    with client.stream(
                        "GET",
                        current_url,
                        headers={
                            "User-Agent": USER_AGENT,
                            "Accept": "text/html, text/plain;q=0.9",
                        },
                        timeout=timeout,
                    ) as response:
                        if self._remaining(request.deadline_monotonic) <= 0:
                            return self._failure(
                                "timeout",
                                request,
                                final_url=current_url,
                                reason_code="deadline_exceeded",
                                http_status=response.status_code,
                                redirect_chain=redirect_chain,
                            )

                        if 300 <= response.status_code <= 399:
                            location = response.headers.get("location")
                            if not location:
                                return self._failure(
                                    "redirect_error",
                                    request,
                                    final_url=current_url,
                                    reason_code="redirect_location_missing",
                                    http_status=response.status_code,
                                    redirect_chain=redirect_chain,
                                )
                            if redirects_followed >= self._config.max_redirect_hops:
                                return self._failure(
                                    "redirect_error",
                                    request,
                                    final_url=current_url,
                                    reason_code="too_many_redirects",
                                    http_status=response.status_code,
                                    redirect_chain=redirect_chain,
                                )
                            try:
                                next_url = _normalize_url(urljoin(current_url, location))
                            except _URLRejected:
                                return self._failure(
                                    "redirect_error",
                                    request,
                                    final_url=current_url,
                                    reason_code="redirect_url_rejected",
                                    http_status=response.status_code,
                                    redirect_chain=redirect_chain,
                                )
                            redirects_followed += 1
                            current_url = next_url
                            redirect_chain.append(current_url)
                            continue

                        if not 200 <= response.status_code <= 299:
                            return self._failure(
                                "http_error",
                                request,
                                final_url=current_url,
                                reason_code="http_status_not_success",
                                http_status=response.status_code,
                                redirect_chain=redirect_chain,
                            )

                        media_type, charset = _parse_content_type(
                            response.headers.get("content-type")
                        )
                        if media_type not in _ALLOWED_MEDIA_TYPES:
                            return self._failure(
                                "unsupported_content_type",
                                request,
                                final_url=current_url,
                                reason_code="unsupported_media_type",
                                http_status=response.status_code,
                                redirect_chain=redirect_chain,
                            )

                        body_result = self._read_body(
                            response,
                            request,
                            current_url=current_url,
                            redirect_chain=redirect_chain,
                        )
                        if isinstance(body_result, FetchOutcome):
                            return body_result
                        decoded_content, transfer_bytes, decoded_bytes_count = body_result
                        return FetchOutcome(
                            status="success",
                            original_url=request.original_url,
                            final_url=current_url,
                            media_type=media_type,
                            charset=charset,
                            decoded_content=decoded_content,
                            http_status=response.status_code,
                            redirect_chain=tuple(redirect_chain),
                            transfer_bytes=transfer_bytes,
                            decoded_bytes_count=decoded_bytes_count,
                        )
        except httpx.TimeoutException:
            return self._failure(
                "timeout",
                request,
                final_url=current_url,
                reason_code="network_timeout",
                redirect_chain=redirect_chain,
            )
        except httpx.DecodingError:
            return self._failure(
                "fetch_error",
                request,
                final_url=current_url,
                reason_code="content_decoding_failed",
                redirect_chain=redirect_chain,
            )
        except httpx.HTTPError:
            return self._failure(
                "fetch_error",
                request,
                final_url=current_url,
                reason_code="network_error",
                redirect_chain=redirect_chain,
            )
        except Exception:
            return self._failure(
                "fetch_error",
                request,
                final_url=current_url,
                reason_code="fetch_failed",
                redirect_chain=redirect_chain,
            )

    def _read_body(
        self,
        response: httpx.Response,
        request: FetchRequest,
        *,
        current_url: str,
        redirect_chain: list[str],
    ) -> tuple[bytes, int, int] | FetchOutcome:
        decoded = bytearray()
        decoded_count = 0
        iterator = response.iter_bytes(chunk_size=self._config.read_chunk_bytes)

        while True:
            remaining = self._remaining(request.deadline_monotonic)
            if remaining <= 0:
                return self._failure(
                    "timeout",
                    request,
                    final_url=current_url,
                    reason_code="deadline_exceeded",
                    http_status=response.status_code,
                    redirect_chain=redirect_chain,
                    transfer_bytes=response.num_bytes_downloaded,
                    decoded_bytes_count=decoded_count,
                )
            _set_httpx_read_timeout(response, remaining)

            try:
                chunk = next(iterator)
            except StopIteration:
                if self._remaining(request.deadline_monotonic) <= 0:
                    return self._failure(
                        "timeout",
                        request,
                        final_url=current_url,
                        reason_code="deadline_exceeded",
                        http_status=response.status_code,
                        redirect_chain=redirect_chain,
                        transfer_bytes=response.num_bytes_downloaded,
                        decoded_bytes_count=decoded_count,
                    )
                return bytes(decoded), response.num_bytes_downloaded, decoded_count

            transfer_bytes = response.num_bytes_downloaded
            if transfer_bytes > self._config.max_transfer_bytes:
                return self._failure(
                    "transfer_too_large",
                    request,
                    final_url=current_url,
                    reason_code="transfer_limit_exceeded",
                    http_status=response.status_code,
                    redirect_chain=redirect_chain,
                    transfer_bytes=min(transfer_bytes, self._config.max_transfer_bytes + 1),
                    decoded_bytes_count=decoded_count,
                )

            if self._remaining(request.deadline_monotonic) <= 0:
                return self._failure(
                    "timeout",
                    request,
                    final_url=current_url,
                    reason_code="deadline_exceeded",
                    http_status=response.status_code,
                    redirect_chain=redirect_chain,
                    transfer_bytes=transfer_bytes,
                    decoded_bytes_count=decoded_count,
                )

            next_decoded_count = decoded_count + len(chunk)
            if next_decoded_count > self._config.max_decoded_bytes:
                return self._failure(
                    "decoded_too_large",
                    request,
                    final_url=current_url,
                    reason_code="decoded_limit_exceeded",
                    http_status=response.status_code,
                    redirect_chain=redirect_chain,
                    transfer_bytes=transfer_bytes,
                    decoded_bytes_count=self._config.max_decoded_bytes + 1,
                )
            decoded.extend(chunk)
            decoded_count = next_decoded_count

    def _remaining(self, deadline_monotonic: float) -> float:
        return deadline_monotonic - self._clock.monotonic()

    @staticmethod
    def _failure(
        status: FetchStatus,
        request: FetchRequest,
        *,
        reason_code: str,
        final_url: str | None = None,
        http_status: int | None = None,
        redirect_chain: list[str] | tuple[str, ...] = (),
        transfer_bytes: int = 0,
        decoded_bytes_count: int = 0,
    ) -> FetchOutcome:
        return FetchOutcome(
            status=status,
            original_url=request.original_url,
            final_url=final_url,
            reason_code=reason_code,
            http_status=http_status,
            redirect_chain=tuple(redirect_chain),
            transfer_bytes=transfer_bytes,
            decoded_bytes_count=decoded_bytes_count,
        )


def _set_httpx_read_timeout(response: httpx.Response, remaining: float) -> None:
    """Tighten HTTPX's per-read timeout to the current outer budget."""

    timeout_extension = response.request.extensions.get("timeout")
    if isinstance(timeout_extension, dict):
        timeout_extension["read"] = remaining


def _parse_content_type(raw_value: str | None) -> tuple[str | None, str | None]:
    if raw_value is None:
        return None, None
    media_type = raw_value.partition(";")[0].strip().lower()
    if media_type.count("/") != 1 or any(character.isspace() for character in media_type):
        return None, None
    message = Message()
    message["content-type"] = raw_value
    charset = message.get_content_charset()
    return media_type, charset.lower() if charset is not None else None


def _normalize_url(raw_url: str) -> str:
    value = raw_url.strip()
    if not value or any(ord(character) <= 0x20 or ord(character) == 0x7F for character in value):
        raise _URLRejected("malformed_url")

    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise _URLRejected("malformed_url") from exc

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise _URLRejected("invalid_scheme")
    if not parsed.netloc:
        raise _URLRejected("missing_host")
    if parsed.username is not None or parsed.password is not None:
        raise _URLRejected("userinfo_not_allowed")
    if "\\" in parsed.netloc:
        raise _URLRejected("malformed_url")

    try:
        hostname = parsed.hostname
        explicit_port = parsed.port
    except ValueError as exc:
        raise _URLRejected("malformed_url") from exc
    if not hostname:
        raise _URLRejected("missing_host")
    if "%" in hostname:
        raise _URLRejected("malformed_url")

    default_port = 80 if scheme == "http" else 443
    if explicit_port is not None and explicit_port != default_port:
        raise _URLRejected("disallowed_port")

    normalized_host = _normalize_host(hostname)
    authority = f"[{normalized_host}]" if ":" in normalized_host else normalized_host
    path = parsed.path or "/"
    normalized = SplitResult(scheme, authority, path, parsed.query, "")
    return urlunsplit(normalized)


def _normalize_host(hostname: str) -> str:
    try:
        return str(ipaddress.ip_address(hostname))
    except ValueError:
        try:
            normalized = hostname.encode("idna").decode("ascii").lower()
        except UnicodeError as exc:
            raise _URLRejected("malformed_url") from exc
        if not normalized or len(normalized) > 253:
            raise _URLRejected("malformed_url")
        labels = normalized.rstrip(".").split(".")
        if any(
            not label
            or len(label) > 63
            or label.startswith("-")
            or label.endswith("-")
            for label in labels
        ):
            raise _URLRejected("malformed_url")
        return normalized
