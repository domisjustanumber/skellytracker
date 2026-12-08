#!/usr/bin/env python3
"""Find a Windows wheel of the AMD GPU EP (decision X08T item 7).

Usage::

    python tools/check_amd_wheel.py

The tool reads the PyPI record of ``onnxruntime-ep-amdgpu`` and the page of that package on the
wheel index ``amd-ort`` of ``pyproject.toml``. It prints the name of each wheel file with the
platform tag ``win_amd64``. When the variable ``GITHUB_OUTPUT`` is set, it also writes
``found=true`` or ``found=false`` to that file.

The workflow ``.github/workflows/amd-wheel-watch.yml`` runs the tool one time each week, with the
code of ``development``. The workflow opens one issue in the upstream repository when the tool
finds a wheel. An AMD pack and an offline installer for Windows are then possible.

The tool exits 0 when it read the two sources, with a wheel or with no wheel. A page that does not
exist (HTTP 404) is a source with no wheel. The tool exits 2 when a source gives a different error,
because then it checked nothing. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

PACKAGE = "onnxruntime-ep-amdgpu"
INDEX = "amd-ort"
PYPI_RECORD = f"https://pypi.org/pypi/{PACKAGE}/json"
PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
WHEEL = re.compile(r"[\w.+%-]+-win_amd64\.whl")


def http_get(url: str) -> bytes | None:
    """The body of an https URL. `None` when the URL does not exist (HTTP 404)."""
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - https only, checked above
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def index_page(pyproject: Path = PYPROJECT) -> str:
    """The URL of the page of the package on the wheel index of AMD."""
    indexes = tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["uv"]["index"]
    (url,) = [index["url"] for index in indexes if index["name"] == INDEX]
    return f"{url.rstrip('/')}/{PACKAGE}/"


def windows_wheels(get: Callable[[str], bytes | None] = http_get, pyproject: Path = PYPROJECT) -> list[str]:
    """The names of the ``win_amd64`` wheel files of the PyPI record and of the index page, in order, each one time."""
    names: list[str] = []
    record = get(PYPI_RECORD)
    if record is not None:
        releases = json.loads(record)["releases"]
        names += [file["filename"] for files in releases.values() for file in files]
    page = get(index_page(pyproject))
    if page is not None:
        names += re.findall(r">([^<>]+\.whl)<", page.decode("utf-8"))
    return sorted({name for name in names if WHEEL.fullmatch(name)})


def main() -> int:
    try:
        found = windows_wheels(http_get)
    except (OSError, ValueError, KeyError) as error:
        print(f"check_amd_wheel: no result: {error}", file=sys.stderr)
        return 2
    for name in found:
        print(name)
    if not found:
        print(f"No win_amd64 wheel of {PACKAGE}.")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"found={'true' if found else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
