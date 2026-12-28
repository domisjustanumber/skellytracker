"""A run needs only the files of the precision that it uses (decision 7QKD item 7)."""
from skellytracker.core.library import read_library
from skellytracker.core.pipelines import (
    list_pipeline_offers,
    load_pipeline,
    plan_pipeline_download,
    plan_run_download,
)
from skellytracker.tests.library.conftest import HOLISTIC, STANDARD, pipeline, put


def precisions(plan):
    return sorted({item.precision for item in plan.items})


def needs_download(key):
    return next(offer.needs_download for offer in list_pipeline_offers() if offer.key == key)


def test_a_download_gets_each_precision_and_a_run_needs_one(downloads):
    config = load_pipeline(STANDARD)
    assert precisions(plan_pipeline_download(config)) == ["fp16", "fp32"]
    assert precisions(plan_run_download(config, execution_provider="cpu")) == ["fp32"]
    assert precisions(plan_run_download(config, execution_provider="cuda")) == ["fp16"]
    assert precisions(plan_run_download(config, execution_provider="cuda", precision="fp32")) == ["fp32"]
    assert precisions(plan_run_download(config, execution_provider="nothing")) == ["fp16", "fp32"]
    assert needs_download(STANDARD)


def test_a_deleted_precision_stops_only_a_run_that_uses_it(downloads):
    put([file for file in pipeline(read_library(), STANDARD).files if "fp16" in file])
    config = load_pipeline(STANDARD)
    assert not plan_run_download(config, execution_provider="cuda").items and not needs_download(STANDARD)
    assert precisions(plan_run_download(config, execution_provider="cpu")) == ["fp32"]


def test_a_pipeline_with_no_onnx_model_needs_its_task_file(downloads):
    config = load_pipeline(HOLISTIC)
    assert [item.key for item in plan_run_download(config).items] == ["mediapipe-holistic"] and needs_download(HOLISTIC)
    put(pipeline(read_library(), HOLISTIC).files)
    assert not plan_run_download(config).items and not needs_download(HOLISTIC)
