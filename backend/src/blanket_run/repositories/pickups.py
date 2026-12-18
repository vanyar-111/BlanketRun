"""DynamoDB repository for Donation Pickups with conditional write concurrency control."""

from __future__ import annotations

from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from blanket_run.domain import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    Pickup,
    PickupStatus,
    validate_status_transition,
)


def _is_conditional_check_failed(exc: ClientError) -> bool:
    return exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


class PickupsRepository:
    """Data-access layer for the BlanketRunPickups DynamoDB table."""

    def __init__(self, table: Any) -> None:
        self._table = table

    def create(self, pickup: Pickup) -> Pickup:
        """Persist a newly created pickup batch."""
        try:
            self._table.put_item(
                Item=pickup.to_dict(),
                ConditionExpression="attribute_not_exists(pickup_id)",
            )
        except ClientError as exc:
            if _is_conditional_check_failed(exc):
                raise ConflictError(f"Pickup '{pickup.pickup_id}' already exists.") from exc
            raise
        return pickup

    def get_by_id(self, pickup_id: str, *, consistent_read: bool = False) -> Pickup:
        """Fetch a single pickup by primary key or raise NotFoundError."""
        response = self._table.get_item(
            Key={"pickup_id": pickup_id},
            ConsistentRead=consistent_read,
        )
        item = response.get("Item")
        if not item:
            raise NotFoundError(f"Pickup '{pickup_id}' was not found.")
        return Pickup.from_dict(item)

    def list_by_status(self, status: PickupStatus, *, limit: int = 50) -> list[Pickup]:
        """Query pickups by status (newest first) using StatusCreatedIndex."""
        response = self._table.query(
            IndexName="StatusCreatedIndex",
            KeyConditionExpression=Key("status").eq(status.value),
            ScanIndexForward=False,
            Limit=limit,
        )
        return [Pickup.from_dict(item) for item in response.get("Items", [])]

    def list_by_volunteer(self, volunteer_id: str, *, limit: int = 50) -> list[Pickup]:
        """Query pickups claimed by a volunteer (newest first) using VolunteerStatusIndex."""
        response = self._table.query(
            IndexName="VolunteerStatusIndex",
            KeyConditionExpression=Key("volunteer_id").eq(volunteer_id),
            ScanIndexForward=False,
            Limit=limit,
        )
        return [Pickup.from_dict(item) for item in response.get("Items", [])]

    def claim_pickup(
        self,
        pickup_id: str,
        volunteer_id: str,
        volunteer_name: str,
        claimed_at: str,
    ) -> Pickup:
        """Atomically claim an AVAILABLE pickup using a DynamoDB conditional write.

        DynamoDB evaluates ConditionExpression and applies UpdateExpression as a single
        atomic operation on the partition key. If two volunteers attempt to claim the
        same pickup concurrently, the first succeeds and the second receives
        ConditionalCheckFailedException, mapped here to ConflictError (HTTP 409).
        """
        try:
            response = self._table.update_item(
                Key={"pickup_id": pickup_id},
                UpdateExpression=(
                    "SET #status = :claimed, volunteer_id = :vid, "
                    "volunteer_name = :vname, claimed_at = :claimed_at, "
                    "#version = #version + :inc"
                ),
                ConditionExpression=(
                    "attribute_exists(pickup_id) AND #status = :available "
                    "AND attribute_not_exists(volunteer_id)"
                ),
                ExpressionAttributeNames={
                    "#status": "status",
                    "#version": "version",
                },
                ExpressionAttributeValues={
                    ":claimed": PickupStatus.CLAIMED.value,
                    ":available": PickupStatus.AVAILABLE.value,
                    ":vid": volunteer_id,
                    ":vname": volunteer_name,
                    ":claimed_at": claimed_at,
                    ":inc": 1,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if not _is_conditional_check_failed(exc):
                raise
            # Read with strong consistency to differentiate missing pickup vs already claimed.
            current = self.get_by_id(pickup_id, consistent_read=True)
            raise ConflictError(
                f"Pickup '{pickup_id}' is no longer available (current status: '{current.status.value}')."
            ) from exc

        return Pickup.from_dict(response["Attributes"])

    def update_status(
        self,
        pickup_id: str,
        target_status: PickupStatus,
        actor_id: str,
        timestamp: str,
    ) -> Pickup:
        """Atomically advance, release, or cancel a pickup under conditional guards."""
        if target_status == PickupStatus.PICKED_UP:
            return self._transition_volunteer_owned(
                pickup_id=pickup_id,
                expected_status=PickupStatus.CLAIMED,
                target_status=PickupStatus.PICKED_UP,
                actor_id=actor_id,
                timestamp_field="picked_up_at",
                timestamp=timestamp,
            )

        if target_status == PickupStatus.DELIVERED:
            return self._transition_volunteer_owned(
                pickup_id=pickup_id,
                expected_status=PickupStatus.PICKED_UP,
                target_status=PickupStatus.DELIVERED,
                actor_id=actor_id,
                timestamp_field="delivered_at",
                timestamp=timestamp,
            )

        if target_status == PickupStatus.AVAILABLE:
            return self._release_claim(pickup_id=pickup_id, actor_id=actor_id)

        if target_status == PickupStatus.CANCELLED:
            return self._cancel_pickup(pickup_id=pickup_id, actor_id=actor_id)

        raise ConflictError(
            f"Use the claim endpoint to transition a pickup to '{target_status.value}'."
        )

    def _transition_volunteer_owned(
        self,
        *,
        pickup_id: str,
        expected_status: PickupStatus,
        target_status: PickupStatus,
        actor_id: str,
        timestamp_field: str,
        timestamp: str,
    ) -> Pickup:
        try:
            response = self._table.update_item(
                Key={"pickup_id": pickup_id},
                UpdateExpression=(
                    f"SET #status = :target, {timestamp_field} = :ts, #version = #version + :inc"
                ),
                ConditionExpression=(
                    "attribute_exists(pickup_id) AND #status = :expected AND volunteer_id = :actor"
                ),
                ExpressionAttributeNames={
                    "#status": "status",
                    "#version": "version",
                },
                ExpressionAttributeValues={
                    ":target": target_status.value,
                    ":expected": expected_status.value,
                    ":actor": actor_id,
                    ":ts": timestamp,
                    ":inc": 1,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if not _is_conditional_check_failed(exc):
                raise
            self._diagnose_transition_failure(
                pickup_id=pickup_id,
                target_status=target_status,
                actor_id=actor_id,
                expected_owner_field="volunteer_id",
            )
        return Pickup.from_dict(response["Attributes"])

    def _release_claim(self, *, pickup_id: str, actor_id: str) -> Pickup:
        """Release a CLAIMED pickup back to AVAILABLE, removing volunteer assignment."""
        try:
            response = self._table.update_item(
                Key={"pickup_id": pickup_id},
                UpdateExpression=(
                    "SET #status = :available, #version = #version + :inc "
                    "REMOVE volunteer_id, volunteer_name, claimed_at"
                ),
                ConditionExpression=(
                    "attribute_exists(pickup_id) AND #status = :claimed AND volunteer_id = :actor"
                ),
                ExpressionAttributeNames={
                    "#status": "status",
                    "#version": "version",
                },
                ExpressionAttributeValues={
                    ":available": PickupStatus.AVAILABLE.value,
                    ":claimed": PickupStatus.CLAIMED.value,
                    ":actor": actor_id,
                    ":inc": 1,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if not _is_conditional_check_failed(exc):
                raise
            self._diagnose_transition_failure(
                pickup_id=pickup_id,
                target_status=PickupStatus.AVAILABLE,
                actor_id=actor_id,
                expected_owner_field="volunteer_id",
            )
        return Pickup.from_dict(response["Attributes"])

    def _cancel_pickup(self, *, pickup_id: str, actor_id: str) -> Pickup:
        """Allow the owning collection centre to cancel an AVAILABLE or CLAIMED pickup."""
        try:
            response = self._table.update_item(
                Key={"pickup_id": pickup_id},
                UpdateExpression="SET #status = :cancelled, #version = #version + :inc",
                ConditionExpression=(
                    "attribute_exists(pickup_id) AND centre_id = :actor "
                    "AND (#status = :available OR #status = :claimed)"
                ),
                ExpressionAttributeNames={
                    "#status": "status",
                    "#version": "version",
                },
                ExpressionAttributeValues={
                    ":cancelled": PickupStatus.CANCELLED.value,
                    ":available": PickupStatus.AVAILABLE.value,
                    ":claimed": PickupStatus.CLAIMED.value,
                    ":actor": actor_id,
                    ":inc": 1,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if not _is_conditional_check_failed(exc):
                raise
            self._diagnose_transition_failure(
                pickup_id=pickup_id,
                target_status=PickupStatus.CANCELLED,
                actor_id=actor_id,
                expected_owner_field="centre_id",
            )
        return Pickup.from_dict(response["Attributes"])

    def _diagnose_transition_failure(
        self,
        *,
        pickup_id: str,
        target_status: PickupStatus,
        actor_id: str,
        expected_owner_field: str,
    ) -> None:
        """Inspect strongly-consistent state after a failed condition to raise the exact error."""
        current = self.get_by_id(pickup_id, consistent_read=True)
        # First verify whether the state transition itself is valid; if not, report 409 Conflict.
        validate_status_transition(current.status, target_status)

        owner_id = getattr(current, expected_owner_field)
        if owner_id != actor_id:
            raise ForbiddenError(
                f"Actor '{actor_id}' is not authorized to move pickup '{pickup_id}' to '{target_status.value}'."
            )
        raise ConflictError(
            f"Pickup '{pickup_id}' changed concurrently (current status: '{current.status.value}')."
        )
