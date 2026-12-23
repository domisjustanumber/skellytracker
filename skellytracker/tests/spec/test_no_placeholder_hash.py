"""The placeholder hash of the examples is valid only in skellyspecs (V-common.sizes_and_artifacts-11)."""

from skellytracker.tests.spec.spec_adapter import PACKAGE


def test_no_file_of_the_package_holds_the_placeholder() -> None:
    files = [path for pattern in ("*.yaml", "*.yml") for path in PACKAGE.rglob(pattern)]
    assert files
    assert not [path.relative_to(PACKAGE).as_posix() for path in files if "0" * 64 in path.read_text(encoding="utf-8")]
