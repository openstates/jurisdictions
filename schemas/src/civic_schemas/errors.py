"""Errors raised by the schema models."""

from uuid import UUID


class OCDIdParsingError(ValueError):
    """Raised when an error is encountered parsing an OCDid string."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class IdMismatchError(ValueError):
    """Raised when a record's ``id`` is not the id its key fields give.

    This happens when a key field (an OCD ID, a name, a label) was changed and
    the old ``id`` kept. Remove the ``id`` to derive the new one, and keep the
    old one in ``identifiers`` if other records point at it.
    """

    def __init__(self, model: str, given: UUID | None, expected: UUID):
        super().__init__(
            f"{model} id does not match its key fields: it is {given}, and its "
            f"key fields give {expected}. Remove the id to derive it again."
        )
        self.given = given
        self.expected = expected
