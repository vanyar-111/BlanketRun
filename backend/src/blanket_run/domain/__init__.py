"""Domain layer: entities, state transitions, validation, and typed errors."""

from blanket_run.domain.errors import (
    BlanketRunError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from blanket_run.domain.models import (
    ALLOWED_STATUS_TRANSITIONS,
    Location,
    LocationType,
    Pickup,
    PickupStatus,
    UrgencyLevel,
    utc_now_iso,
    validate_status_transition,
)
from blanket_run.domain.validators import (
    validate_claim_pickup_payload,
    validate_create_location_payload,
    validate_create_pickup_payload,
    validate_items_map,
    validate_update_pickup_status_payload,
    validate_update_shelter_needs_payload,
)

__all__ = [
    "ALLOWED_STATUS_TRANSITIONS",
    "BlanketRunError",
    "ConflictError",
    "ForbiddenError",
    "Location",
    "LocationType",
    "NotFoundError",
    "Pickup",
    "PickupStatus",
    "UrgencyLevel",
    "ValidationError",
    "utc_now_iso",
    "validate_claim_pickup_payload",
    "validate_create_location_payload",
    "validate_create_pickup_payload",
    "validate_items_map",
    "validate_status_transition",
    "validate_update_pickup_status_payload",
    "validate_update_shelter_needs_payload",
]
