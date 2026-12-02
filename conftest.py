"""Let the tests import the spec tools of the sibling checkout `../skellyspecs` (ADR-2DJ8; ADR-S008).

The doc tests import the moved tools, for example `intake_bundle`, and the helpers of the moved
tests, for example `test_examples`. The folders of the sibling come last on the path, so a file of
this repository with the same name still wins.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import skellyspecs_pin  # noqa: E402

skellyspecs_pin.use_spec_tools("tests")
