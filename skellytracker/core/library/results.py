"""How a change of the downloads ends: `RemovalResult`, or a `LibraryError` with a sentence for the user."""
from __future__ import annotations

from dataclasses import dataclass

IN_USE = "in-use"
NOT_REMOVED = "not-removed"


class LibraryError(ValueError):
    """The change is not possible. The message is a sentence for the user."""


@dataclass(frozen=True)
class RemovalResult:
    removed: tuple[str, ...]
    """The names of the files and the keys of the EPs that are gone."""
    freed_bytes: int
    failed: tuple[tuple[str, str], ...] = ()
    """The name of each one that stays, with `in-use` when an open application uses it, else `not-removed`."""


__all__ = ["IN_USE", "NOT_REMOVED", "LibraryError", "RemovalResult"]
