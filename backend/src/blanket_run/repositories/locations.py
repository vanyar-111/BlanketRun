"""DynamoDB repository for Collection Centres and Shelters."""

from __future__ import annotations

from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from blanket_run.domain import (
    ConflictError,
    Location,
    LocationType,
    NotFoundError,
    UrgencyLevel,
    ValidationError,
)


def _is_conditional_check_failed(exc: ClientError) -> bool:
    return exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


class LocationsRepository:
    """Data-access layer for the BlanketRunLocations DynamoDB table."""

    def __init__(self, table: Any) -> None:
        self._table = table

    def create(self, location: Location) -> Location:
        """Persist a new location, failing if its location_id already exists."""
        try:
            self._table.put_item(
                Item=location.to_dict(),
                ConditionExpression="attribute_not_exists(location_id)",
            )
        except ClientError as exc:
            if _is_conditional_check_failed(exc):
                raise ConflictError(
                    f"Location '{location.location_id}' already exists."
                ) from exc
            raise
        return location

    def get_by_id(self, location_id: str, *, consistent_read: bool = False) -> Location:
        """Fetch a single location by primary key or raise NotFoundError."""
        response = self._table.get_item(
            Key={"location_id": location_id},
            ConsistentRead=consistent_read,
        )
        item = response.get("Item")
        if not item:
            raise NotFoundError(f"Location '{location_id}' was not found.")
        return Location.from_dict(item)

    def list_by_type(self, location_type: LocationType) -> list[Location]:
        """Query all locations of a given type via the TypeIndex GSI."""
        response = self._table.query(
            IndexName="TypeIndex",
            KeyConditionExpression=Key("location_type").eq(location_type.value),
            ScanIndexForward=True,
        )
        return [Location.from_dict(item) for item in response.get("Items", [])]

    def update_shelter_needs(
        self,
        location_id: str,
        needed_items: dict[str, int],
        urgency: UrgencyLevel,
    ) -> Location:
        """Atomically update winter supply needs for an existing shelter."""
        try:
            response = self._table.update_item(
                Key={"location_id": location_id},
                UpdateExpression="SET needed_items = :items, urgency = :urgency",
                ConditionExpression=(
                    "attribute_exists(location_id) AND location_type = :shelter"
                ),
                ExpressionAttributeValues={
                    ":items": dict(needed_items),
                    ":urgency": urgency.value,
                    ":shelter": LocationType.SHELTER.value,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if not _is_conditional_check_failed(exc):
                raise
            # Inspect with strongly consistent read to distinguish missing ID vs non-shelter.
            existing = self.get_by_id(location_id, consistent_read=True)
            if existing.location_type != LocationType.SHELTER:
                raise ValidationError(
                    f"Location '{location_id}' is a '{existing.location_type.value}', not a SHELTER."
                ) from exc
            raise ConflictError(f"Could not update needs for shelter '{location_id}'.") from exc

        return Location.from_dict(response["Attributes"])
