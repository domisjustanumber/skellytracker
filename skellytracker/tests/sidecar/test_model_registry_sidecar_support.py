"""Tests for the sidecar-oriented additions to model_registry.resolve_model_path:
`expected_filename` (name override) and `expected_sha256` (integrity check).
No real network access — `requests.get` is mocked.
"""
from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from skellytracker.core.sessions.model_registry import ModelIntegrityError, ModelSource, resolve_model_path

MODULE = "skellytracker.core.sessions.model_registry"


def _fake_response(body: bytes) -> MagicMock:
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.headers = {"content-length": str(len(body))}
    resp.iter_content = MagicMock(return_value=[body])
    return resp


class TestExpectedFilename:
    def test_onnx_download_uses_expected_filename_not_url_tail(self, tmp_path: Path):
        body = b"fake-onnx-bytes"
        with patch("skellytracker.core.sessions.model_registry.requests.get", return_value=_fake_response(body)):
            path = resolve_model_path(
                ModelSource(url="https://example.com/upstream-name.onnx"),
                cache_dir=tmp_path,
                expected_filename="sidecar-declared-name.onnx",
            )
        assert path.name == "sidecar-declared-name.onnx"
        assert path.read_bytes() == body

    def test_zip_extraction_uses_expected_filename(self, tmp_path: Path):
        onnx_bytes = b"fake-onnx-inside-zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("upstream_internal_name.onnx", onnx_bytes)
        zip_bytes = buf.getvalue()

        with patch("skellytracker.core.sessions.model_registry.requests.get", return_value=_fake_response(zip_bytes)):
            path = resolve_model_path(
                ModelSource(url="https://example.com/checkpoint.zip"),
                cache_dir=tmp_path,
                expected_filename="sidecar-declared-name.onnx",
            )
        assert path.name == "sidecar-declared-name.onnx"
        assert path.read_bytes() == onnx_bytes


def _zip_of(onnx_bytes: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("model.onnx", onnx_bytes)
    return buf.getvalue()


class TestAtomicCacheWrite:
    def test_an_interrupted_extraction_leaves_no_file_in_the_cache(self, tmp_path: Path):
        def half_a_copy(source, target):
            target.write(source.read(4))
            raise KeyboardInterrupt

        with (
            patch(f"{MODULE}.requests.get", return_value=_fake_response(_zip_of(b"fake-onnx-inside-zip"))),
            patch(f"{MODULE}.shutil.copyfileobj", side_effect=half_a_copy),
            pytest.raises(KeyboardInterrupt),
        ):
            resolve_model_path(ModelSource(url="https://example.com/model.zip"), cache_dir=tmp_path)
        assert list(tmp_path.iterdir()) == []

    def test_an_interrupted_download_leaves_no_file_in_the_cache(self, tmp_path: Path):
        def half_a_body(chunk_size):
            yield b"half"
            raise KeyboardInterrupt

        response = _fake_response(b"")
        response.iter_content = half_a_body
        with patch(f"{MODULE}.requests.get", return_value=response), pytest.raises(KeyboardInterrupt):
            resolve_model_path(ModelSource(url="https://example.com/model.onnx"), cache_dir=tmp_path)
        assert list(tmp_path.iterdir()) == []

    @pytest.mark.parametrize("name", ["model.onnx", "model.zip"])
    def test_the_file_of_a_process_that_finished_first_is_used(self, tmp_path: Path, name: str):
        """Windows refuses to replace a file that another process has open."""
        body = b"fake-onnx-bytes"

        def refused(source, target):
            Path(target).write_bytes(body)
            raise PermissionError

        response = _fake_response(_zip_of(body) if name.endswith(".zip") else body)
        with patch(f"{MODULE}.requests.get", return_value=response), patch(f"{MODULE}.os.replace", side_effect=refused):
            path = resolve_model_path(ModelSource(url=f"https://example.com/{name}"), cache_dir=tmp_path)
        assert path.read_bytes() == body and list(tmp_path.iterdir()) == [path]

    def test_a_refused_replace_with_no_cached_file_raises(self, tmp_path: Path):
        with (
            patch(f"{MODULE}.requests.get", return_value=_fake_response(b"fake-onnx-bytes")),
            patch(f"{MODULE}.os.replace", side_effect=PermissionError),
            pytest.raises(PermissionError),
        ):
            resolve_model_path(ModelSource(url="https://example.com/model.onnx"), cache_dir=tmp_path)
        assert list(tmp_path.iterdir()) == []


class TestExpectedSha256:
    def test_matching_sha256_succeeds(self, tmp_path: Path):
        body = b"fake-onnx-bytes"
        digest = hashlib.sha256(body).hexdigest()
        with patch("skellytracker.core.sessions.model_registry.requests.get", return_value=_fake_response(body)):
            path = resolve_model_path(
                ModelSource(url="https://example.com/model.onnx"),
                cache_dir=tmp_path,
                expected_sha256=digest,
            )
        assert path.exists()

    def test_mismatched_sha256_raises_and_does_not_cache(self, tmp_path: Path):
        body = b"fake-onnx-bytes"
        wrong_digest = "0" * 64
        with patch("skellytracker.core.sessions.model_registry.requests.get", return_value=_fake_response(body)):
            with pytest.raises(ModelIntegrityError):
                resolve_model_path(
                    ModelSource(url="https://example.com/model.onnx"),
                    cache_dir=tmp_path,
                    expected_sha256=wrong_digest,
                )
        assert not (tmp_path / "model.onnx").exists()

    def test_sha256_check_skipped_when_not_provided(self, tmp_path: Path):
        body = b"fake-onnx-bytes"
        with patch("skellytracker.core.sessions.model_registry.requests.get", return_value=_fake_response(body)):
            path = resolve_model_path(ModelSource(url="https://example.com/model.onnx"), cache_dir=tmp_path)
        assert path.exists()

    def test_local_path_source_ignores_expected_filename_and_sha256(self, tmp_path: Path):
        local_file = tmp_path / "local.onnx"
        local_file.write_bytes(b"local-bytes")
        path = resolve_model_path(
            ModelSource(local_path=str(local_file)),
            expected_filename="ignored.onnx",
            expected_sha256="ignored",
        )
        assert path == local_file
