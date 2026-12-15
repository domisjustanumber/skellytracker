"""Tests of the frame of `skellytracker/tests/certify_suite/certify_platform.py` and of its section 1, with fake sections and no GPU.

The private test strings are built from parts, so that `tools/check_private_data.py` does not see a real user path.
"""

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import certify_platform as cp
import pytest

from skellytracker import certification
from skellytracker.tests.hw_fakes import gpu, host
from skellytracker.tests.test_certify import UUID4, problems_of

PY = sys.executable
SLUGS = {1: "checkout", 2: "hardware", 3: "packs", 4: "full"}


@pytest.fixture(autouse=True)
def no_windows_ml_catalog(monkeypatch):
    monkeypatch.setattr(cp, "windows_ml_offer", list)  # the consent text calls no hardware probe and no catalog


@pytest.fixture(autouse=True)
def fake_base(monkeypatch):
    """The empty module report of a run with no report of section 4, on a fake host: no hardware probe."""
    monkeypatch.setattr(cp, "base_report", lambda created: certification._base_report("full", created, host(gpu())))


def emit(data: dict) -> list[str]:
    return [PY, "-c", f"import json; print('noise line'); print(json.dumps({data!r}))"]


def unused(work: Path) -> dict:
    raise AssertionError("a fake section runs only through its command")


PASSING = {"result": "pass", "summary": "ok", "checks": [{"name": "a", "result": "pass", "reason_code": None}],
           "details": {"count": 1}, "questions": [{"id": "q1", "text": "Did the camera light turn on?"}]}


def sections(timeout: int = 60) -> tuple[cp.Section, ...]:
    return tuple(cp.Section(n, SLUGS[n], f"fake {n}", 1, timeout, unused) for n in (1, 2, 3, 4))


def run(tmp_path: Path, commands: dict, selected=None, timeout: int = 60, **options):
    out, work = tmp_path / "report.md", tmp_path / "work"
    fakes = sections(timeout)
    options = {"yes": True, "interactive": False, **options}
    code = cp.run_suite(fakes, selected or {s.number for s in fakes}, out, work=work,
                        command=lambda section, _work: commands[section.number], **options)
    return code, out, work


def module(out: Path) -> dict:
    return cp.report_data(out.read_text(encoding="utf-8"))["modules"][0]


def rows(report: dict) -> dict:
    return {c["name"]: c for c in report["checks"]}


def test_each_child_failure_is_a_finding_and_the_report_is_still_written(tmp_path):
    marker = tmp_path / "grandchild-ran"
    grandchild = f"import time, pathlib; time.sleep(3); pathlib.Path({str(marker)!r}).write_text('x')"
    hang = [PY, "-c", f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {grandchild!r}]); time.sleep(60)"]
    commands = {1: emit(PASSING), 2: [PY, "-c", "import sys; sys.exit(3)"], 3: hang, 4: [PY, "-c", "print('garbage')"]}
    started = time.monotonic()
    code, out, work = run(tmp_path, commands, timeout=2)
    assert code == cp.EXIT_OK and time.monotonic() - started < 30
    report = module(out)
    found = {name: (c["result"], c["reason"], {**c.get("numbers", {}), **c.get("facts", {})}.get("exit_code"))  # a fact on a `fail` (1.13.0)
             for name, c in rows(report).items() if name.count(":") == 1}
    assert found == {"suite:checkout": ("pass", None, 0), "suite:hardware": ("fail", "crashed", 3),
                     "suite:packs": ("fail", "timed-out", None), "suite:full": ("fail", "bad-output", 0)}
    suite = report["details"]["suite"]
    assert suite["sections"]["checkout"]["details"] == {"count": 1} and suite["sections"]["packs"]["seconds"] >= 2
    assert {"partial-run", "section-1-not-run"} <= set(report["evidence"]["reasons"])  # sections 2 to 4 gave no result; the fake section 1 gives no checkout fact
    time.sleep(3)
    assert not marker.exists(), "the timeout must kill the whole process tree"
    assert not work.exists()


def test_the_markdown_ends_with_a_json_block_equal_to_the_data(tmp_path):
    _, out, _ = run(tmp_path, {n: emit(PASSING) for n in (1, 2, 3, 4)})
    text = out.read_text(encoding="utf-8")
    data = cp.report_data(text)
    assert text.startswith("# Certify report\n") and text.endswith("```\n")
    assert (data["schema"], data["app"], data["note"]) == ("skellycertify.report/1.13.0-alpha.3", None, None)
    assert data["modules"][0]["details"]["suite"]["version"] == cp.SUITE_VERSION and data["modules"][0]["kind"] == "full"
    assert cp.render(data) == text
    assert "Checks that did not pass:" not in text and "## Sections" not in text  # no failed check: no table
    assert text.splitlines()[2].startswith("skellytracker ") and " · full run · " in text and " UTC · not valid as evidence: " in text
    checks = data["modules"][0]["checks"]
    checks[0].update(result="fail", reason="crashed")
    table = cp.render(data).split("Checks that did not pass:\n\n| Package | Module | Reason |\n|---|---|---|\n")[1]
    assert table.split("\n\n")[0] == "| skellytracker |  | The check stopped with an error. |"  # a check of the suite has no module


def test_the_markdown_of_format_1_4_0_shows_the_benchmarks_a_reviewed_item_the_not_run_checks_and_an_incomplete_run():
    gpus = [{"vendor": "nvidia", "name": "NVIDIA GeForce RTX 3070", "id": "10de:2484", "vram_bytes": 8589934592}]
    checks = [{"name": "directml@10de-2484-0:video", "module": "DirectML", "result": "fail", "reason": "box-differs"},
              {"name": "directml@10de-2484-0:live", "module": "DirectML", "result": "not-run", "reason": "video-not-passed"},
              {"name": "cuda@10de-2484-0:probe", "module": "CUDA", "result": "not-run", "reason": "ep-not-installed"}]
    report = {"created_utc": "2026-11-19T10:00:05Z", "kind": "full", "package": {"name": "skellytracker", "version": "2.0.0"},
              "evidence": {"valid": False, "reasons": ["cancelled"]}, "checks": checks, "details": {}, "host": {"gpus": gpus},
              "summary": [{"group": "ep", "name": "TensorRT RTX", "device": "10de:2484", "result": "skipped", "reason": "reviewed"},
                          {"group": "ep", "name": "DirectML", "device": "10de:2484", "result": "fail"},
                          {"group": "benchmark", "name": "CPU", "device": None, "stage": "pipeline-1", "ms_per_frame": 20.0, "fps": 50.0},
                          {"group": "benchmark", "name": "DirectML", "device": "10de:2484", "stage": "pipeline-3", "ms_per_frame": 12.44,
                           "fps": 80.39}]}
    text = cp.render({"schema": "s", "app": None, "modules": [report], "note": None}).split("\n\n## Data")[0]
    assert text == """# Certify report

skellytracker 2.0.0 · full run · 2026-11-19 10:00 UTC · incomplete · not valid as evidence: cancelled

| GPU | Module | Result |
|---|---|---|
| NVIDIA RTX 3070 8 GB | TensorRT RTX | skipped (already reviewed) |
| NVIDIA RTX 3070 8 GB | DirectML | fail |

| GPU | Module | Stage | ms/frame set | Frame sets/s |
|---|---|---|---|---|
| - | CPU | pipeline-1 | 20.0 | 50.0 |
| NVIDIA RTX 3070 8 GB | DirectML | pipeline-3 | 12.4 | 80.4 |

Cameras: not checked on this system.

Checks that did not pass:

| Package | Module | Reason |
|---|---|---|
| skellytracker | DirectML | The module put a person in a different place than the CPU. |
| skellytracker | DirectML | The video check did not pass, so this check did not run. |"""  # `cuda` has no summary item: its `not-run` check has no row
    # one row for identical rows, the fixed text for a code with no text, and no row for a note for the team
    report["checks"] = [{"name": name, "module": "CUDA", "result": "fail", "reason": reason} for name, reason in
                        (("a", "crashed"), ("b", "raised"), ("c", "PermissionError"), ("d", "telemetry-on"))]
    text = cp.render({"schema": "s", "app": None, "modules": [report], "note": None}).split("\n\n## Data")[0]
    assert text.split("|---|---|---|\n")[-1] == ("| skellytracker | CUDA | The check stopped with an error. |\n"
                                                "| skellytracker | CUDA | did not pass a check |")


def test_the_markdown_gives_the_system_list_and_the_gpu_table_from_the_summary_items():
    gpus = [{"vendor": "intel", "name": "Intel(R) UHD Graphics 770", "id": "8086:a780", "vram_bytes": 134217728},
            {"vendor": "nvidia", "name": "NVIDIA GeForce RTX 3070", "id": "10de:2484", "vram_bytes": 8589934592,
             "shared_memory_bytes": 34194001920}]  # format 1.6.0: JSON only, the GPU table does not show it
    report = {"created_utc": "2026-11-19T10:00:05Z", "kind": "full", "package": {"name": "skellytracker", "version": "2.0.0"},
              "evidence": {"valid": True, "reasons": []}, "checks": [], "details": {},
              "host": {"os": {"label": "Windows 11 Home 26H2"}, "cpu": {"name": "AMD Ryzen 7 7700X 8-Core Processor"},
                       "memory_bytes": 68388003840, "gpus": gpus},
              "summary": [{"group": "ep", "name": "CUDA", "device": "10de:2484", "result": "pass"},
                          {"group": "gpu-jpeg", "name": "CUDA", "device": "10de:2484", "result": "pass"},
                          {"group": "ep", "name": "CPU", "device": None, "result": "record-only"}]}
    text = cp.render({"schema": "s", "app": None, "modules": [report], "note": "a note"}).split("\n\n## Data")[0]
    assert text == """# Certify report

skellytracker 2.0.0 · full run · 2026-11-19 10:00 UTC · valid as evidence

- OS: Windows 11 26H2
- CPU: AMD Ryzen 7 7700X
- RAM: 64 GB

| GPU | Module | Result |
|---|---|---|
| NVIDIA RTX 3070 8 GB | CUDA | pass |
| NVIDIA RTX 3070 8 GB | CUDA GPU decode | pass |
| - | CPU | record |
| Intel UHD 770 | | not checked |

Cameras: not checked on this system.

Note of the person:

> a note"""


def test_the_component_table_follows_the_benchmark_table_with_the_display_words():
    report = {"created_utc": "2026-11-19T10:00:05Z", "kind": "quick", "package": {"name": "skellytracker", "version": "2.0.0"},
              "evidence": {"valid": True, "reasons": []}, "checks": [], "details": {},
              "summary": [{"group": "benchmark", "name": "CPU", "device": None, "stage": "pipeline-1", "ms_per_frame": 20.0, "fps": 50.0},
                          {"group": "component", "name": "MediaPipe", "device": None, "result": "skipped", "reason": "reviewed"},
                          {"group": "component", "name": "Other", "device": None, "result": "pass"},
                          {"group": "component", "name": "Blender", "device": None, "result": "skipped", "reason": "not-installed"}]}
    text = cp.render({"schema": "s", "app": None, "modules": [report], "note": None}).split("\n\n## Data")[0]
    assert text.split("\n\n", 2)[2] == """| GPU | Module | Stage | ms/frame set | Frame sets/s |
|---|---|---|---|---|
| - | CPU | pipeline-1 | 20.0 | 50.0 |

| Module | Result |
|---|---|
| MediaPipe | skipped (already reviewed) |
| Other | pass |
| Blender | skipped (not installed) |

Cameras: not checked on this system."""  # a component item is not a row of the GPU table
    report["summary"] = report["summary"][:1]
    assert "| Module | Result |" not in cp.render({"schema": "s", "app": None, "modules": [report], "note": None})


def test_the_markdown_part_prints_an_ipv4_match_with_spaces_and_the_json_block_keeps_it():
    report = {"created_utc": "2026-11-19T10:00:05Z", "kind": "full", "package": {"name": "skellytracker", "version": "2.1.0.5"},
              "evidence": {"valid": True, "reasons": []}, "checks": [], "details": {},
              "host": {"cpu": {"name": "CPU 3.1.0.4 and 32.1.0.7"}},
              "summary": [{"group": "component", "name": "lib 1.2.3.4.5.6.7.8", "device": None, "result": "pass"}]}
    data = {"schema": "s", "app": None, "modules": [report], "note": "seen 2.1.0.5"}
    markdown, _ = cp.render(data).split("\n\n## Data")
    assert "skellytracker 2 1 0 5 · full run" in markdown and "- CPU: CPU 3 1 0 4 and 32 1 0 7" in markdown
    assert "| lib 1 2 3 4.5 6 7 8 | pass |" in markdown and "> seen 2 1 0 5" in markdown  # two matches in one value
    assert not cp.IPV4.search(markdown)
    assert cp.report_data(cp.render(data)) == data  # the JSON block keeps each exact value
    assert cp.cell("1.2.3.4.5") == "1 2 3 4.5" and cp.cell("32.0.101.6881") == "32.0.101.6881"


def test_a_backtick_run_in_the_data_does_not_break_the_json_fence():
    report = {"created_utc": "t", "kind": "full", "package": {"name": "p", "version": None},
              "evidence": {"valid": False, "reasons": ["x"]}, "checks": [], "details": {}}
    data = {"schema": "s", "app": None, "modules": [report], "note": "a ```` note"}
    assert cp.report_data(cp.render(data)) == data


def test_the_data_block_has_each_check_and_each_summary_item_on_one_line():
    """Section 4.2 of the format 1.10.0, "The lines of the data block": the frame indented, each row on one line."""
    checks = [{"name": "cpu:video", "result": "pass", "reason": None, "numbers": {"cpu_ms": 16.1, "seconds": 5.0}},
              {"name": "cpu:live", "result": "fail", "reason": "not-finite", "facts": {"failed_index": 3}}]
    summary = [{"group": "ep", "name": "CPU", "device": None, "result": "record-only"}]
    report = {"created_utc": "2026-11-19T10:00:05Z", "kind": "full", "package": {"name": "skellytracker", "version": "2.0.0"},
              "evidence": {"valid": True, "reasons": []}, "checks": checks, "summary": summary, "details": {"eps": {}, "full": {"timed_calls": 100}}}
    data = {"schema": "s", "app": None, "modules": [report], "note": None}
    text = cp.render(data)
    block = text.split("```json\n")[1].rsplit("\n```", 1)[0]
    lines = block.splitlines()
    for item in [*checks, *summary]:
        assert sum(line.strip().rstrip(",") == json.dumps(item) for line in lines) == 1  # the whole item and nothing else
    assert '   "kind": "full",' in lines and '    "eps": {},' in lines and '     "timed_calls": 100' in lines  # one space for each level
    assert cp.report_data(text) == data and json.loads(block) == data


def test_only_runs_the_selected_sections(tmp_path):
    def never(section, _work):
        raise AssertionError("section 2 must not run")

    out, work = tmp_path / "r.md", tmp_path / "w"
    commands = {1: emit(PASSING), 3: emit(PASSING), 4: emit(PASSING)}
    cp.run_suite(sections(), {1}, out, yes=True, work=work, interactive=False,
                 command=lambda s, w: commands[s.number] if s.number == 1 else never(s, w))
    report = module(out)
    assert [c["reason"] for c in report["checks"] if c["name"].count(":") == 1] == [None, "not-selected", "not-selected", "not-selected"]
    assert report["details"]["suite"]["selected"] == ["checkout"] and "partial-run" in report["evidence"]["reasons"]


def test_a_run_without_section_4_writes_a_valid_file_with_partial_run(tmp_path):
    """The empty module report of the package is the base: each field rule of the contract still holds."""
    code, out, _ = run(tmp_path, {1: emit(PASSING), 2: emit(PASSING), 3: emit(PASSING)}, selected={1, 2, 3})
    text = out.read_text(encoding="utf-8")
    assert code == cp.EXIT_OK and out.name == "report.md"
    report = module(out)
    assert problems_of(report) == [] and "partial-run" in report["evidence"]["reasons"] and report["evidence"]["valid"] is False
    assert UUID4.match(report["id"]) and list(report)[:2] == ["schema", "id"]  # a new id: section 4 gave no report
    assert rows(report)["suite:full"] == {"name": "suite:full", "result": "not-run", "reason": "not-selected"}
    assert report["package"]["name"] == "skellytracker" and report["host"]["os"]["name"] == "Windows"
    assert "\r" not in text and "![" not in text


def full_report(created: str = "2026-11-19T10:00:00Z") -> dict:
    """A module report of `certify("full")` with one EP check, as section 4 returns it."""
    base, reasons = certification._base_report("full", created, host(gpu()))
    checks = [{"name": "cpu:pipeline-1", "result": "record-only", "reason": None, "numbers": {"median_ms": 20.0}, "module": "CPU"},
              {"name": "cuda@10de-2484-0:probe", "result": "pass", "reason": None, "module": "CUDA"},
              {"name": "cuda@10de-2484-0:pair", "result": "pass", "reason": None, "module": "CUDA"}]
    return {"schema": certification.SCHEMA, "id": "3f2b8c1e-9a4d-4e7b-b6a1-0c5d2e8f7a90", **base, "checks": checks,
            "cleanup": [{"name": "test-image", "result": "fail", "reason": "raised", "facts": {"error": "PermissionError"}}],
            "details": {"pipeline": "p@skellytracker", "eps": {}, "versions": {"ort_version": "1.30.0"}, "scrub": {"exempted_terms": 0}},
            "evidence": {"valid": False, "reasons": [*reasons, "no-check"]}}


def test_the_report_of_section_4_is_the_base_of_the_module(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "base_report", lambda created: pytest.fail("section 4 gave a report: no empty base"))
    section_4 = {"result": "pass", "summary": "3 checks", "checks": [], "details": {"models": []}, "report": full_report()}
    _, out, _ = run(tmp_path, {1: emit(PASSING), 2: emit(PASSING), 3: emit(PASSING), 4: emit(section_4)}, started=time.gmtime(0))
    report = module(out)
    assert problems_of(report) == []
    assert report["id"] == "3f2b8c1e-9a4d-4e7b-b6a1-0c5d2e8f7a90" and report["created_utc"] == "1970-01-01T00:00:00Z"
    names = [c["name"] for c in report["checks"]]
    assert names[:6] == ["suite:checkout", "suite:checkout:a", "suite:hardware", "suite:hardware:a", "suite:packs", "suite:packs:a"]
    assert names[6:] == ["cpu:pipeline-1", "cuda@10de-2484-0:probe", "cuda@10de-2484-0:pair"] and "suite:full" not in names
    assert report["details"]["versions"] == {"ort_version": "1.30.0"} and report["details"]["suite"]["sections"]["full"]["details"] == {"models": []}
    assert report["cleanup"][0] == {"name": "test-image", "result": "fail", "reason": "raised", "facts": {"error": "PermissionError"}}
    assert "no-check" in report["evidence"]["reasons"] and len(report["evidence"]["reasons"]) == len(set(report["evidence"]["reasons"]))


def test_a_check_name_and_a_reason_code_follow_the_contract():
    found = cp.suite_check("suite:packs:a b/c", "fail", None, {"count": 2, "list": ["x"], "version": "1.30.0", "word": "faster"})
    assert found == {"name": "suite:packs:a-b-c", "result": "fail", "reason": "unspecified", "numbers": {"count": 2, "word": "faster"}}
    # 1.13.0: a fixed reason code, and the class name of the exception as the fact `error`
    assert cp.suite_check("suite:x", "not-run", "catalog-OSError", {}) == {"name": "suite:x", "result": "not-run", "reason": "catalog-raised",
                                                                         "facts": {"error": "OSError"}}
    assert cp.suite_check("suite:x", "fail", "RuntimeError", {}) == {"name": "suite:x", "result": "fail", "reason": "raised",
                                                                    "facts": {"error": "RuntimeError"}}
    assert cp.suite_check("suite:x", "not-run", "catalog-OSError: no file", {})["reason"] == "raised"
    assert cp.suite_check("suite:x", "not-run", "over_limit", {})["reason"] == "over-limit"
    assert cp.suite_check("suite:x", "record-only", None, {})["reason"] is None


def test_only_refuses_an_unknown_section():
    with pytest.raises(SystemExit):
        cp.main(["--only", "5"])


@pytest.mark.parametrize(("interactive", "answers"), [(True, ["n"]), (False, [])])
def test_no_consent_runs_nothing(tmp_path, interactive, answers):
    def never(section, work):
        raise AssertionError("nothing may run")

    out, work = tmp_path / "r.md", tmp_path / "w"
    code = cp.run_suite(sections(), {1, 2}, out, yes=False, work=work, command=never, interactive=interactive,
                        ask=lambda _: answers.pop(0))
    assert code == cp.EXIT_NO_CONSENT and not out.exists() and not work.exists()


def test_the_end_questions_and_the_note_are_recorded_and_scrubbed(tmp_path):
    user = "zz" + "testuser"
    answers = ["y", "y", f"camera ok, ask {user}"]
    code, out, _ = run(tmp_path, {1: emit(PASSING), 2: emit(PASSING), 3: emit(PASSING), 4: emit(PASSING)}, selected={1},
                       yes=False, interactive=True, ask=lambda _: answers.pop(0))
    data = cp.report_data(out.read_text(encoding="utf-8"))
    assert code == cp.EXIT_OK
    assert data["modules"][0]["details"]["suite"]["answers"] == [
        {"section": "checkout", "id": "q1", "text": "Did the camera light turn on?", "answer": "yes"}]
    assert data["note"] == f"camera ok, ask {user}"  # not a private term of this host


def test_ctrl_c_stops_the_run_writes_the_report_and_deletes_the_work_folder(tmp_path):
    def interrupt(section, work):
        (work / "download.bin").write_bytes(b"x")
        raise KeyboardInterrupt

    out, work = tmp_path / "r.md", tmp_path / "w"
    code = cp.run_suite(sections(), {1, 2, 3, 4}, out, yes=True, work=work, interactive=False,
                        command=lambda s, w: emit(PASSING) if s.number == 1 else interrupt(s, w))
    report = module(out)
    assert code == cp.EXIT_CANCELLED and not work.exists()
    assert [c["reason"] for c in report["checks"] if c["name"].count(":") == 1] == [None, "cancelled", "cancelled", "cancelled"]
    assert {"cancelled", "partial-run"} <= set(report["evidence"]["reasons"]) and problems_of(report) == []


def test_the_scrub_removes_the_user_name_the_home_folder_and_the_hostname():
    user, host_name = "zz" + "planted", "BOX-" + "4711"
    home = "C:" + "\\Users\\" + user
    data = {"a": home + "\\GitHub\\repo\\x.py", "b": [f"made on {host_name.lower()} by {user.upper()}"], "c": 5,
            "d": "/ho" + "me/" + "someone/x", "e": "gpu:10de:2484:0", "f": f"{user}x stays", "g": "~" + "/x/y", "h": "/ro" + "ot/x"}
    clean = cp.scrub(data, [home], [user, host_name])
    text = json.dumps({**clean, "f": None})
    assert user not in text.lower() and host_name.lower() not in text.lower() and "Users" not in text and "someone" not in text
    assert clean["e"] == "gpu:10de:2484:0" and clean["c"] == 5 and clean["f"] == f"{user}x stays"
    assert clean["g"] == clean["h"] == "<path>"


def test_a_cleanup_error_is_a_row_and_the_work_folder_and_the_report_still_go(tmp_path, monkeypatch):
    """An error of one cleanup step must not skip the next step or the report."""
    root, outside = tmp_path / "zoo", tmp_path / "keep.bin"
    (root / "a-directory").mkdir(parents=True)  # unlink of a directory raises
    (root / "model.onnx").write_bytes(b"m")
    outside.write_bytes(b"k")
    monkeypatch.setattr(cp, "MODEL_ROOT", root)
    listed = json.dumps([str(root / "a-directory"), str(root / "model.onnx"), str(outside), str(root / ".." / "keep.bin")])
    writer = ("import pathlib, sys; pathlib.Path(sys.argv[1], 'remove-at-end.json').write_text(sys.argv[2]); "
              "print('{\"result\": \"pass\"}')")

    def broken(work):
        raise RuntimeError("no catalog")

    monkeypatch.setattr(cp, "remove_windows_packages", broken)
    out, work = tmp_path / "r.md", tmp_path / "w"
    code = cp.run_suite(sections()[:1], {1}, out, yes=True, work=work, interactive=False,
                        command=lambda s, w: [PY, "-c", writer, str(w), listed])
    report = module(out)
    assert code == cp.EXIT_OK and not work.exists() and not (root / "model.onnx").exists() and outside.exists()
    reasons = [(c["name"], c["reason"]) for c in report["cleanup"]]
    assert ("remove-windows-packages", "raised") in reasons and reasons.count(("remove-listed-file", "outside-model-root")) == 2
    assert len([r for r in reasons if r[0] == "remove-listed-file" and r[1] != "outside-model-root"]) == 1  # the directory


def test_a_child_with_a_complete_result_and_a_bad_exit_keeps_its_result(tmp_path):
    result = json.dumps(PASSING)
    commands = {1: [PY, "-c", f"import sys; print({result!r}, flush=True); sys.exit(3)"],
                2: [PY, "-c", f"import time; print({result!r}, flush=True); time.sleep(60)"],
                3: [PY, "-c", "import sys; print('half a line', flush=True); sys.exit(3)"], 4: emit(PASSING)}
    _, out, _ = run(tmp_path, commands, timeout=3)
    found = rows(module(out))
    assert (found["suite:checkout"]["result"], found["suite:checkout"]["numbers"]["exit_code"]) == ("pass", 3)
    assert found["suite:checkout:exit"] == {"name": "suite:checkout:exit", "result": "record-only", "reason": "crashed",
                                            "facts": {"exit_code": 3}}  # 1.13.0-alpha.3: a row with a reason writes its facts
    assert (found["suite:hardware"]["result"], found["suite:hardware:exit"]["reason"]) == ("pass", "timed-out")
    assert (found["suite:packs"]["result"], found["suite:packs"]["reason"]) == ("fail", "crashed") and "suite:packs:a" not in found


def one_section(command, timeout=60):
    return cp.run_section(cp.Section(1, "checkout", "fake", 1, timeout, unused), command)


def test_a_child_that_hangs_at_exit_is_killed_after_the_grace_time_and_keeps_its_result(monkeypatch):
    monkeypatch.setattr(cp, "EXIT_GRACE_SECONDS", 1)
    result = json.dumps(PASSING)
    started = time.monotonic()
    found = one_section([PY, "-c", f"import time; print({result!r}, flush=True); time.sleep(300)"], timeout=120)
    took = time.monotonic() - started
    print(f"hung-child return time: {took:.2f} s")
    assert took < 15 and found["result"] == "pass" and found["details"] == {"count": 1}
    assert found["checks"][-1] == {"name": "exit", "result": "record-only", "reason_code": "hung-at-exit", "exit_code": None,
                                   "grace_seconds": 1}


def test_a_child_that_exits_normally_after_its_result_has_no_exit_check(monkeypatch):
    monkeypatch.setattr(cp, "EXIT_GRACE_SECONDS", 1)
    found = one_section(emit(PASSING))
    assert found["result"] == "pass" and all(c["name"] != "exit" for c in found["checks"]) and found["exit_code"] == 0


def test_a_child_with_no_result_that_hangs_is_timed_out(monkeypatch):
    monkeypatch.setattr(cp, "EXIT_GRACE_SECONDS", 1)
    found = one_section([PY, "-c", "import time; print('noise', flush=True); time.sleep(300)"], timeout=2)
    assert (found["result"], found["reason_code"], found["no_result"]) == ("fail", "timed-out", True)


def test_a_result_bigger_than_a_pipe_buffer_is_parsed_whole(monkeypatch):
    monkeypatch.setattr(cp, "EXIT_GRACE_SECONDS", 1)
    script = f"import json; print(json.dumps({{**{PASSING!r}, 'details': {{'blob': 'x' * 200_000}}}}))"  # not a long command line
    found = one_section([PY, "-c", script])
    assert found["result"] == "pass" and len(found["details"]["blob"]) == 200_000


def test_the_module_report_of_a_child_is_kept():
    found = one_section(emit({**PASSING, "report": {"checks": []}}))
    assert found["report"] == {"checks": []} and "report" not in one_section(emit(PASSING))


def test_a_section_child_ends_with_os_exit_after_its_result(tmp_path):
    """A teardown that crashes after the result (here an atexit hook with exit code 7) must not change the exit code."""
    script = Path(cp.__file__).resolve()
    code = (f"import atexit, os, runpy, sys; atexit.register(os._exit, 7); "
            f"sys.argv = [{str(script)!r}, '--section', '1', '--work', {str(tmp_path)!r}]; "
            f"sys.path.insert(0, {str(script.parent)!r}); runpy.run_path({str(script)!r}, run_name='__main__')")
    done = subprocess.run([PY, "-B", "-c", code], capture_output=True, text=True, timeout=120, check=False)  # noqa: S603
    assert done.returncode == 0 and json.loads(done.stdout.splitlines()[-1])["result"] in cp.RESULTS


def test_a_stale_work_folder_that_cannot_be_deleted_stops_the_run_before_any_section(tmp_path, monkeypatch, capsys):
    def never(section, work):
        raise AssertionError("nothing may run")

    out, work = tmp_path / "r.md", tmp_path / "w"
    work.mkdir()
    monkeypatch.setattr(cp.shutil, "rmtree", lambda path, ignore_errors=False: None)  # for example a file that a program holds open
    code = cp.run_suite(sections(), {1}, out, yes=True, work=work, command=never, interactive=False)
    assert code == cp.EXIT_FAILURE and not out.exists() and "Delete it by hand" in capsys.readouterr().err


def test_a_stale_remove_list_is_acted_on_at_the_start_only_inside_the_model_root(tmp_path, monkeypatch):
    root = tmp_path / "zoo"
    root.mkdir()
    (root / "left.onnx").write_bytes(b"m")
    (tmp_path / "mine.txt").write_bytes(b"k")
    monkeypatch.setattr(cp, "MODEL_ROOT", root)
    work = tmp_path / "w"
    work.mkdir()
    (work / "remove-at-end.json").write_text(json.dumps([str(root / "left.onnx"), str(tmp_path / "mine.txt")]))
    out = tmp_path / "r.md"
    cp.run_suite(sections()[:1], {1}, out, yes=True, work=work, interactive=False, command=lambda s, w: emit(PASSING))
    assert not (root / "left.onnx").exists() and (tmp_path / "mine.txt").exists()
    assert [c["reason"] for c in module(out)["cleanup"]] == ["outside-model-root"]


def test_sigterm_sighup_and_sigbreak_take_the_path_of_ctrl_c():
    import signal

    names = [name for name in ("SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, name)]
    before = {name: signal.getsignal(getattr(signal, name)) for name in names}
    try:
        cp.stop_on_signals()
        for name in names:
            with pytest.raises(KeyboardInterrupt):
                signal.getsignal(getattr(signal, name))(getattr(signal, name), None)
    finally:
        for name, handler in before.items():
            signal.signal(getattr(signal, name), handler)


def test_section_1_python_or_package_differences_make_the_report_not_evidence():
    facts = {"commit": "c" * 40, "clean": True}
    first = {"number": 1, "result": "fail", "reason_code": None, "details": {"checkout": facts},
             "checks": [cp.check("python", "fail", "python-mismatch"), cp.check("packages", "fail", "packages-differ")]}
    assert cp.suite_reasons([first], {1}, False) == ["python-differs", "packages-differ"]
    first["checks"] = [cp.check("python", "pass"), cp.check("packages", "pass")]
    assert cp.suite_reasons([first], {1}, False) == []
    assert cp.suite_reasons([{**first, "details": {}}], {1}, True) == ["section-1-not-run", "cancelled"]
    assert cp.suite_reasons([{**first, "details": {"checkout": {**facts, "commit": None}}}], {1}, False) == ["no-commit"]


def test_a_common_host_or_user_name_does_not_delete_public_facts_but_the_note_is_always_scrubbed(tmp_path, monkeypatch):
    data = {"sections": [{"name": "Hardware probe", "result": "pass", "summary": "Ubuntu 24.04.1 LTS, field-test pass",
                          "details": {"host": {"os_label": "Ubuntu 24.04.1 LTS", "cpu_name": "AMD Ryzen 9"},
                                      "eps": [{"key": "migraphx", "catalog_status": "field-test"}],
                                      "os": {"version": "#45-Ubuntu SMP PREEMPT_DYNAMIC", "label": "Windows 11 Home 26H2"}},
                          "checks": [{"name": "os_label", "result": "pass", "reason_code": None}]}]}
    words = ["ubuntu", "test", "home", "zz" + "planted"]
    kept = cp.report_words(words, data, ["Windows 11 Home"])
    assert kept == ["zz" + "planted"]
    clean = cp.scrub(data, [], kept)
    assert clean["sections"][0]["summary"] == "Ubuntu 24.04.1 LTS, field-test pass"
    assert clean["sections"][0]["details"]["os"]["label"] == "Windows 11 Home 26H2"
    assert cp.scrub("ubuntu at home, test", [], words) == "<private> at <private>, <private>"  # the note: each word
    monkeypatch.setattr(cp, "private_terms", lambda: ([], ["ubuntu", "zz" + "planted"]))
    monkeypatch.setattr(cp, "host_facts_text", lambda: ["Ubuntu 24.04.1 LTS"])
    answers = ["y", "ubuntu box of zz" + "planted"]
    _, out, _ = run(tmp_path, {1: emit(PASSING)}, selected={1}, yes=True, interactive=True, ask=lambda _: answers.pop(0))
    data = cp.report_data(out.read_text(encoding="utf-8"))
    assert data["modules"][0]["details"]["scrub"] == {"exempted_terms": 1} and data["note"] == "<private> box of <private>"


def test_the_short_macos_host_name_is_scrubbed_with_and_without_local(monkeypatch):
    host_name = "Doms" + "-MacBook-Pro"
    monkeypatch.setattr(cp.socket, "gethostname", lambda: host_name + ".local")
    monkeypatch.setattr(cp.platform, "node", lambda: host_name + ".local")
    _, words = cp.private_terms()
    assert host_name in words and host_name + ".local" in words
    assert cp.scrub([f"{host_name}.local", host_name, f"made on {host_name}"], [], words) == ["<private>", "<private>", "made on <private>"]


def test_the_suite_has_the_four_sections_of_its_design():
    assert [(s.number, s.slug) for s in cp.SECTIONS] == [(1, "checkout"), (2, "hardware"), (3, "packs"), (4, "full")]


# --------------------------------------------------------------------------------------------
# Section 1
# --------------------------------------------------------------------------------------------


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=root, check=True,  # noqa: S603, S607
                   capture_output=True)


TREE_RULE_TEXT = """[shared]
version = 2
allowed = [".certify-work/**"]
ignored_in_code = []
[repo]
version = 1
code_roots = ["pkg/"]
allowed = []
ignored_in_code = []
"""


def test_section_1_reads_the_commit_and_the_state_of_the_tree_and_no_tag(tmp_path):
    """The state of the tree comes from the tree rule of the package: the suite's work folder is allowed (ADR-C15Y). A run needs no tag (ADR-HEW2)."""
    git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_text("1")
    git(tmp_path, "add", "a.txt")
    git(tmp_path, "commit", "-q", "-m", "no rule")
    no_rule, facts = cp.checkout_check(tmp_path)  # a commit with no tree-rule file: the state is not known
    assert (no_rule["reasons"], facts["clean"], facts["tree_rule"]) == (["modified-tree"], None, None)
    (tmp_path / "certify-tree-rule.toml").write_bytes(TREE_RULE_TEXT.encode())
    git(tmp_path, "add", "certify-tree-rule.toml")
    git(tmp_path, "commit", "-q", "-m", "one")
    (tmp_path / cp.WORK_DIR.name).mkdir()
    (tmp_path / cp.WORK_DIR.name / "x").write_text("ignored")
    clean, facts = cp.checkout_check(tmp_path)  # no tag points at the commit
    assert (clean["result"], clean["reason_code"], facts["clean"], len(facts["commit"]), "tag" in facts) == ("pass", None, True, 40, False)
    assert facts["tree_rule"] == hashlib.sha256(TREE_RULE_TEXT.encode()).hexdigest()
    assert cp.suite_reasons([{"number": 1, "result": "pass", "details": {"checkout": facts}, "checks": []}], {1}, False) == []
    (tmp_path / "a.txt").write_text("2")
    dirty, facts = cp.checkout_check(tmp_path)
    assert (dirty["result"], dirty["reasons"], facts["clean"]) == ("record-only", ["modified-tree"], False)
    result = cp.suite_reasons([{"number": 1, "result": "record-only", "details": {"checkout": facts}, "checks": []}], {1}, False)
    assert result == ["modified-tree"]


def test_section_1_without_git_history_is_not_evidence(tmp_path):
    check, facts = cp.checkout_check(tmp_path)
    assert check["reason_code"] == "no-git" and facts["commit"] is None


LOCK = {"package": [
    {"name": "proj", "source": {"editable": "."},
     "dependencies": [{"name": "a"}, {"name": "w", "marker": "sys_platform == 'no-such-os'"}, {"name": "f", "extra": ["with-x"]}],
     "optional-dependencies": {"media": [{"name": "d"}, {"name": "a"}]},
     "dev-dependencies": {"dev": [{"name": "c"}]}},
    {"name": "a", "version": "1.0", "dependencies": [{"name": "e"}]},
    {"name": "c", "version": "2.0"}, {"name": "d", "version": "3.0"}, {"name": "e", "version": "4.0rc1"},
    {"name": "f", "version": "5.0", "optional-dependencies": {"with-x": [{"name": "g"}]}},
    {"name": "g", "version": "6.0"}, {"name": "w", "version": "7.0"}]}


def test_the_lock_walk_follows_markers_extras_and_groups():
    required, extras = cp.lock_packages(LOCK)
    assert required == {"a": "1.0", "e": "4.0rc1", "c": "2.0", "f": "5.0", "g": "6.0"}
    assert extras == {"d": "3.0"}


def test_the_package_comparison_lists_mismatches_and_missing_packages():
    installed = {"a": "1.0", "e": "4.0rc1", "c": "2.1", "f": "5.0"}
    found = cp.compare_packages(*cp.lock_packages(LOCK), installed.get)
    assert found["mismatched"] == [{"name": "c", "locked": "2.0", "installed": "2.1"}]
    assert found["missing"] == ["g"] and found["extras_not_installed"] == ["d"]


def test_the_plan_prints_decimal_megabytes_with_one_decimal_under_10():
    downloads = lambda options: (("cuda.whl", 1_009_139_129), ("image.jpg", 212_902), ("small.whl", 9_940_000))  # noqa: E731
    text = cp.plan_text((cp.Section(3, "packs", "s", 1, 60, unused, downloads),), {3}, Path("r.md"))
    assert "cuda.whl (1009 MB), image.jpg (0.2 MB), small.whl (9.9 MB)." in text


def test_main_stops_bytecode_before_any_import_of_the_checkout(monkeypatch):
    """A run without `-B` must leave no `__pycache__` in the clone: the flag goes on first, and the module imports only the
    standard library at its top level."""
    import ast

    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    with pytest.raises(SystemExit):
        cp.main(["--only", "99"])
    assert sys.dont_write_bytecode is True
    tree = ast.parse(Path(cp.__file__).read_text(encoding="utf-8"))
    roots = {(node.module if isinstance(node, ast.ImportFrom) else alias.name).split(".")[0]
             for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom) for alias in node.names}
    assert roots - {"__future__"} <= sys.stdlib_module_names


def test_the_report_file_name_and_created_utc_are_the_start_of_the_run(tmp_path, monkeypatch):
    _, out, _ = run(tmp_path, {1: emit(PASSING)}, selected={1}, started=time.gmtime(0))
    assert module(out)["created_utc"] == "1970-01-01T00:00:00Z"
    captured = {}
    monkeypatch.setattr(cp, "stop_on_signals", lambda: None)
    monkeypatch.setattr(cp, "run_suite", lambda sections, selected, out, **options: captured.update(out=out, **options) or 0)
    monkeypatch.chdir(tmp_path)
    assert cp.main(["--only", "1", "--yes"]) == 0
    assert captured["out"].name == time.strftime("certify-report-%Y%m%dT%H%M%SZ.md", captured["started"])


def test_section_1_records_no_package_version():
    """The commit identifies the code; `skellytracker.__version__` is the same in each checkout."""
    assert "skellytracker" not in cp.onnx_stack_facts()


def test_section_1_records_the_telemetry_switch(monkeypatch, tmp_path):
    """Section 1 records the value of ORT_DISABLE_TELEMETRY; a value that is not 1 or true is `record-only` (ADR-BZ7X)."""
    for value, expected in (("1", ("pass", None)), (" TRUE ", ("pass", None)), ("0", ("record-only", "telemetry-on")),
                            (None, ("record-only", "telemetry-on"))):
        monkeypatch.setattr(cp, "onnx_stack_facts", lambda value=value: {"ort_disable_telemetry": value})
        found = {c["name"]: (c["result"], c["reason_code"]) for c in cp.section_checkout(tmp_path, root=tmp_path)["checks"]}
        assert found["telemetry-switch"] == expected


def test_the_report_records_the_telemetry_folder_before_and_after_as_booleans(tmp_path, monkeypatch):
    states = iter([False, True])
    monkeypatch.setattr(cp, "telemetry_database", lambda: next(states))
    _, out, _ = run(tmp_path, {1: emit(PASSING)}, selected={1})
    assert module(out)["details"]["suite"]["telemetry_database"] == {"before": False, "after": True}


def test_the_suite_and_the_package_give_a_child_the_same_grace_time():
    """The frame imports no package module, so it keeps its own copy of the value."""
    from skellytracker.core.eps import verification

    assert cp.EXIT_GRACE_SECONDS == verification.EXIT_GRACE_SECONDS


def test_a_section_4_that_fails_with_no_report_gives_partial_run(tmp_path):
    """`certify("full")` raised: the section has a result and no report, so the run has no EP check."""
    failed = {**PASSING, "result": "fail", "reason_code": "RuntimeError"}
    _, out, _ = run(tmp_path, {1: emit(PASSING), 2: emit(PASSING), 3: emit(PASSING), 4: emit(failed)}, selected={1, 2, 3, 4})
    report = module(out)
    assert "partial-run" in report["evidence"]["reasons"] and report["evidence"]["valid"] is False
    assert ("suite:full", "fail", "raised") in [(c["name"], c["result"], c["reason"]) for c in report["checks"]]
