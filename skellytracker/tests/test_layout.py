"""`core/legacy/` can be deleted later only when current code does not use it."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
MAY_NAME_LEGACY = {
    "__main__.py",  # the demos
    "core/__init__.py", "core/detectors/__init__.py",  # the public names of the older `Tracker`
    "core/detectors/models/catalog.py",  # the class names of the MediaPipe entries, as text
}


def test_only_the_listed_files_name_the_legacy_code() -> None:
    found = {
        name for path in PACKAGE.rglob("*.py")
        if not (name := path.relative_to(PACKAGE).as_posix()).startswith(("core/legacy/", "tests/", "examples/"))
        and "core.legacy" in path.read_text(encoding="utf-8")
    }
    assert found == MAY_NAME_LEGACY
