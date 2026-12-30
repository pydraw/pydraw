class PydrawError(Exception):
    """Base exception for errors raised by the public pyDraw API."""


class InvalidArgumentError(PydrawError, ValueError):
    """An argument has an invalid type, value or format."""


class UnsupportedError(PydrawError):
    """The object or backend does not support the requested operation."""
