"""Let the tests import the tools of this repository, for example `skellyspecs_pin`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
