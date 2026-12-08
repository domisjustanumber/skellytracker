"""The watch for a Windows wheel of the AMD GPU EP (decision X08T item 7)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "check_amd_wheel.py"
spec = importlib.util.spec_from_file_location("check_amd_wheel", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

WINDOWS = "onnxruntime_ep_amdgpu-1.0.0-cp313-cp313-win_amd64.whl"
LINUX = "onnxruntime_ep_amdgpu-1.0.0-cp313-cp313-manylinux_2_28_x86_64.whl"


def record(*names: str) -> bytes:
    return json.dumps({"releases": {"1.0.0": [{"filename": name} for name in names]}}).encode()


def page(*names: str) -> bytes:
    return "".join(f'<a href="{name}">{name}</a><br/>' for name in names).encode()


def sources(pypi: bytes | None, index: bytes | None):
    return lambda url: pypi if url == tool.PYPI_RECORD else index


def test_the_index_page_is_the_package_page_of_the_amd_index_of_pyproject():
    assert tool.index_page() == "https://stable.repo.amd.com/rocm/onnxruntime/whl-next/onnxruntime-ep-amdgpu/"


@pytest.mark.parametrize(
    ("pypi", "index", "expected"),
    [
        (record("onnxruntime_ep_amdgpu-0.0.0-py3-none-any.whl", "onnxruntime_ep_amdgpu-0.0.0.tar.gz"), None, []),
        (record(LINUX), page(LINUX), []),
        (record(WINDOWS, LINUX), None, [WINDOWS]),
        (None, page(LINUX, WINDOWS), [WINDOWS]),
        (record(WINDOWS), page(WINDOWS), [WINDOWS]),
    ],
)
def test_only_a_win_amd64_wheel_of_a_source_is_found(pypi, index, expected):
    assert tool.windows_wheels(sources(pypi, index)) == expected


def test_main_writes_the_result_for_the_workflow_and_exits_2_when_a_source_fails(tmp_path, monkeypatch, capsys):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(tool, "http_get", sources(record(WINDOWS), None))
    assert tool.main() == 0
    assert output.read_text(encoding="utf-8") == "found=true\n"
    assert WINDOWS in capsys.readouterr().out

    def fail(url):
        raise OSError("no network")

    monkeypatch.setattr(tool, "http_get", fail)
    assert tool.main() == 2
    assert output.read_text(encoding="utf-8") == "found=true\n"
