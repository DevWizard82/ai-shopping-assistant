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
