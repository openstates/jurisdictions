"""Errors raised by the schema models."""


class OCDIdParsingError(Exception):
    """Raised when an error is encountered parsing an OCDid string."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
