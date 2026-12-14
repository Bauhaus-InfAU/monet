"""Errors that are shown to the user as they are."""


class MonetError(Exception):
    """Something the user can put right. Nothing was sent."""
    exit_code = 2


class NeedsYes(MonetError):
    """The run costs enough to ask first."""
    exit_code = 3


class ApiFailed(MonetError):
    """Google did not deliver an image."""
    exit_code = 4
