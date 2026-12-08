"""Asynchronous Python client for Vikunja."""


class VikunjaError(Exception):
    """Generic exception."""


class VikunjaConnectionError(VikunjaError):
    """Vikunja cannot be reached."""


class VikunjaAuthenticationError(VikunjaError):
    """Vikunja rejected the token."""


class VikunjaNotFoundError(VikunjaError):
    """The item does not exist."""
