"""The pipelines of an online repository in the menu of an application (decision 7QKD), with no network."""
import pytest
import yaml

from skellytracker.core.detectors import (
    add_model_source,
    set_online,
    update_model_source,
)
from skellytracker.core.detectors.models import source_refresh
from skellytracker.core.pipelines import (
    export_pipeline,
    list_pipeline_offers,
    load_pipeline,
    offers,
    refresh_pipeline_offers,
)

KEY = "lab-body@lab"


@pytest.fixture
def root(tmp_path, monkeypatch, no_package_models):
    """A user root, with a repository of the user that holds one pipeline whose ONNX files are absent."""
    monkeypatch.setenv("SKELLYTRACKER_MODEL_CACHE", str(tmp_path / "cache"))
    root = tmp_path / "user"
    source = add_model_source("lab", repository="owner/name", experimental=True, user_root=root)
    data = export_pipeline(load_pipeline("yolox-rtmw-wholebody@skellytracker")) | {
        "pipeline_id": "lab-body", "name": "Lab body", "source": {"name": "lab", "version": "1.0.0"}}
    file = source.root / "pipelines" / "lab-body.pipeline.yaml"
    file.parent.mkdir(parents=True)
    file.write_text(yaml.safe_dump(data), encoding="utf-8")
    return root


def offer(root):
    return next((offer for offer in list_pipeline_offers(root) if offer.key == KEY), None)


def test_the_experimental_label_comes_from_the_source_and_not_from_its_name(root):
    assert (offer(root).experimental, offer(root).made_by_user, offer(root).needs_download) == (True, True, True)
    update_model_source("lab", experimental=False, user_root=root)
    assert not offer(root).experimental


def test_a_stopped_repository_offers_only_what_is_on_the_computer(root, monkeypatch):
    update_model_source("lab", enabled=False, user_root=root)
    assert offer(root) is None
    update_model_source("lab", enabled=True, user_root=root)
    set_online(False, root)
    assert offer(root) is None and len(list_pipeline_offers(root)) == 4  # the built-in ones stay
    monkeypatch.setattr(offers, "plan_pipeline_download", lambda *_, **__: type("Plan", (), {"items": ()}))
    assert offer(root) is not None


def test_a_wanted_pipeline_that_is_absent_checks_each_repository_and_gives_the_reason(root, monkeypatch):
    def fail(url):
        raise OSError("no network")

    monkeypatch.setattr(source_refresh, "http_get", fail)
    assert refresh_pipeline_offers(root, wanted=KEY) is None
    assert refresh_pipeline_offers(root, wanted="other@lab").count("no network") == 3
    set_online(False, root)
    assert "repositories are off" in refresh_pipeline_offers(root, wanted="other@lab")
    assert refresh_pipeline_offers(root) is None
