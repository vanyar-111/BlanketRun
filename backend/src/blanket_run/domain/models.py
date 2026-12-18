"""Core domain entities and pickup status state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any

from blanket_run.domain.errors import ConflictError


class LocationType(StrEnum):
    """Supported physical partner types in Blanket Run."""

    CENTRE = "CENTRE"
    SHELTER = "SHELTER"


class UrgencyLevel(StrEnum):
    """Shelter winter-supply urgency levels."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class PickupStatus(StrEnum):
    """Lifecycle states of a donation pickup run."""

    AVAILABLE = "AVAILABLE"
    CLAIMED = "CLAIMED"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


ALLOWED_STATUS_TRANSITIONS: dict[PickupStatus, frozenset[PickupStatus]] = {
    PickupStatus.AVAILABLE: frozenset({PickupStatus.CLAIMED, PickupStatus.CANCELLED}),
    PickupStatus.CLAIMED: frozenset(
        {PickupStatus.PICKED_UP, PickupStatus.AVAILABLE, PickupStatus.CANCELLED}
    ),
    PickupStatus.PICKED_UP: frozenset({PickupStatus.DELIVERED}),
    PickupStatus.DELIVERED: frozenset(),
    PickupStatus.CANCELLED: frozenset(),
}


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def validate_status_transition(current: PickupStatus, target: PickupStatus) -> None:
    """Ensure a pickup status transition is permitted by the lifecycle state machine."""
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ConflictError(
            f"Cannot transition pickup from '{current.value}' to '{target.value}'."
        )


def _normalize_int_map(raw: dict[str, Any] | None) -> dict[str, int]:
    """Convert numeric values (including DynamoDB Decimals) into plain Python ints."""
    if not raw:
        return {}
    return {str(k): int(v) for k, v in raw.items()}


def _to_int(value: Any, default: int = 0) -> int:
    """Convert int or DynamoDB Decimal to Python int."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return int(value)
    return int(value)


@dataclass(frozen=True, slots=True)
class Location:
    """A donation collection centre or winter shelter."""

    location_id: str
    location_type: LocationType
    name: str
    area: str
    address: str
    contact_phone: str
    created_at: str
    needed_items: dict[str, int] = field(default_factory=dict)
    urgency: UrgencyLevel | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize location for JSON responses and DynamoDB storage."""
        data: dict[str, Any] = {
            "location_id": self.location_id,
            "location_type": self.location_type.value,
            "name": self.name,
            "area": self.area,
            "address": self.address,
            "contact_phone": self.contact_phone,
            "created_at": self.created_at,
        }
        if self.location_type == LocationType.SHELTER:
            data["needed_items"] = dict(self.needed_items)
            data["urgency"] = (self.urgency or UrgencyLevel.MEDIUM).value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Location:
        """Reconstruct a Location from a plain dict or DynamoDB item."""
        loc_type = LocationType(data["location_type"])
        raw_urgency = data.get("urgency")
        urgency = UrgencyLevel(raw_urgency) if raw_urgency else None
        return cls(
            location_id=str(data["location_id"]),
            location_type=loc_type,
            name=str(data["name"]),
            area=str(data["area"]),
            address=str(data["address"]),
            contact_phone=str(data["contact_phone"]),
            created_at=str(data["created_at"]),
            needed_items=_normalize_int_map(data.get("needed_items")),
            urgency=urgency,
        )


@dataclass(frozen=True, slots=True)
class Pickup:
    """A batch of winter donations coordinated from a centre to a shelter."""

    pickup_id: str
    centre_id: str
    centre_name: str
    centre_area: str
    shelter_id: str
    shelter_name: str
    shelter_area: str
    items: dict[str, int]
    total_units: int
    notes: str
    status: PickupStatus
    created_at: str
    version: int = 1
    volunteer_id: str | None = None
    volunteer_name: str | None = None
    claimed_at: str | None = None
    picked_up_at: str | None = None
    delivered_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize pickup for JSON responses and DynamoDB storage."""
        data: dict[str, Any] = {
            "pickup_id": self.pickup_id,
            "centre_id": self.centre_id,
            "centre_name": self.centre_name,
            "centre_area": self.centre_area,
            "shelter_id": self.shelter_id,
            "shelter_name": self.shelter_name,
            "shelter_area": self.shelter_area,
            "items": dict(self.items),
            "total_units": self.total_units,
            "notes": self.notes,
            "status": self.status.value,
            "created_at": self.created_at,
            "version": self.version,
        }
        # Omit optional claim/delivery fields when None so DynamoDB attribute_not_exists checks stay exact.
        optional_fields = {
            "volunteer_id": self.volunteer_id,
            "volunteer_name": self.volunteer_name,
            "claimed_at": self.claimed_at,
            "picked_up_at": self.picked_up_at,
            "delivered_at": self.delivered_at,
        }
        for key, value in optional_fields.items():
            if value is not None:
                data[key] = value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Pickup:
        """Reconstruct a Pickup from a plain dict or DynamoDB item."""
        items = _normalize_int_map(data.get("items"))
        return cls(
            pickup_id=str(data["pickup_id"]),
            centre_id=str(data["centre_id"]),
            centre_name=str(data["centre_name"]),
            centre_area=str(data["centre_area"]),
            shelter_id=str(data["shelter_id"]),
            shelter_name=str(data["shelter_name"]),
            shelter_area=str(data["shelter_area"]),
            items=items,
            total_units=_to_int(data.get("total_units"), sum(items.values())),
            notes=str(data.get("notes", "")),
            status=PickupStatus(data["status"]),
            created_at=str(data["created_at"]),
            version=_to_int(data.get("version"), 1),
            volunteer_id=data.get("volunteer_id"),
            volunteer_name=data.get("volunteer_name"),
            claimed_at=data.get("claimed_at"),
            picked_up_at=data.get("picked_up_at"),
            delivered_at=data.get("delivered_at"),
        )
