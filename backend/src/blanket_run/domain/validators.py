"""Input validation and normalization helpers for API payloads."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, TypeVar

from blanket_run.domain.errors import ValidationError
from blanket_run.domain.models import LocationType, PickupStatus, UrgencyLevel

EnumT = TypeVar("EnumT", bound=StrEnum)

_PHONE_PATTERN = re.compile(r"^[0-9+\-() ]{7,20}$")
_MAX_ITEMS_PER_BATCH = 10_000


def require_dict(payload: Any, context: str = "request body") -> dict[str, Any]:
    """Ensure the decoded payload is a JSON object."""
    if not isinstance(payload, dict):
        raise ValidationError(f"{context} must be a JSON object.")
    return payload


def require_non_empty_str(
    value: Any,
    field_name: str,
    *,
    max_length: int = 120,
) -> str:
    """Validate that a field is a non-empty string within max_length."""
    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"'{field_name}' must not be empty.")
    if len(cleaned) > max_length:
        raise ValidationError(
            f"'{field_name}' must be at most {max_length} characters."
        )
    return cleaned


def optional_str(
    value: Any,
    field_name: str,
    *,
    max_length: int = 300,
) -> str:
    """Validate an optional string field, returning empty string when omitted."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string.")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValidationError(
            f"'{field_name}' must be at most {max_length} characters."
        )
    return cleaned


def validate_phone(value: Any, field_name: str = "contact_phone") -> str:
    """Validate a contact phone number string."""
    cleaned = require_non_empty_str(value, field_name, max_length=20)
    if not _PHONE_PATTERN.fullmatch(cleaned):
        raise ValidationError(
            f"'{field_name}' must contain 7-20 valid phone characters (digits, +, -, spaces, parentheses)."
        )
    return cleaned


def validate_enum(value: Any, enum_cls: type[EnumT], field_name: str) -> EnumT:
    """Parse and validate a string against a StrEnum (case-insensitive)."""
    cleaned = require_non_empty_str(value, field_name, max_length=40).upper()
    try:
        return enum_cls(cleaned)
    except ValueError as exc:
        allowed = ", ".join(member.value for member in enum_cls)
        raise ValidationError(
            f"Invalid '{field_name}': '{value}'. Allowed values: {allowed}."
        ) from exc


def validate_items_map(
    raw_items: Any,
    field_name: str = "items",
    *,
    allow_empty: bool = False,
) -> dict[str, int]:
    """Validate a mapping of winter item names to positive integer quantities."""
    if not isinstance(raw_items, dict):
        raise ValidationError(f"'{field_name}' must be an object mapping item names to quantities.")
    if not allow_empty and len(raw_items) == 0:
        raise ValidationError(f"'{field_name}' must include at least one item.")

    normalized: dict[str, int] = {}
    for raw_key, raw_qty in raw_items.items():
        key = require_non_empty_str(raw_key, f"{field_name} key", max_length=40).lower()
        if key in normalized:
            raise ValidationError(f"Duplicate item key '{key}' in '{field_name}'.")
        # In Python, bool subclasses int (isinstance(True, int) is True), so reject booleans explicitly.
        if isinstance(raw_qty, bool) or not isinstance(raw_qty, int):
            raise ValidationError(f"Quantity for '{key}' must be an integer.")
        if raw_qty < 1 or raw_qty > _MAX_ITEMS_PER_BATCH:
            raise ValidationError(
                f"Quantity for '{key}' must be between 1 and {_MAX_ITEMS_PER_BATCH}."
            )
        normalized[key] = raw_qty

    return normalized


def validate_create_location_payload(payload: Any) -> dict[str, Any]:
    """Validate input for creating a collection centre or shelter."""
    data = require_dict(payload)
    location_type = validate_enum(data.get("location_type"), LocationType, "location_type")
    name = require_non_empty_str(data.get("name"), "name", max_length=100)
    area = require_non_empty_str(data.get("area"), "area", max_length=80)
    address = require_non_empty_str(data.get("address"), "address", max_length=200)
    contact_phone = validate_phone(data.get("contact_phone"))

    result: dict[str, Any] = {
        "location_type": location_type,
        "name": name,
        "area": area,
        "address": address,
        "contact_phone": contact_phone,
        "needed_items": {},
        "urgency": None,
    }

    if location_type == LocationType.SHELTER:
        raw_needs = data.get("needed_items")
        result["needed_items"] = (
            validate_items_map(raw_needs, "needed_items", allow_empty=True)
            if raw_needs is not None
            else {}
        )
        raw_urgency = data.get("urgency")
        result["urgency"] = (
            validate_enum(raw_urgency, UrgencyLevel, "urgency")
            if raw_urgency is not None
            else UrgencyLevel.MEDIUM
        )

    return result


def validate_update_shelter_needs_payload(payload: Any) -> dict[str, Any]:
    """Validate input for updating a shelter's winter supply needs and urgency."""
    data = require_dict(payload)
    needed_items = validate_items_map(data.get("needed_items"), "needed_items", allow_empty=True)
    urgency = validate_enum(data.get("urgency"), UrgencyLevel, "urgency")
    return {
        "needed_items": needed_items,
        "urgency": urgency,
    }


def validate_create_pickup_payload(payload: Any) -> dict[str, Any]:
    """Validate input for creating a donation pickup batch at a collection centre."""
    data = require_dict(payload)
    centre_id = require_non_empty_str(data.get("centre_id"), "centre_id", max_length=64)
    shelter_id = require_non_empty_str(data.get("shelter_id"), "shelter_id", max_length=64)
    if centre_id == shelter_id:
        raise ValidationError("'centre_id' and 'shelter_id' must be different locations.")

    items = validate_items_map(data.get("items"), "items", allow_empty=False)
    notes = optional_str(data.get("notes"), "notes", max_length=300)
    return {
        "centre_id": centre_id,
        "shelter_id": shelter_id,
        "items": items,
        "notes": notes,
    }


def validate_claim_pickup_payload(payload: Any) -> dict[str, Any]:
    """Validate input for a volunteer claiming an available pickup."""
    data = require_dict(payload)
    volunteer_id = require_non_empty_str(data.get("volunteer_id"), "volunteer_id", max_length=64)
    volunteer_name = require_non_empty_str(
        data.get("volunteer_name"), "volunteer_name", max_length=80
    )
    return {
        "volunteer_id": volunteer_id,
        "volunteer_name": volunteer_name,
    }


def validate_update_pickup_status_payload(payload: Any) -> dict[str, Any]:
    """Validate input for advancing or releasing a pickup's status."""
    data = require_dict(payload)
    target_status = validate_enum(data.get("status"), PickupStatus, "status")
    actor_id = require_non_empty_str(data.get("actor_id"), "actor_id", max_length=64)
    return {
        "status": target_status,
        "actor_id": actor_id,
    }
