"""Typed domain exceptions mapped to HTTP status codes by Lambda handlers."""


class BlanketRunError(Exception):
    """Base application error carrying a stable error code and HTTP status."""

    http_status: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class ValidationError(BlanketRunError):
    """Raised when caller input fails schema or business validation."""

    http_status = 400
    code = "VALIDATION_ERROR"


class ForbiddenError(BlanketRunError):
    """Raised when an actor attempts an action they do not own or are barred from."""

    http_status = 403
    code = "FORBIDDEN"


class NotFoundError(BlanketRunError):
    """Raised when a requested location or pickup does not exist."""

    http_status = 404
    code = "NOT_FOUND"


class ConflictError(BlanketRunError):
    """Raised when a concurrent update or invalid state transition occurs."""

    http_status = 409
    code = "CONFLICT"
