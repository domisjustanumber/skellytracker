"""The values of this repository in ``kit.toml`` keep the checks that the old tools of this repository had (ADR-Q1NY).

Before the two-way kit sync, ``check_private_data.py`` and ``check_links.py`` held these values as
constants, and their tests checked them. The kit tests do not check the values of this repository.
The proposal records and their skipped folder moved to the repository skellyspecs (ADR-2DJ8).
"""

from __future__ import annotations

import check_private_data as cpd


def test_the_project_address_is_allowed() -> None:
    """The public contact address of the project passes the private-data check (decision 0030)."""
    at = "@"
    assert [f.kind for f in cpd.scan_text("doc.md", "info" + at + "freemocap.org\n", [])] == []
