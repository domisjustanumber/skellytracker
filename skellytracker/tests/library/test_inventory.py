"""The list of everything that an application downloaded or can download (decision 7QKD item 5), with no network."""
import subprocess
import sys

import yaml

from skellytracker.core.detectors import add_model_source, set_online
from skellytracker.core.detectors.models.catalog import scan_sidecar_roots
from skellytracker.core.library import read_library
from skellytracker.core.model_spec import artifacts
from skellytracker.core.pipelines import export_pipeline, load_pipeline, save_pipeline
from skellytracker.tests.library.conftest import (
    HIGH_RES,
    HOLISTIC,
    RTMW,
    STANDARD,
    YOLOX,
    files,
    pipeline,
    put,
)


def fp(ids, precision):
    return [file for file in ids if precision in file]


def test_the_list_of_an_empty_folder_gives_the_size_of_each_download_and_the_licenses(downloads):
    library = read_library()
    standard = pipeline(library, STANDARD)
    assert standard.models == (YOLOX, RTMW) and len(standard.files) == 4 and not standard.ready and standard.is_default
    assert (standard.commercial_use, standard.training) == ("allowed", "non-commercial")
    known = files(library)
    assert sum(known[file].bytes for file in standard.files) == 495_511_222
    assert all(known[file].place is None and known[file].downloadable for file in standard.files)
    rtmw = next(model for model in library.models if model.id == RTMW)
    assert (rtmw.point_count, len(rtmw.files), rtmw.used_by) == (133, 6, (STANDARD, HIGH_RES))
    assert {model.id: model.takes_boxes for model in library.models if model.id in (YOLOX, RTMW)} == {YOLOX: False, RTMW: True}
    assert next(data for data in rtmw.license.datasets if data.name == "CrowdPose").note
    holistic = pipeline(library, HOLISTIC)
    assert (known[holistic.files[0]].bytes, holistic.commercial_use, holistic.training) == (13_683_609, "allowed", "unknown")
    assert not downloads.exists()  # the list writes nothing in the folder


def test_a_pipeline_is_ready_when_each_model_has_the_same_precision(downloads):
    standard = pipeline(read_library(), STANDARD)
    put(fp(standard.files, "fp16"))
    assert pipeline(read_library(), STANDARD).ready
    for file in fp(standard.files, "fp16"):
        if "rtmw" in file:
            files(read_library())[file].path.unlink()
            put([file.replace("fp16", "fp32")])
    assert not pipeline(read_library(), STANDARD).ready


def test_the_place_tells_a_download_from_a_file_of_the_user_and_a_file_of_the_installer(downloads, tmp_path, monkeypatch):
    fp16, fp32 = sorted(file for file in pipeline(read_library(), STANDARD).files if "yolox" in file)
    put([fp16])
    put([fp32], downloaded=False)
    known = files(read_library())
    assert (known[fp16].place, known[fp32].place, known[fp16].bytes) == ("downloaded", "own", 5)
    known[fp16].path.write_bytes(b"the user put an other file in its place")
    assert files(read_library())[fp16].place == "own"
    monkeypatch.setenv(artifacts.BUNDLE_VARIABLE, str(tmp_path / "bundled"))
    bundled = tmp_path / "bundled" / known[fp16].path.relative_to(downloads / "models")
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"model")
    assert (files(read_library())[fp16].place, files(read_library())[fp16].path) == ("bundled", bundled)


def test_a_model_of_a_stopped_repository_is_in_the_list_only_when_a_file_is_present(downloads):
    source = add_model_source("lab", repository="owner/name", experimental=True)
    data = export_pipeline(load_pipeline(STANDARD)) | {"pipeline_id": "lab-body", "name": "Lab", "source": {"name": "lab", "version": "1.0.0"}}
    file = source.root / "pipelines" / "lab-body.pipeline.yaml"
    file.parent.mkdir(parents=True)
    file.write_text(yaml.safe_dump(data), encoding="utf-8")
    lab = pipeline(read_library(), "lab-body@lab")
    assert (lab.made_by_user, lab.experimental, lab.source, lab.own_file) == (True, True, "lab", None)
    assert [(item.address, item.experimental) for item in read_library().sources] == [("https://huggingface.co/owner/name", True)]
    set_online(False)
    library = read_library()
    assert "lab-body@lab" not in [item.key for item in library.pipelines] and not library.online and len(library.pipelines) == 4


def test_a_pipeline_that_the_user_saved_names_its_own_file(downloads):
    data = export_pipeline(load_pipeline(STANDARD)) | {"pipeline_id": "mine", "name": "Mine", "source": {"name": "user", "version": "1.0.0"}}
    saved = save_pipeline(data)
    assert pipeline(read_library(), saved.key).own_file == saved.path == downloads / "pipelines" / "mine.pipeline.yaml"


def test_a_model_that_the_user_put_there_names_its_own_file(downloads):
    packaged = next(sidecar for sidecar in scan_sidecar_roots() if sidecar.key == "yolox-person@openmmlab-exporter")
    file = downloads / "models" / "mine" / packaged.path.name
    file.parent.mkdir(parents=True)
    file.write_text(packaged.path.read_text(encoding="utf-8").replace("1.1.1-alpha.1", "9.0.0"), encoding="utf-8")
    models = {model.id: model for model in read_library().models}
    assert (models[f"{packaged.key}==9.0.0"].own_file, models[YOLOX].own_file) == (file, None)


def test_the_list_loads_no_runtime_of_a_model():
    code = "import sys, skellytracker.core.library as l; l.read_library(); print({'onnxruntime', 'mediapipe'} & set(sys.modules))"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True).stdout.strip() == "set()"  # noqa: S603
