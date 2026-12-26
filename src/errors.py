from civic_schemas.errors import OCDIdParsingError

__all__ = ["OCDIdParsingError"]


class Error(Exception):
    """Base class for other exceptions"""


class APIRetryError(Error):
    """
    Raised when an  API returns an error due to timeout, exceeded
    rate limit or other type of error that can be retried.
    """

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class UnexpectedContentError(Error):
    """
    Raised when the downloaded content is not in the expected format.
    For example, when HTML is returned instead of CSV or JSON.
    """

    def __init__(self, message, url: str | None = None, content_type: str | None = None):
        super().__init__(message)
        self.message = message
        self.url = url
        self.content_type = content_type


class DownloaderNotInitializedError(Error):
    """
    Raised when attempting to use AsyncDownloader methods without
    entering the async context manager.
    """

    def __init__(
        self, message="AsyncDownloader must be used with 'async with' statement"
    ):
        super().__init__(message)
        self.message = message


class CacheError(Error):
    """
    Raised when there are issues reading from or writing to the ETag cache.
    """

    def __init__(self, message, cache_path: str | None = None):
        super().__init__(message)
        self.message = message
        self.cache_path = cache_path


class OCDidNotFoundError(Error):
    """
    Raised when an OCD Id is not found. Allows the OCDid to be passed as the message.
    """

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class SnapshotError(Error):
    """Base class for errors raised by the source snapshot layer."""

    def __init__(self, message, path: str | None = None):
        super().__init__(message)
        self.message = message
        self.path = path


class SnapshotIntegrityError(SnapshotError):
    """
    Raised when a snapshot file's bytes do not match the checksum or size
    recorded for it, or when a fetch returns no content to record.
    """

    def __init__(
        self,
        message,
        path: str | None = None,
        expected: str | None = None,
        actual: str | None = None,
    ):
        super().__init__(message, path=path)
        self.expected = expected
        self.actual = actual


class SnapshotMetadataError(SnapshotError):
    """
    Raised when a snapshot's metadata sidecar is missing, unreadable, or
    does not describe the file it sits next to.
    """


class SourceLicenseError(Error):
    """Raised when a source the pipeline reads has no license recorded for it."""

    def __init__(self, message, source: str):
        super().__init__(message)
        self.message = message
        self.source = source
