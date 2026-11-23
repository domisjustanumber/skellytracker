"""The values of this repository in ``kit.toml`` keep the checks that the old tools of this repository had (ADR-Q1NY).

Before the two-way kit sync, ``check_private_data.py`` and ``check_links.py`` held these values as
constants, and their tests checked them. The kit tests do not check the values of this repository.
"""

from __future__ import annotations

from pathlib import Path

import check_private_data as cpd
from check_links import markdown_files


def test_the_project_address_is_allowed() -> None:
    """The public contact address of the project passes the private-data check (decision 0030)."""
    at = "@"
    assert [f.kind for f in cpd.scan_text("doc.md", "info" + at + "freemocap.org\n", [])] == []


def test_proposal_records_are_skipped(tmp_path: Path) -> None:
    """A proposal record is a frozen byte copy, so the link check skips it, except its README.md (decision 1HKJ)."""
    records = tmp_path / "specs" / "model-sidecar" / "proposals"
    (records / "slug").mkdir(parents=True)
    for doc in (records / "README.md", records / "slug" / "proposal.md"):
        doc.write_text("[gone](gone.md)\n", encoding="utf-8")
    assert markdown_files(tmp_path) == [records / "README.md"]
