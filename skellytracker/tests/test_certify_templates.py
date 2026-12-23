"""The two lists of the JPEG reason codes agree.

The suite `certify-reports` of skellyspecs checks `certify-templates.toml` and its entry for each code
(`test_skellyspecs.py`).
"""

from skellytracker.tests.spec.spec_adapter import PACKAGE, jpeg_reasons, table_codes


def test_the_lists_of_codes_agree() -> None:
    """The JPEG table of `REASON_CODES.md` and the tuple `REASONS` hold the same codes."""
    text = (PACKAGE / "REASON_CODES.md").read_text(encoding="utf-8")
    assert table_codes(text, "## Reason codes of the JPEG certification", False) == jpeg_reasons()
