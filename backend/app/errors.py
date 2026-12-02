"""Domain errors. Services raise these; main.py turns them into HTTP responses."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFound(DomainError):
    status_code = 404


class Conflict(DomainError):
    status_code = 409


class InsufficientStock(Conflict):
    """Raised when an order or adjustment would push stock below zero."""
