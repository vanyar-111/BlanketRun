"""API Gateway HTTP API v2 Lambda handler and route dispatcher."""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Callable

from blanket_run.domain import BlanketRunError, NotFoundError
from blanket_run.handlers.http import (
    empty_response,
    error_response,
    extract_http_method_and_path,
    json_response,
    parse_json_body,
)
from blanket_run.repositories import (
    DEFAULT_LOCATIONS_TABLE,
    DEFAULT_PICKUPS_TABLE,
    LocationsRepository,
    PickupsRepository,
    get_dynamodb_resource,
)
from blanket_run.services import BlanketRunService

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

_SERVICE_INSTANCE: BlanketRunService | None = None

_LOCATION_NEEDS_RE = re.compile(r"^/locations/(?P<location_id>[^/]+)/needs$")
_LOCATION_DETAIL_RE = re.compile(r"^/locations/(?P<location_id>[^/]+)$")
_PICKUP_CLAIM_RE = re.compile(r"^/pickups/(?P<pickup_id>[^/]+)/claim$")
_PICKUP_STATUS_RE = re.compile(r"^/pickups/(?P<pickup_id>[^/]+)/status$")
_PICKUP_DETAIL_RE = re.compile(r"^/pickups/(?P<pickup_id>[^/]+)$")


def _get_default_service() -> BlanketRunService:
    """Lazily initialize and cache the DynamoDB-backed service across warm Lambda invocations."""
    global _SERVICE_INSTANCE
    if _SERVICE_INSTANCE is None:
        dynamodb = get_dynamodb_resource()
        locations_table = dynamodb.Table(
            os.getenv("LOCATIONS_TABLE_NAME", DEFAULT_LOCATIONS_TABLE)
        )
        pickups_table = dynamodb.Table(
            os.getenv("PICKUPS_TABLE_NAME", DEFAULT_PICKUPS_TABLE)
        )
        _SERVICE_INSTANCE = BlanketRunService(
            LocationsRepository(locations_table),
            PickupsRepository(pickups_table),
        )
    return _SERVICE_INSTANCE


def build_handler(
    service: BlanketRunService | None = None,
) -> Callable[[dict[str, Any], Any], dict[str, Any]]:
    """Create an AWS Lambda handler bound to a specific service instance (for testing/local dev)."""

    def handle(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
        del context
        active_service = service or _get_default_service()
        method, path = extract_http_method_and_path(event)
        query = event.get("queryStringParameters") or {}

        if method == "OPTIONS":
            return empty_response(204)

        try:
            if method == "GET" and path == "/health":
                return json_response(200, {"status": "ok", "service": "blanket-run"})

            if method == "POST" and path == "/locations":
                location = active_service.register_location(parse_json_body(event))
                return json_response(201, {"location": location.to_dict()})

            if method == "GET" and path == "/locations":
                locations = active_service.list_locations(query.get("type"))
                return json_response(
                    200, {"locations": [loc.to_dict() for loc in locations]}
                )

            if method == "PATCH" and (match := _LOCATION_NEEDS_RE.match(path)):
                location = active_service.update_shelter_needs(
                    match.group("location_id"),
                    parse_json_body(event),
                )
                return json_response(200, {"location": location.to_dict()})

            if method == "GET" and (match := _LOCATION_DETAIL_RE.match(path)):
                location = active_service.get_location(match.group("location_id"))
                return json_response(200, {"location": location.to_dict()})

            if method == "POST" and path == "/pickups":
                pickup = active_service.create_pickup(parse_json_body(event))
                return json_response(201, {"pickup": pickup.to_dict()})

            if method == "GET" and path == "/pickups":
                pickups = active_service.list_pickups(
                    status=query.get("status"),
                    volunteer_id=query.get("volunteer_id"),
                    centre_id=query.get("centre_id"),
                    shelter_id=query.get("shelter_id"),
                )
                return json_response(
                    200, {"pickups": [pk.to_dict() for pk in pickups]}
                )

            if method == "POST" and (match := _PICKUP_CLAIM_RE.match(path)):
                pickup = active_service.claim_pickup(
                    match.group("pickup_id"),
                    parse_json_body(event),
                )
                return json_response(200, {"pickup": pickup.to_dict()})

            if method == "POST" and (match := _PICKUP_STATUS_RE.match(path)):
                pickup = active_service.update_pickup_status(
                    match.group("pickup_id"),
                    parse_json_body(event),
                )
                return json_response(200, {"pickup": pickup.to_dict()})

            if method == "GET" and (match := _PICKUP_DETAIL_RE.match(path)):
                pickup = active_service.get_pickup(match.group("pickup_id"))
                return json_response(200, {"pickup": pickup.to_dict()})

            raise NotFoundError(f"Route '{method} {path}' not found.")

        except BlanketRunError as exc:
            return error_response(exc)
        except Exception:
            logger.exception("Unhandled error processing %s %s", method, path)
            return json_response(
                500,
                {
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "An unexpected server error occurred.",
                    }
                },
            )

    return handle


lambda_handler = build_handler()
