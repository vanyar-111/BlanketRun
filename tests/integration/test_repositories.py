"""Integration tests for DynamoDB repositories and conditional-write concurrency."""

from __future__ import annotations

from unittest.mock import MagicMock

import boto3
from botocore.exceptions import ClientError
from moto import mock_aws
import pytest

from blanket_run.domain import (
    ConflictError,
    ForbiddenError,
    Location,
    LocationType,
    NotFoundError,
    Pickup,
    PickupStatus,
    UrgencyLevel,
    ValidationError,
)
from blanket_run.repositories import (
    LocationsRepository,
    PickupsRepository,
    create_tables,
)


@pytest.fixture()
def repos():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        locations_table, pickups_table = create_tables(dynamodb)
        yield LocationsRepository(locations_table), PickupsRepository(pickups_table)


def _sample_centre(location_id: str = "loc_centre_1") -> Location:
    return Location(
        location_id=location_id,
        location_type=LocationType.CENTRE,
        name="Campus Warmth Hub",
        area="North Campus",
        address="10 College Ave",
        contact_phone="555-0101",
        created_at="2026-12-18T01:00:00+00:00",
    )


def _sample_shelter(location_id: str = "loc_shelter_1") -> Location:
    return Location(
        location_id=location_id,
        location_type=LocationType.SHELTER,
        name="Harbor Night Shelter",
        area="Downtown",
        address="220 River St",
        contact_phone="555-0202",
        created_at="2026-12-18T01:05:00+00:00",
        needed_items={"blankets": 30, "coats": 15},
        urgency=UrgencyLevel.HIGH,
    )


def _sample_pickup(
    pickup_id: str = "pk_1",
    created_at: str = "2026-12-18T01:10:00+00:00",
) -> Pickup:
    return Pickup(
        pickup_id=pickup_id,
        centre_id="loc_centre_1",
        centre_name="Campus Warmth Hub",
        centre_area="North Campus",
        shelter_id="loc_shelter_1",
        shelter_name="Harbor Night Shelter",
        shelter_area="Downtown",
        items={"blankets": 20, "gloves": 12},
        total_units=32,
        notes="Ask for Priya at side gate",
        status=PickupStatus.AVAILABLE,
        created_at=created_at,
    )


def test_locations_crud_gsi_and_needs_update(repos) -> None:
    locations_repo, _ = repos
    centre = locations_repo.create(_sample_centre())
    shelter = locations_repo.create(_sample_shelter())

    assert locations_repo.get_by_id(centre.location_id) == centre
    assert locations_repo.list_by_type(LocationType.CENTRE) == [centre]
    assert locations_repo.list_by_type(LocationType.SHELTER) == [shelter]

    with pytest.raises(ConflictError):
        locations_repo.create(centre)

    updated = locations_repo.update_shelter_needs(
        shelter.location_id,
        needed_items={"blankets": 10},
        urgency=UrgencyLevel.LOW,
    )
    assert updated.needed_items == {"blankets": 10}
    assert updated.urgency == UrgencyLevel.LOW

    with pytest.raises(ValidationError, match="not a SHELTER"):
        locations_repo.update_shelter_needs(
            centre.location_id, {"blankets": 5}, UrgencyLevel.HIGH
        )

    with pytest.raises(NotFoundError):
        locations_repo.update_shelter_needs(
            "missing_id", {"blankets": 5}, UrgencyLevel.HIGH
        )


def test_pickup_claim_prevents_overwrite_and_indexes_volunteer(repos) -> None:
    _, pickups_repo = repos
    p1 = pickups_repo.create(_sample_pickup("pk_1", "2026-12-18T01:10:00+00:00"))
    p2 = pickups_repo.create(_sample_pickup("pk_2", "2026-12-18T01:12:00+00:00"))

    # StatusCreatedIndex returns newest first
    available = pickups_repo.list_by_status(PickupStatus.AVAILABLE)
    assert [p.pickup_id for p in available] == [p2.pickup_id, p1.pickup_id]

    claimed = pickups_repo.claim_pickup(
        pickup_id="pk_1",
        volunteer_id="vol_a",
        volunteer_name="Asha",
        claimed_at="2026-12-18T01:15:00+00:00",
    )
    assert claimed.status == PickupStatus.CLAIMED
    assert claimed.volunteer_id == "vol_a"
    assert claimed.version == 2

    # Second volunteer cannot claim the same pickup
    with pytest.raises(ConflictError, match="no longer available"):
        pickups_repo.claim_pickup(
            pickup_id="pk_1",
            volunteer_id="vol_b",
            volunteer_name="Bikram",
            claimed_at="2026-12-18T01:15:01+00:00",
        )

    # Confirm original claim stayed intact and appears in volunteer index
    stored = pickups_repo.get_by_id("pk_1", consistent_read=True)
    assert stored.volunteer_id == "vol_a"
    assert [p.pickup_id for p in pickups_repo.list_by_volunteer("vol_a")] == ["pk_1"]
    assert [p.pickup_id for p in pickups_repo.list_by_status(PickupStatus.AVAILABLE)] == ["pk_2"]


def test_multiple_volunteers_claiming_same_pickup_only_first_succeeds(repos) -> None:
    """Verify via moto that once one volunteer claims a pickup, all others receive ConflictError.

    Note: moto's in-memory DynamoDBBackend.update_item evaluates ConditionExpression and
    mutates items without a Python mutex, so parallel threads in moto do not model AWS
    DynamoDB's partition-key serialization. The exact ConditionExpression contract sent
    to DynamoDB is verified separately in test_claim_pickup_sends_atomic_condition_expression.
    """
    _, pickups_repo = repos
    pickups_repo.create(_sample_pickup("pk_race"))

    winner = pickups_repo.claim_pickup(
        pickup_id="pk_race",
        volunteer_id="vol_0",
        volunteer_name="Volunteer 0",
        claimed_at="2026-12-18T01:20:00+00:00",
    )
    assert winner.volunteer_id == "vol_0"
    assert winner.version == 2

    for idx in range(1, 6):
        with pytest.raises(ConflictError, match="no longer available"):
            pickups_repo.claim_pickup(
                pickup_id="pk_race",
                volunteer_id=f"vol_{idx}",
                volunteer_name=f"Volunteer {idx}",
                claimed_at="2026-12-18T01:20:01+00:00",
            )

    persisted = pickups_repo.get_by_id("pk_race", consistent_read=True)
    assert persisted.status == PickupStatus.CLAIMED
    assert persisted.volunteer_id == "vol_0"
    assert persisted.version == 2


def test_claim_pickup_sends_atomic_condition_expression() -> None:
    """Verify the exact DynamoDB ConditionExpression and ConditionalCheckFailedException handling."""
    mock_table = MagicMock()
    mock_table.update_item.side_effect = ClientError(
        error_response={
            "Error": {
                "Code": "ConditionalCheckFailedException",
                "Message": "The conditional request failed",
            }
        },
        operation_name="UpdateItem",
    )
    mock_table.get_item.return_value = {
        "Item": _sample_pickup("pk_atomic").to_dict() | {"status": "CLAIMED", "volunteer_id": "vol_a"}
    }

    repo = PickupsRepository(mock_table)
    with pytest.raises(ConflictError, match="CLAIMED"):
        repo.claim_pickup(
            pickup_id="pk_atomic",
            volunteer_id="vol_b",
            volunteer_name="Bikram",
            claimed_at="2026-12-18T01:20:00+00:00",
        )

    mock_table.update_item.assert_called_once()
    kwargs = mock_table.update_item.call_args.kwargs
    assert kwargs["Key"] == {"pickup_id": "pk_atomic"}
    assert kwargs["ConditionExpression"] == (
        "attribute_exists(pickup_id) AND #status = :available AND attribute_not_exists(volunteer_id)"
    )
    assert kwargs["ExpressionAttributeNames"]["#status"] == "status"
    assert kwargs["ExpressionAttributeValues"][":available"] == "AVAILABLE"
    assert kwargs["ExpressionAttributeValues"][":claimed"] == "CLAIMED"
    assert kwargs["ExpressionAttributeValues"][":vid"] == "vol_b"


def test_pickup_lifecycle_release_and_authorization_guards(repos) -> None:
    _, pickups_repo = repos
    pickups_repo.create(_sample_pickup("pk_flow"))

    # Claim -> Release -> Re-claim by someone else
    pickups_repo.claim_pickup("pk_flow", "vol_1", "Maya", "2026-12-18T01:21:00+00:00")

    with pytest.raises(ForbiddenError):
        pickups_repo.update_status(
            "pk_flow", PickupStatus.AVAILABLE, "vol_intruder", "2026-12-18T01:22:00+00:00"
        )

    released = pickups_repo.update_status(
        "pk_flow", PickupStatus.AVAILABLE, "vol_1", "2026-12-18T01:22:00+00:00"
    )
    assert released.status == PickupStatus.AVAILABLE
    assert released.volunteer_id is None
    assert released.volunteer_name is None
    assert released.claimed_at is None
    assert released.version == 3

    # Re-claim and deliver end-to-end
    pickups_repo.claim_pickup("pk_flow", "vol_2", "Rohan", "2026-12-18T01:23:00+00:00")

    with pytest.raises(ForbiddenError):
        pickups_repo.update_status(
            "pk_flow", PickupStatus.PICKED_UP, "vol_1", "2026-12-18T01:24:00+00:00"
        )

    picked_up = pickups_repo.update_status(
        "pk_flow", PickupStatus.PICKED_UP, "vol_2", "2026-12-18T01:25:00+00:00"
    )
    assert picked_up.status == PickupStatus.PICKED_UP
    assert picked_up.picked_up_at == "2026-12-18T01:25:00+00:00"
    assert picked_up.version == 5

    # Cannot release after PICKED_UP
    with pytest.raises(ConflictError):
        pickups_repo.update_status(
            "pk_flow", PickupStatus.AVAILABLE, "vol_2", "2026-12-18T01:26:00+00:00"
        )

    delivered = pickups_repo.update_status(
        "pk_flow", PickupStatus.DELIVERED, "vol_2", "2026-12-18T01:30:00+00:00"
    )
    assert delivered.status == PickupStatus.DELIVERED
    assert delivered.delivered_at == "2026-12-18T01:30:00+00:00"
    assert delivered.version == 6


def test_centre_cancel_rules_and_missing_pickup(repos) -> None:
    _, pickups_repo = repos
    pickups_repo.create(_sample_pickup("pk_cancel"))

    with pytest.raises(ForbiddenError):
        pickups_repo.update_status(
            "pk_cancel", PickupStatus.CANCELLED, "wrong_centre", "2026-12-18T01:35:00+00:00"
        )

    cancelled = pickups_repo.update_status(
        "pk_cancel", PickupStatus.CANCELLED, "loc_centre_1", "2026-12-18T01:36:00+00:00"
    )
    assert cancelled.status == PickupStatus.CANCELLED

    with pytest.raises(NotFoundError):
        pickups_repo.claim_pickup(
            "pk_missing", "vol_1", "Maya", "2026-12-18T01:37:00+00:00"
        )
