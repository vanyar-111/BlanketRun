"""Unit tests for input payload validators."""

import pytest

from blanket_run.domain import (
    LocationType,
    PickupStatus,
    UrgencyLevel,
    ValidationError,
    validate_claim_pickup_payload,
    validate_create_location_payload,
    validate_create_pickup_payload,
    validate_items_map,
    validate_update_pickup_status_payload,
    validate_update_shelter_needs_payload,
)


def test_validate_create_location_centre_success() -> None:
    cleaned = validate_create_location_payload(
        {
            "location_type": "centre",
            "name": "  Library Hub  ",
            "area": "Downtown",
            "address": "10 Main St",
            "contact_phone": "+1 (555) 123-4567",
        }
    )

    assert cleaned["location_type"] == LocationType.CENTRE
    assert cleaned["name"] == "Library Hub"
    assert cleaned["urgency"] is None


def test_validate_create_location_shelter_defaults_urgency() -> None:
    cleaned = validate_create_location_payload(
        {
            "location_type": "SHELTER",
            "name": "Winter Haven",
            "area": "Eastside",
            "address": "88 Pine Rd",
            "contact_phone": "555-9876",
            "needed_items": {"Blankets": 30},
        }
    )

    assert cleaned["location_type"] == LocationType.SHELTER
    assert cleaned["urgency"] == UrgencyLevel.MEDIUM
    assert cleaned["needed_items"] == {"blankets": 30}


def test_validate_create_location_rejects_invalid_phone() -> None:
    with pytest.raises(ValidationError, match="contact_phone"):
        validate_create_location_payload(
            {
                "location_type": "CENTRE",
                "name": "Hub",
                "area": "West",
                "address": "1 Road",
                "contact_phone": "abc",
            }
        )


def test_validate_items_map_rejects_booleans_and_zero_and_duplicates() -> None:
    with pytest.raises(ValidationError, match="integer"):
        validate_items_map({"blankets": True})

    with pytest.raises(ValidationError, match="between 1 and"):
        validate_items_map({"blankets": 0})

    with pytest.raises(ValidationError, match="Duplicate item key"):
        validate_items_map({"Blankets": 5, "blankets": 3})

    with pytest.raises(ValidationError, match="at least one item"):
        validate_items_map({}, allow_empty=False)


def test_validate_update_shelter_needs_allows_empty_when_needs_cleared() -> None:
    cleaned = validate_update_shelter_needs_payload(
        {"needed_items": {}, "urgency": "low"}
    )
    assert cleaned == {"needed_items": {}, "urgency": UrgencyLevel.LOW}


def test_validate_create_pickup_payload_success_and_same_location_rejected() -> None:
    cleaned = validate_create_pickup_payload(
        {
            "centre_id": "loc_c1",
            "shelter_id": "loc_s1",
            "items": {"Blankets": 10, "Jackets": 5},
            "notes": "  Call upon arrival  ",
        }
    )
    assert cleaned["items"] == {"blankets": 10, "jackets": 5}
    assert cleaned["notes"] == "Call upon arrival"

    with pytest.raises(ValidationError, match="different locations"):
        validate_create_pickup_payload(
            {
                "centre_id": "loc_1",
                "shelter_id": "loc_1",
                "items": {"blankets": 5},
            }
        )


def test_validate_claim_and_status_payloads() -> None:
    claim = validate_claim_pickup_payload(
        {"volunteer_id": "vol_1", "volunteer_name": "  Samir  "}
    )
    assert claim == {"volunteer_id": "vol_1", "volunteer_name": "Samir"}

    status_update = validate_update_pickup_status_payload(
        {"status": "picked_up", "actor_id": "vol_1"}
    )
    assert status_update == {
        "status": PickupStatus.PICKED_UP,
        "actor_id": "vol_1",
    }

    with pytest.raises(ValidationError):
        validate_claim_pickup_payload("not-a-dict")
