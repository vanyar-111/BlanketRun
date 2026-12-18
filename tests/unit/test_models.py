"""Unit tests for domain entities and pickup status transitions."""

from decimal import Decimal

import pytest

from blanket_run.domain import (
    ConflictError,
    Location,
    LocationType,
    Pickup,
    PickupStatus,
    UrgencyLevel,
    validate_status_transition,
)


def test_location_roundtrip_shelter_with_decimals() -> None:
    raw = {
        "location_id": "loc_1",
        "location_type": "SHELTER",
        "name": "Warm Haven",
        "area": "North Campus",
        "address": "12 Oak Street",
        "contact_phone": "+1 555-010-9999",
        "created_at": "2026-12-18T00:00:00+00:00",
        "needed_items": {"blankets": Decimal("25"), "coats": Decimal("10")},
        "urgency": "HIGH",
    }

    location = Location.from_dict(raw)
    assert location.location_type == LocationType.SHELTER
    assert location.urgency == UrgencyLevel.HIGH
    assert location.needed_items == {"blankets": 25, "coats": 10}
    assert all(type(v) is int for v in location.needed_items.values())

    serialized = location.to_dict()
    assert serialized["needed_items"] == {"blankets": 25, "coats": 10}
    assert serialized["urgency"] == "HIGH"


def test_location_centre_omits_shelter_only_fields() -> None:
    centre = Location(
        location_id="loc_c1",
        location_type=LocationType.CENTRE,
        name="Student Union Dropoff",
        area="Central",
        address="45 University Ave",
        contact_phone="555-0192",
        created_at="2026-12-18T00:00:00+00:00",
    )

    serialized = centre.to_dict()
    assert "needed_items" not in serialized
    assert "urgency" not in serialized


def test_pickup_to_dict_omits_none_claim_fields() -> None:
    pickup = Pickup(
        pickup_id="pk_1",
        centre_id="loc_c1",
        centre_name="Central Dropoff",
        centre_area="Central",
        shelter_id="loc_s1",
        shelter_name="Hope Shelter",
        shelter_area="Eastside",
        items={"blankets": 15, "gloves": 20},
        total_units=35,
        notes="Fragile boxes",
        status=PickupStatus.AVAILABLE,
        created_at="2026-12-18T00:00:00+00:00",
    )

    serialized = pickup.to_dict()
    assert "volunteer_id" not in serialized
    assert "volunteer_name" not in serialized
    assert "claimed_at" not in serialized
    assert serialized["version"] == 1


def test_pickup_from_dict_converts_dynamodb_decimals() -> None:
    raw = {
        "pickup_id": "pk_2",
        "centre_id": "loc_c1",
        "centre_name": "Central Dropoff",
        "centre_area": "Central",
        "shelter_id": "loc_s1",
        "shelter_name": "Hope Shelter",
        "shelter_area": "Eastside",
        "items": {"blankets": Decimal("12")},
        "total_units": Decimal("12"),
        "notes": "",
        "status": "CLAIMED",
        "created_at": "2026-12-18T00:00:00+00:00",
        "version": Decimal("2"),
        "volunteer_id": "vol_1",
        "volunteer_name": "Alex",
        "claimed_at": "2026-12-18T00:05:00+00:00",
    }

    pickup = Pickup.from_dict(raw)
    assert pickup.items == {"blankets": 12}
    assert type(pickup.total_units) is int
    assert type(pickup.version) is int
    assert pickup.version == 2
    assert pickup.volunteer_id == "vol_1"


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (PickupStatus.AVAILABLE, PickupStatus.CLAIMED),
        (PickupStatus.AVAILABLE, PickupStatus.CANCELLED),
        (PickupStatus.CLAIMED, PickupStatus.PICKED_UP),
        (PickupStatus.CLAIMED, PickupStatus.AVAILABLE),
        (PickupStatus.CLAIMED, PickupStatus.CANCELLED),
        (PickupStatus.PICKED_UP, PickupStatus.DELIVERED),
    ],
)
def test_valid_status_transitions(current: PickupStatus, target: PickupStatus) -> None:
    validate_status_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (PickupStatus.AVAILABLE, PickupStatus.PICKED_UP),
        (PickupStatus.AVAILABLE, PickupStatus.DELIVERED),
        (PickupStatus.CLAIMED, PickupStatus.DELIVERED),
        (PickupStatus.PICKED_UP, PickupStatus.AVAILABLE),
        (PickupStatus.PICKED_UP, PickupStatus.CANCELLED),
        (PickupStatus.DELIVERED, PickupStatus.AVAILABLE),
        (PickupStatus.CANCELLED, PickupStatus.CLAIMED),
    ],
)
def test_invalid_status_transitions_raise_conflict(
    current: PickupStatus, target: PickupStatus
) -> None:
    with pytest.raises(ConflictError):
        validate_status_transition(current, target)
