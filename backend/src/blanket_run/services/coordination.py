"""Application service coordinating Collection Centres, Shelters, and Volunteers."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from blanket_run.domain import (
    Location,
    LocationType,
    Pickup,
    PickupStatus,
    ValidationError,
    utc_now_iso,
    validate_claim_pickup_payload,
    validate_create_location_payload,
    validate_create_pickup_payload,
    validate_update_pickup_status_payload,
    validate_update_shelter_needs_payload,
)
from blanket_run.domain.validators import require_non_empty_str, validate_enum
from blanket_run.repositories import LocationsRepository, PickupsRepository


class BlanketRunService:
    """Orchestrates domain validation, cross-entity checks, and DynamoDB persistence."""

    def __init__(
        self,
        locations_repo: LocationsRepository,
        pickups_repo: PickupsRepository,
    ) -> None:
        self._locations = locations_repo
        self._pickups = pickups_repo

    def register_location(self, payload: Any) -> Location:
        """Create and persist a new Collection Centre or Shelter."""
        data = validate_create_location_payload(payload)
        location = Location(
            location_id=f"loc_{uuid4().hex[:12]}",
            location_type=data["location_type"],
            name=data["name"],
            area=data["area"],
            address=data["address"],
            contact_phone=data["contact_phone"],
            created_at=utc_now_iso(),
            needed_items=data["needed_items"],
            urgency=data["urgency"],
        )
        return self._locations.create(location)

    def get_location(self, location_id: str) -> Location:
        """Fetch a single location by ID."""
        cleaned_id = require_non_empty_str(location_id, "location_id", max_length=64)
        return self._locations.get_by_id(cleaned_id)

    def list_locations(self, location_type: str | None = None) -> list[Location]:
        """List locations by type via TypeIndex, or list all centres and shelters."""
        if location_type is not None:
            parsed_type = validate_enum(location_type, LocationType, "type")
            return self._locations.list_by_type(parsed_type)

        centres = self._locations.list_by_type(LocationType.CENTRE)
        shelters = self._locations.list_by_type(LocationType.SHELTER)
        return centres + shelters

    def update_shelter_needs(self, location_id: str, payload: Any) -> Location:
        """Update needed winter supplies and urgency for an existing shelter."""
        cleaned_id = require_non_empty_str(location_id, "location_id", max_length=64)
        data = validate_update_shelter_needs_payload(payload)
        return self._locations.update_shelter_needs(
            cleaned_id,
            needed_items=data["needed_items"],
            urgency=data["urgency"],
        )

    def create_pickup(self, payload: Any) -> Pickup:
        """Validate centre & shelter entities and publish a new AVAILABLE pickup batch."""
        data = validate_create_pickup_payload(payload)

        centre = self._locations.get_by_id(data["centre_id"])
        if centre.location_type != LocationType.CENTRE:
            raise ValidationError(
                f"Location '{centre.location_id}' is a '{centre.location_type.value}', not a CENTRE."
            )

        shelter = self._locations.get_by_id(data["shelter_id"])
        if shelter.location_type != LocationType.SHELTER:
            raise ValidationError(
                f"Location '{shelter.location_id}' is a '{shelter.location_type.value}', not a SHELTER."
            )

        items: dict[str, int] = data["items"]
        pickup = Pickup(
            pickup_id=f"pk_{uuid4().hex[:12]}",
            centre_id=centre.location_id,
            centre_name=centre.name,
            centre_area=centre.area,
            shelter_id=shelter.location_id,
            shelter_name=shelter.name,
            shelter_area=shelter.area,
            items=items,
            total_units=sum(items.values()),
            notes=data["notes"],
            status=PickupStatus.AVAILABLE,
            created_at=utc_now_iso(),
        )
        return self._pickups.create(pickup)

    def get_pickup(self, pickup_id: str) -> Pickup:
        """Fetch a single pickup by ID."""
        cleaned_id = require_non_empty_str(pickup_id, "pickup_id", max_length=64)
        return self._pickups.get_by_id(cleaned_id)

    def list_pickups(
        self,
        *,
        status: str | None = None,
        volunteer_id: str | None = None,
        centre_id: str | None = None,
        shelter_id: str | None = None,
    ) -> list[Pickup]:
        """Query pickups using GSIs and apply optional secondary filters."""
        parsed_status = (
            validate_enum(status, PickupStatus, "status") if status is not None else None
        )

        if volunteer_id is not None:
            cleaned_vid = require_non_empty_str(volunteer_id, "volunteer_id", max_length=64)
            results = self._pickups.list_by_volunteer(cleaned_vid)
            if parsed_status is not None:
                results = [p for p in results if p.status == parsed_status]
        else:
            target_status = parsed_status or PickupStatus.AVAILABLE
            results = self._pickups.list_by_status(target_status)

        if centre_id is not None:
            cleaned_cid = require_non_empty_str(centre_id, "centre_id", max_length=64)
            results = [p for p in results if p.centre_id == cleaned_cid]
        if shelter_id is not None:
            cleaned_sid = require_non_empty_str(shelter_id, "shelter_id", max_length=64)
            results = [p for p in results if p.shelter_id == cleaned_sid]

        return results

    def claim_pickup(self, pickup_id: str, payload: Any) -> Pickup:
        """Atomically claim an AVAILABLE pickup for a volunteer."""
        cleaned_id = require_non_empty_str(pickup_id, "pickup_id", max_length=64)
        data = validate_claim_pickup_payload(payload)
        return self._pickups.claim_pickup(
            pickup_id=cleaned_id,
            volunteer_id=data["volunteer_id"],
            volunteer_name=data["volunteer_name"],
            claimed_at=utc_now_iso(),
        )

    def update_pickup_status(self, pickup_id: str, payload: Any) -> Pickup:
        """Transition a pickup status (PICKED_UP, DELIVERED, AVAILABLE release, or CANCELLED)."""
        cleaned_id = require_non_empty_str(pickup_id, "pickup_id", max_length=64)
        data = validate_update_pickup_status_payload(payload)
        return self._pickups.update_status(
            pickup_id=cleaned_id,
            target_status=data["status"],
            actor_id=data["actor_id"],
            timestamp=utc_now_iso(),
        )
