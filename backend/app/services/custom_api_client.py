"""Safe, bounded HTTP client for testing user-configured API requests."""

from __future__ import annotations

import ipaddress
import json
import socket
from time import perf_counter
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx2 as httpx

from app.schemas.integrations import CustomIntegrationTestResult

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_MAX_RESPONSE_BYTES = 64_000
_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


def _assert_public_target(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public HTTP and HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials are not allowed inside the URL.")

    hostname = parsed.hostname.casefold().rstrip(".")
    if hostname == "localhost" or hostname.endswith(".local"):
        raise ValueError("Local and private network addresses are not allowed.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("The API host could not be resolved.") from exc

    if not addresses:
        raise ValueError("The API host could not be resolved.")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Local and private network addresses are not allowed.")


def build_request_url(base_url: str, endpoint_path: str) -> str:
    base = base_url.rstrip("/") + "/"
    endpoint = endpoint_path.lstrip("/")
    url = urljoin(base, endpoint)
    if urlsplit(url).hostname != urlsplit(base).hostname:
        raise ValueError("Endpoint path must remain on the configured API host.")
    return url


def execute_test_request(
    *,
    base_url: str,
    method: str,
    endpoint_path: str,
    query_params: dict[str, str],
    headers: dict[str, str],
    body: Any | None,
    auth_type: str,
    auth_header: str | None,
    secret: str | None,
) -> CustomIntegrationTestResult:
    started = perf_counter()
    try:
        normalized_method = method.upper()
        if normalized_method not in _ALLOWED_METHODS:
            raise ValueError("Unsupported HTTP method.")

        url = build_request_url(base_url, endpoint_path)
        _assert_public_target(url)
        request_headers = dict(headers)
        if auth_type == "bearer" and secret:
            request_headers[auth_header or "Authorization"] = f"Bearer {secret}"
        elif auth_type == "api_key" and secret:
            request_headers[auth_header or "X-API-Key"] = secret

        kwargs: dict[str, Any] = {
            "params": query_params,
            "headers": request_headers,
        }
        if body is not None:
            kwargs["json"] = body

        chunks: list[bytes] = []
        size = 0
        truncated = False
        with httpx.Client(timeout=_TIMEOUT, follow_redirects=False) as client:
            with client.stream(normalized_method, url, **kwargs) as response:
                for chunk in response.iter_bytes():
                    remaining = _MAX_RESPONSE_BYTES - size
                    if len(chunk) > remaining:
                        chunks.append(chunk[:remaining])
                        truncated = True
                        break
                    chunks.append(chunk)
                    size += len(chunk)

                content = b"".join(chunks)
                content_type = response.headers.get("content-type")
                text = content.decode(response.encoding or "utf-8", errors="replace")
                preview: Any = text
                if content_type and "json" in content_type.casefold():
                    try:
                        preview = json.loads(text)
                    except json.JSONDecodeError:
                        pass

                return CustomIntegrationTestResult(
                    ok=200 <= response.status_code < 400,
                    status_code=response.status_code,
                    duration_ms=round((perf_counter() - started) * 1000),
                    content_type=content_type,
                    body_preview=preview,
                    truncated=truncated,
                )
    except (ValueError, httpx.HTTPError) as exc:
        return CustomIntegrationTestResult(
            ok=False,
            duration_ms=round((perf_counter() - started) * 1000),
            error=str(exc),
        )
