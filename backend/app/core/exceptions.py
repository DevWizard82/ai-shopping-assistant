class NotFoundError(Exception):
    """Raised when a requested resource does not exist."""


class ConflictError(Exception):
    """Raised when an operation conflicts with existing data."""


class BusinessRuleError(Exception):
    """Raised when a business rule is violated."""


class UnauthorizedError(Exception):
    """Raised when authentication is required or invalid."""


class ForbiddenError(Exception):
    """Raised when a user lacks permission to perform an operation."""


class RateLimitError(Exception):
    """Raised when a request exceeds an application rate limit."""

    def __init__(
        self,
        message: str,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class ServiceUnavailableError(Exception):
    """Raised when an optional external integration is not configured or down."""
