"""The targets of each EP on a host: its GPUs, the chip for `coreml`, or none."""

import dataclasses

import pytest

from skellytracker.core import eps
from skellytracker.core.eps import catalog as catalog_module
from skellytracker.core.eps import (
    exits,
    recommendation,
    session,
    state,
    store,
    verification,
)
from skellytracker.core.eps.targets import target_of, targets
from skellytracker.core.errors import EpUnavailableError
from skellytracker.core.pipelines._runtime import sessions
from skellytracker.tests.hw_fakes import GIB, gpu, host

SMALL, LARGE = gpu(), gpu(vram=24 * GIB, bus="0000:02:00.0", device_id=0x2684)
INTEL = gpu("intel", cc=None, vram=None, bus="0000:00:02.0", device_id=0xA780)
PC = host(SMALL, LARGE, INTEL)
MAC = dataclasses.replace(host(os_name="Darwin", arch="arm64"), cpu_name="Apple M2 Pro")


@pytest.mark.parametrize(("tag", "system", "key", "expected"), [
    ("win_amd64", PC, "cuda", ["gpu:10de:2684:0", "gpu:10de:2484:0"]),  # the most VRAM first
    ("win_amd64", PC, "directml", ["gpu:10de:2684:0", "gpu:10de:2484:0", "gpu:8086:a780:0"]),
    ("win_amd64", PC, "amdgpu", []),
    ("win_amd64", PC, "coreml", []),
    ("win_amd64", PC, "cpu", []),
    ("macosx_arm64", MAC, "coreml", ["chip:apple-m2-pro"]),
    ("macosx_arm64", MAC, "amdgpu", []),  # an EP with no pack on this platform does not run on the chip
    ("macosx_arm64", MAC, "directml", []),
])
def test_the_targets_of_an_ep(monkeypatch, tag, system, key, expected):
    monkeypatch.setattr(catalog_module, "platform_tag", lambda: tag)
    assert [target.check_key for target in targets(eps.load_catalog(), key, system)] == expected


def test_the_target_of_a_device_key(monkeypatch):
    monkeypatch.setattr(catalog_module, "platform_tag", lambda: "win_amd64")
    catalog = eps.load_catalog()
    assert target_of(catalog, "cuda", PC).unit == LARGE and target_of(catalog, "cuda", PC, "gpu:10de:2484:0").unit == SMALL
    unknown = target_of(catalog, "cuda", PC, "gpu:10de:ffff:0")
    assert unknown.unit is None and unknown.state()[:2] == ("unsupported", "no-device")


IGPU = dataclasses.replace(INTEL, is_integrated=True, name="Intel(R) UHD Graphics 770")
IGPU_KEY = "gpu:8086:a780:0"


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """A Windows system with an empty EP store. `windows(*gpus)` gives it these GPUs."""
    monkeypatch.setenv(store.STORE_VARIABLE, str(tmp_path / "eps"))
    monkeypatch.setattr(catalog_module, "platform_tag", lambda: "win_amd64")

    def use(*gpus):
        for module in (exits, recommendation, session, state, verification):
            monkeypatch.setattr(module, "probe_host", lambda: host(*gpus))
        return host(*gpus)

    return use


def directml_row():
    return next(row for row in eps.status().eps if row.key == "directml")


def test_directml_has_no_gpu_on_a_host_with_only_an_intel_integrated_gpu(windows):
    """ADR-F5K4: no default takes the GPU, and the reason says why."""
    pc, catalog = windows(IGPU), eps.load_catalog()
    assert targets(catalog, "directml", pc) == [] and eps.run_devices("directml") == ()
    assert recommendation.precision_gpus("directml") == ()
    state_, code, reason = target_of(catalog, "directml", pc).state()
    assert (state_, code) == ("unsupported", "no-device") and "Intel integrated GPU" in reason
    row = directml_row()
    assert (row.usable, row.reason_code, row.reason, row.checks, row.devices) == (False, "no-device", reason, (), ())
    for start in (lambda: eps.check_start("directml"), lambda: eps.build_session(b"", execution_provider="directml"),
                  lambda: eps.verify(["directml"])):
        with pytest.raises(EpUnavailableError, match="Intel integrated GPU"):
            start()
    assert eps.recommend("performance", pc).chosen.ep_key == "cpu"


def test_directml_takes_only_the_other_gpu_beside_an_intel_integrated_gpu(windows):
    pc, catalog = windows(SMALL, IGPU), eps.load_catalog()
    assert [target.device_key for target in targets(catalog, "directml", pc)] == ["gpu:10de:2484:0"]
    assert [device.device_key for device in eps.run_devices("directml")] == ["gpu:10de:2484:0"]
    assert [device.device_key for device in eps.check_start("directml")] == ["gpu:10de:2484:0"]
    assert recommendation.precision_gpus("directml") == (SMALL,)
    row = directml_row()
    assert row.usable and [check.device_key for check in row.checks] == [device.device_key for device in row.devices] == ["gpu:10de:2484:0"]


@pytest.mark.parametrize("others", [(), (SMALL,)])
def test_a_device_key_names_an_intel_integrated_gpu_for_directml(windows, monkeypatch, others):
    """ADR-F5K4: an explicit key is how a newer Intel chip gets its test."""
    pc, catalog = windows(*others, IGPU), eps.load_catalog()
    target = target_of(catalog, "directml", pc, IGPU_KEY)
    assert target.unit == IGPU and target.state() == ("builtin", None, None)
    assert [device.device_key for device in eps.run_devices("directml", IGPU_KEY)] == [IGPU_KEY]
    assert [device.device_key for device in eps.check_start("directml", device=IGPU_KEY)] == [IGPU_KEY]
    assert recommendation.precision_gpus("directml", IGPU_KEY) == (IGPU,)
    assert eps.clear_local_failure("directml", IGPU_KEY) == ()  # the key is a GPU of the EP: no `EpRequestError`
    plan = sessions.NodePlan("hands", "directml", (), True, "fp32", "0" * 64, "hands.onnx")
    assert [device.device_key for device in sessions.run_gpus([plan], IGPU_KEY)] == [IGPU_KEY]  # the start of a pipeline run
    jobs = []
    monkeypatch.setattr(verification, "run_child", lambda job, cancel=None, timeout=None: (
        jobs.append(job), {"level": "L3", "ok": True, "reason": None, "max_abs_diff": 1e-6})[1])
    (verdict,) = eps.verify(["directml"], device_key=IGPU_KEY)
    assert verdict.ok and [(job["gpu"], job["device_key"]) for job in jobs] == [(IGPU, IGPU_KEY)]


@pytest.mark.parametrize("kept", [
    INTEL,  # `is_integrated` is not known
    dataclasses.replace(INTEL, is_integrated=False, name="Intel(R) Arc(TM) A770"),
    gpu("amd", cc=None, vram=None, bus="0000:00:02.0", device_id=0x1681, name="AMD Radeon 680M"),
    dataclasses.replace(gpu("amd", cc=None, vram=None, bus="0000:00:02.0", device_id=0x1681, name="AMD Radeon 680M"), is_integrated=True),
])
def test_directml_keeps_each_gpu_that_is_not_an_intel_integrated_gpu(windows, kept):
    windows(kept)
    assert len(eps.run_devices("directml")) == 1 and directml_row().usable
