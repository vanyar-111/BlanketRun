"""Unit tests for BlanketRunService business rules."""

from __future__ import annotations

import boto3
from moto import mock_aws
import pytest

from blanket_run.domain import (
    LocationType,
    NotFoundError,
    PickupStatus,
    UrgencyLevel,
    ValidationError,
)
from blanket_run.repositories import (
    LocationsRepository,
    PickupsRepository,
    create_tables,
)
from blanket_run.services import BlanketRunService


@pytest.fixture()
def service():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        locations_table, pickups_table = create_tables(dynamodb)
        yield BlanketRunService(
            LocationsRepository(locations_table),
            PickupsRepository(pickups_table),
        )


def test_create_pickup_denormalizes_locations_and_enforces_roles(
    service: BlanketRunService,
) -> None:
    centre = service.register_location(
        {
            "location_type": "CENTRE",
            "name": "East Hub",
            "area": "Eastside",
            "address": "10 Elm St",
            "contact_phone": "555-1111",
        }
    )
    shelter = service.register_location(
        {
            "location_type": "SHELTER",
            "name": "North Shelter",
            "area": "Northside",
            "address": "99 Pine St",
            "contact_phone": "555-2222",
            "needed_items": {"blankets": 20},
            "urgency": "HIGH",
        }
    )

    pickup = service.create_pickup(
        {
            "centre_id": centre.location_id,
            "shelter_id": shelter.location_id,
            "items": {"Blankets": 12, "Gloves": 8},
            "notes": "Lobby pickup",
        }
    )

    assert pickup.centre_name == "East Hub"
    assert pickup.shelter_name == "North Shelter"
    assert pickup.total_units == 20
    assert pickup.status == PickupStatus.AVAILABLE

    # Passing a shelter as centre_id must fail validation
    with pytest.raises(ValidationError, match="not a CENTRE"):
        service.create_pickup(
            {
                "centre_id": shelter.location_id,
                "shelter_id": centre.location_id,
                "items": {"blankets": 5},
            }
        )

    # Passing a second centre as shelter_id must fail validation
    centre2 = service.register_location(
        {
            "location_type": "CENTRE",
            "name": "West Hub",
            "area": "Westside",
            "address": "22 Oak St",
            "contact_phone": "555-3333",
        }
    )
    with pytest.raises(ValidationError, match="not a SHELTER"):
        service.create_pickup(
            {
                "centre_id": centre.location_id,
                "shelter_id": centre2.location_id,
                "items": {"blankets": 5},
            }
        )


def test_create_pickup_missing_location_raises_not_found(
    service: BlanketRunService,
) -> None:
    with pytest.raises(NotFoundError):
        service.create_pickup(
            {
                "centre_id": "missing_centre",
                "shelter_id": "missing_shelter",
                "items": {"blankets": 5},
            }
        )


def test_list_locations_and_pickups_filters(service: BlanketRunService) -> None:
    c1 = service.register_location(
        {
            "location_type": "CENTRE",
            "name": "Centre 1",
            "area": "A",
            "address": "1 A St",
            "contact_phone": "555-0001",
        }
    )
    s1 = service.register_location(
        {
            "location_type": "SHELTER",
            "name": "Shelter 1",
            "area": "B",
            "address": "2 B St",
            "contact_phone": "555-0002",
        }
    )
    s2 = service.register_location(
        {
            "location_type": "SHELTER",
            "name": "Shelter 2",
            "area": "C",
            "address": "3 C St",
            "contact_phone": "555-0003",
            "urgency": "HIGH",
        }
    )

    assert len(service.list_locations()) == 3
    assert [l.location_type for l in service.list_locations("SHELTER")] == [
        LocationType.SHELTER,
        LocationType.SHELTER,
    ]

    updated = service.update_shelter_needs(
        s1.location_id, {"needed_items": {"coats": 10}, "urgency": "HIGH"}
    )
    assert updated.urgency == UrgencyLevel.HIGH
    assert updated.needed_items == {"coats": 10}

    p1 = service.create_pickup(
        {"centre_id": c1.location_id, "shelter_id": s1.location_id, "items": {"coats": 5}}
    )
    p2 = service.create_pickup(
        {"centre_id": c1.location_id, "shelter_id": s2.location_id, "items": {"blankets": 9}}
    )
    service.claim_pickup(p1.pickup_id, {"volunteer_id": "v1", "volunteer_name": "Neha"})

    assert [p.pickup_id for p in service.list_pickups(status="AVAILABLE")] == [p2.pickup_id]
    assert [p.pickup_id for p in service.list_pickups(volunteer_id="v1")] == [p1.pickup_id]
    assert [
        p.pickup_id
        for p in service.list_pickups(status="CLAIMED", shelter_id=s1.location_id)
    ] == [p1.pickup_id]
