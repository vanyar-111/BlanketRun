"""HTTP event parsing, CORS headers, and error-to-response helpers for API Gateway v2."""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from blanket_run.domain import BlanketRunError, ValidationError


def cors_headers() -> dict[str, str]:
    """Return CORS headers configured via ALLOWED_ORIGIN env var (defaults to '*')."""
    origin = os.getenv("ALLOWED_ORIGIN", "*")
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type,Authorization",
    }


def json_response(status_code: int, payload: Any) -> dict[str, Any]:
    """Build an API Gateway HTTP API v2 JSON response."""
    return {
        "statusCode": status_code,
        "headers": cors_headers(),
        "body": json.dumps(payload),
    }


def empty_response(status_code: int = 204) -> dict[str, Any]:
    """Build an empty API Gateway HTTP API v2 response (e.g. OPTIONS preflight)."""
    return {
        "statusCode": status_code,
        "headers": cors_headers(),
        "body": "",
    }


def error_response(exc: BlanketRunError) -> dict[str, Any]:
    """Convert a domain exception into a structured JSON error response."""
    return json_response(
        exc.http_status,
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
            }
        },
    )


def parse_json_body(event: dict[str, Any]) -> Any:
    """Decode and parse an API Gateway request body into Python objects."""
    raw_body = event.get("body")
    if raw_body is None or raw_body == "":
        raise ValidationError("Request body is required and must be JSON.")

    if event.get("isBase64Encoded"):
        try:
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        except Exception as exc:
            raise ValidationError("Request body is not valid base64 UTF-8.") from exc

    if isinstance(raw_body, (dict, list)):
        return raw_body

    try:
        return json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValidationError("Request body must be valid JSON.") from exc


def extract_http_method_and_path(event: dict[str, Any]) -> tuple[str, str]:
    """Extract uppercase HTTP method and normalized path from API Gateway v2 or v1 events."""
    request_context = event.get("requestContext") or {}
    http_info = request_context.get("http") or {}

    method = (http_info.get("method") or event.get("httpMethod") or "GET").upper()
    raw_path = event.get("rawPath") or event.get("path") or "/"
    normalized_path = "/" + raw_path.strip("/") if raw_path.strip("/") else "/"
    return method, normalized_path
