"""End-to-end API Gateway HTTP API v2 Lambda handler tests."""

from __future__ import annotations

import base64
import json
from typing import Any

import boto3
from moto import mock_aws
import pytest

from blanket_run.handlers import build_handler
from blanket_run.repositories import (
    LocationsRepository,
    PickupsRepository,
    create_tables,
)
from blanket_run.services import BlanketRunService


def _make_event(
    method: str,
    path: str,
    *,
    body: Any = None,
    query: dict[str, str] | None = None,
    base64_encode: bool = False,
) -> dict[str, Any]:
    encoded_body = None
    if body is not None:
        raw = body if isinstance(body, str) else json.dumps(body)
        if base64_encode:
            encoded_body = base64.b64encode(raw.encode("utf-8")).decode("utf-8")
        else:
            encoded_body = raw

    return {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "queryStringParameters": query,
        "body": encoded_body,
        "isBase64Encoded": base64_encode,
    }


def _parse_response(resp: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    body = json.loads(resp["body"]) if resp.get("body") else {}
    return resp["statusCode"], body


@pytest.fixture()
def api_handler():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        locations_table, pickups_table = create_tables(dynamodb)
        service = BlanketRunService(
            LocationsRepository(locations_table),
            PickupsRepository(pickups_table),
        )
        yield build_handler(service)


def test_health_options_and_bad_requests(api_handler) -> None:
    status, body = _parse_response(api_handler(_make_event("GET", "/health")))
    assert status == 200
    assert body["status"] == "ok"

    preflight = api_handler(_make_event("OPTIONS", "/pickups"))
    assert preflight["statusCode"] == 204
    assert preflight["headers"]["Access-Control-Allow-Origin"] == "*"

    status, body = _parse_response(
        api_handler(_make_event("POST", "/locations", body="{invalid-json"))
    )
    assert status == 400
    assert body["error"]["code"] == "VALIDATION_ERROR"

    status, body = _parse_response(api_handler(_make_event("GET", "/unknown/route")))
    assert status == 404
    assert body["error"]["code"] == "NOT_FOUND"


def test_end_to_end_coordination_and_double_claim_conflict(api_handler) -> None:
    # 1. Register a collection centre (using base64 body to verify decoding)
    status, centre_resp = _parse_response(
        api_handler(
            _make_event(
                "POST",
                "/locations",
                body={
                    "location_type": "CENTRE",
                    "name": "South Gym Dropoff",
                    "area": "Southside",
                    "address": "77 Park Ave",
                    "contact_phone": "555-3333",
                },
                base64_encode=True,
            )
        )
    )
    assert status == 201
    centre_id = centre_resp["location"]["location_id"]

    # 2. Register a shelter and update needs
    status, shelter_resp = _parse_response(
        api_handler(
            _make_event(
                "POST",
                "/locations",
                body={
                    "location_type": "SHELTER",
                    "name": "Winter Haven",
                    "area": "Downtown",
                    "address": "99 Main St",
                    "contact_phone": "555-4444",
                },
            )
        )
    )
    assert status == 201
    shelter_id = shelter_resp["location"]["location_id"]

    status, needs_resp = _parse_response(
        api_handler(
            _make_event(
                "PATCH",
                f"/locations/{shelter_id}/needs",
                body={"needed_items": {"blankets": 50}, "urgency": "HIGH"},
            )
        )
    )
    assert status == 200
    assert needs_resp["location"]["urgency"] == "HIGH"

    # 3. Centre publishes a donation pickup
    status, pickup_resp = _parse_response(
        api_handler(
            _make_event(
                "POST",
                "/pickups",
                body={
                    "centre_id": centre_id,
                    "shelter_id": shelter_id,
                    "items": {"blankets": 25, "coats": 10},
                    "notes": "Ready at dock 2",
                },
            )
        )
    )
    assert status == 201
    pickup_id = pickup_resp["pickup"]["pickup_id"]

    # 4. Volunteer A claims the pickup -> 200 OK
    status, claim_a = _parse_response(
        api_handler(
            _make_event(
                "POST",
                f"/pickups/{pickup_id}/claim",
                body={"volunteer_id": "vol_alice", "volunteer_name": "Alice"},
            )
        )
    )
    assert status == 200
    assert claim_a["pickup"]["status"] == "CLAIMED"
    assert claim_a["pickup"]["volunteer_id"] == "vol_alice"

    # 5. Volunteer B tries to claim the same pickup -> 409 CONFLICT
    status, claim_b = _parse_response(
        api_handler(
            _make_event(
                "POST",
                f"/pickups/{pickup_id}/claim",
                body={"volunteer_id": "vol_bob", "volunteer_name": "Bob"},
            )
        )
    )
    assert status == 409
    assert claim_b["error"]["code"] == "CONFLICT"

    # 6. Volunteer B cannot advance Volunteer A's pickup -> 403 FORBIDDEN
    status, forbidden = _parse_response(
        api_handler(
            _make_event(
                "POST",
                f"/pickups/{pickup_id}/status",
                body={"status": "PICKED_UP", "actor_id": "vol_bob"},
            )
        )
    )
    assert status == 403
    assert forbidden["error"]["code"] == "FORBIDDEN"

    # 7. Volunteer A marks PICKED_UP -> DELIVERED
    status, picked = _parse_response(
        api_handler(
            _make_event(
                "POST",
                f"/pickups/{pickup_id}/status",
                body={"status": "PICKED_UP", "actor_id": "vol_alice"},
            )
        )
    )
    assert status == 200
    assert picked["pickup"]["status"] == "PICKED_UP"

    status, delivered = _parse_response(
        api_handler(
            _make_event(
                "POST",
                f"/pickups/{pickup_id}/status",
                body={"status": "DELIVERED", "actor_id": "vol_alice"},
            )
        )
    )
    assert status == 200
    assert delivered["pickup"]["status"] == "DELIVERED"

    # 8. Query delivered pickups via GSI
    status, listed = _parse_response(
        api_handler(_make_event("GET", "/pickups", query={"status": "DELIVERED"}))
    )
    assert status == 200
    assert [p["pickup_id"] for p in listed["pickups"]] == [pickup_id]
