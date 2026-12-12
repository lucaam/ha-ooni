"""Errors of the Ooni Connect protocol."""


class BaseError(Exception):
    """Base of the errors of the library."""


class DecodeError(BaseError):
    """A packet could not be decoded."""


class WriteFailed(BaseError):  # noqa: N818 (public name of the library)
    """A write to the device failed."""
