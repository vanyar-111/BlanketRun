"""DynamoDB client factory and table schema helper."""

from __future__ import annotations

import os
from typing import Any

import boto3

DEFAULT_LOCATIONS_TABLE = "BlanketRunLocations"
DEFAULT_PICKUPS_TABLE = "BlanketRunPickups"


def get_dynamodb_resource(
    *,
    region_name: str | None = None,
    endpoint_url: str | None = None,
) -> Any:
    """Create a boto3 DynamoDB ServiceResource from explicit args or env vars."""
    resolved_region = region_name or os.getenv("AWS_REGION", "us-east-1")
    resolved_endpoint = endpoint_url or os.getenv("DYNAMODB_ENDPOINT_URL") or None
    kwargs: dict[str, Any] = {"region_name": resolved_region}
    if resolved_endpoint:
        kwargs["endpoint_url"] = resolved_endpoint
    return boto3.resource("dynamodb", **kwargs)


def create_tables(
    dynamodb_resource: Any,
    *,
    locations_table_name: str = DEFAULT_LOCATIONS_TABLE,
    pickups_table_name: str = DEFAULT_PICKUPS_TABLE,
) -> tuple[Any, Any]:
    """Create the Locations and Pickups DynamoDB tables with their GSIs.

    Used by local development and moto-based integration tests so the schema
    matches infra/template.yaml.
    """
    locations_table = dynamodb_resource.create_table(
        TableName=locations_table_name,
        KeySchema=[{"AttributeName": "location_id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "location_id", "AttributeType": "S"},
            {"AttributeName": "location_type", "AttributeType": "S"},
            {"AttributeName": "name", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "TypeIndex",
                "KeySchema": [
                    {"AttributeName": "location_type", "KeyType": "HASH"},
                    {"AttributeName": "name", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    pickups_table = dynamodb_resource.create_table(
        TableName=pickups_table_name,
        KeySchema=[{"AttributeName": "pickup_id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "pickup_id", "AttributeType": "S"},
            {"AttributeName": "status", "AttributeType": "S"},
            {"AttributeName": "created_at", "AttributeType": "S"},
            {"AttributeName": "volunteer_id", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "StatusCreatedIndex",
                "KeySchema": [
                    {"AttributeName": "status", "KeyType": "HASH"},
                    {"AttributeName": "created_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "VolunteerStatusIndex",
                "KeySchema": [
                    {"AttributeName": "volunteer_id", "KeyType": "HASH"},
                    {"AttributeName": "created_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    locations_table.wait_until_exists()
    pickups_table.wait_until_exists()
    return locations_table, pickups_table
