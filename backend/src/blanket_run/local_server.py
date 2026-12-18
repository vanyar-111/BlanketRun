"""Local HTTP server bridging browser requests to the AWS Lambda handler.

Runs against an in-memory moto DynamoDB instance seeded with realistic winter
demo data so the frontend can be tested end-to-end before deploying to AWS.
Uses single-threaded HTTPServer because moto's in-memory backend is not thread-safe.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from typing import Any
from urllib.parse import parse_qs, urlparse

import boto3
from moto import mock_aws

from blanket_run.handlers import build_handler
from blanket_run.repositories import (
    LocationsRepository,
    PickupsRepository,
    create_tables,
)
from blanket_run.services import BlanketRunService


def seed_demo_data(service: BlanketRunService) -> None:
    """Populate initial centres, shelters, and open pickups for local demos."""
    centre_1 = service.register_location(
        {
            "location_type": "CENTRE",
            "name": "North Campus Student Union",
            "area": "North Campus",
            "address": "101 University Blvd, Room 12",
            "contact_phone": "+1 555-014-1001",
        }
    )
    centre_2 = service.register_location(
        {
            "location_type": "CENTRE",
            "name": "Westside Community Library",
            "area": "Westside",
            "address": "48 Cedar Ave",
            "contact_phone": "+1 555-014-1002",
        }
    )
    shelter_1 = service.register_location(
        {
            "location_type": "SHELTER",
            "name": "Harbor Night Shelter",
            "area": "Downtown",
            "address": "220 River St",
            "contact_phone": "+1 555-019-2001",
            "needed_items": {"blankets": 45, "winter_coats": 20, "gloves": 30},
            "urgency": "HIGH",
        }
    )
    shelter_2 = service.register_location(
        {
            "location_type": "SHELTER",
            "name": "Oakridge Family Warming Centre",
            "area": "Eastside",
            "address": "85 Oakridge Rd",
            "contact_phone": "+1 555-019-2002",
            "needed_items": {"blankets": 25, "sweaters": 15, "socks": 40},
            "urgency": "MEDIUM",
        }
    )

    service.create_pickup(
        {
            "centre_id": centre_1.location_id,
            "shelter_id": shelter_1.location_id,
            "items": {"blankets": 20, "winter_coats": 8},
            "notes": "Packed in 3 labeled waterproof totes at East Entrance.",
        }
    )
    service.create_pickup(
        {
            "centre_id": centre_2.location_id,
            "shelter_id": shelter_2.location_id,
            "items": {"blankets": 15, "socks": 30, "gloves": 12},
            "notes": "Ask for front desk coordinator before 8 PM.",
        }
    )


def create_local_app_handler() -> tuple[Any, Any]:
    """Start moto mock_aws and return (mock_context, lambda_handler)."""
    mock_ctx = mock_aws()
    mock_ctx.start()
    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    locations_table, pickups_table = create_tables(dynamodb)
    service = BlanketRunService(
        LocationsRepository(locations_table),
        PickupsRepository(pickups_table),
    )
    seed_demo_data(service)
    return mock_ctx, build_handler(service)


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the local HTTP server bridging requests to lambda_handler."""
    mock_ctx, handler = create_local_app_handler()

    class LambdaBridgeHandler(BaseHTTPRequestHandler):
        def _dispatch(self) -> None:
            parsed = urlparse(self.path)
            content_length = int(self.headers.get("Content-Length", "0") or "0")
            body = (
                self.rfile.read(content_length).decode("utf-8")
                if content_length > 0
                else None
            )
            raw_query = parse_qs(parsed.query, keep_blank_values=True)
            query_params = {k: v[-1] for k, v in raw_query.items() if v}

            event = {
                "requestContext": {"http": {"method": self.command}},
                "rawPath": parsed.path,
                "queryStringParameters": query_params or None,
                "body": body,
                "isBase64Encoded": False,
            }
            response = handler(event, None)

            self.send_response(response["statusCode"])
            for header_name, header_val in (response.get("headers") or {}).items():
                self.send_header(header_name, header_val)
            self.end_headers()
            resp_body = response.get("body", "")
            if resp_body:
                self.wfile.write(resp_body.encode("utf-8"))

        def do_GET(self) -> None:
            self._dispatch()

        def do_POST(self) -> None:
            self._dispatch()

        def do_PATCH(self) -> None:
            self._dispatch()

        def do_OPTIONS(self) -> None:
            self._dispatch()

        def log_message(self, format: str, *args: object) -> None:
            print(f"[BlanketRun API] {self.address_string()} - {format % args}")

    server = HTTPServer((host, port), LambdaBridgeHandler)
    print(f"Blanket Run local API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down local Blanket Run server...")
    finally:
        server.server_close()
        mock_ctx.stop()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    run_server(port=port)
