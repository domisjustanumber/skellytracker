"""Everything that a pipeline can need, in one list for an application: the pipelines, their model files and the EPs (decision 7QKD item 5).

    library = read_library()      # no network; each row has its size, its state, its source and its licenses

A row holds facts and no text of a screen. `place` tells whose file it is: `bundled` came with the application and is read
only, `downloaded` is a download of skellytracker, and `own` is a file that the user put there. None is a file that is
not on the computer.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from skellytracker.core.detectors.models import mediapipe_files, sources
from skellytracker.core.detectors.models.catalog import (
    ArtifactEntry,
    DetectorEntry,
    model_ports,
    scan_sidecar_roots,
    select_entry,
    sidecar_entry,
)
from skellytracker.core.detectors.models.download_record import downloaded_files
from skellytracker.core.detectors.models.model_download import _place, download_item
from skellytracker.core.library.licenses import (
    LicenseInfo,
    LicensePart,
    ModelLicense,
    Terms,
    TrainingTerms,
    commercial_use,
    license_info,
    model_license,
    training_terms,
)
from skellytracker.core.model_spec import artifacts
from skellytracker.core.model_spec.artifacts import HashCache
from skellytracker.core.pipelines.catalog import scan_pipelines
from skellytracker.core.pipelines.offers import (
    is_off,
    list_pipeline_offers,
    load_offered_pipeline,
)

Place = Literal["bundled", "downloaded", "own"]
MEDIAPIPE_SOURCE = "mediapipe"
_PIPELINE_TASKS = ("mediapipe-holistic", "mediapipe-hand")
"""The task files of the built-in pipelines. The list shows an other one only when it is on the computer or a pipeline uses it."""


@dataclass(frozen=True)
class LibraryFile:
    """One model file. `bytes` is its size on the computer, else the size of its download, or None when that is not known."""

    id: str
    filename: str
    size: str
    """The model size, for example `m`. Empty for a model with one size."""
    precision: str
    bytes: int | None
    place: Place | None
    downloadable: bool
    path: Path


@dataclass(frozen=True)
class LibraryModel:
    """One version of a model, with each of its files."""

    id: str
    name: str
    version: str
    finds: tuple[str, ...]
    """`object_detector` or `keypoint_detector`, or both. Empty for a file whose description is not on the computer any more."""
    point_count: int | None
    source: str
    channel: str
    made_by_user: bool
    experimental: bool
    problem: str | None
    files: tuple[LibraryFile, ...]
    license: ModelLicense | None
    commercial_use: Terms
    training: TrainingTerms
    used_by: tuple[str, ...]
    """The keys of the pipelines that use a file of this model."""
    own_file: Path | None = None
    """The sidecar of a model that the user put on the computer. Only the application moves it to the trash."""
    takes_boxes: bool = False
    """It looks at the inside of a box, which another model gives. Else it looks at the full image."""


@dataclass(frozen=True)
class LibraryPipeline:
    """One pipeline. `files` are the ids of its model files: each precision of the size that it uses."""

    key: str
    name: str
    description: str
    version: str
    source: str
    channel: str
    is_default: bool
    made_by_user: bool
    experimental: bool
    problem: str | None
    files: tuple[str, ...]
    models: tuple[str, ...]
    ready: bool
    """True when a run can start: one precision of each model is on the computer."""
    removes: tuple[str, ...]
    """The files that a remove of this pipeline deletes."""
    shares: tuple[tuple[str, tuple[str, ...]], ...]
    """The files that stay, each with the keys of the other complete pipelines that use it."""
    own_file: Path | None
    """The file of a pipeline that the user made. Only the application moves it to the trash."""
    commercial_use: Terms
    training: TrainingTerms


@dataclass(frozen=True)
class LibraryProvider:
    """One EP that this computer can use."""

    key: str
    label: str
    description: str
    experimental: bool
    installed: bool | None
    """None for an EP that needs no download."""
    place: Place | None
    download_bytes: int
    disk_bytes: int
    version: str | None
    licenses: tuple[LicenseInfo, ...]
    reason: str | None


@dataclass(frozen=True)
class LibrarySource:
    """An online repository of the user."""

    name: str
    address: str
    experimental: bool
    enabled: bool
    checked_at: str | None


@dataclass(frozen=True)
class Library:
    pipelines: tuple[LibraryPipeline, ...]
    models: tuple[LibraryModel, ...]
    execution_providers: tuple[LibraryProvider, ...]
    sources: tuple[LibrarySource, ...]
    skipped_sources: tuple[str, ...]
    """The names in the file of the user that the project now uses itself."""
    online: bool


def model_id(key: str, version: str) -> str:
    return f"{key}=={version}" if version else key


def file_id(key: str, version: str, filename: str) -> str:
    """The id of a model file in the list, for example from the fields of a `ModelDownloadItem`."""
    return f"{model_id(key, version)}:{filename}"


# ---------------------------------------------------------------------------------------------
# The models
# ---------------------------------------------------------------------------------------------


def _place_of(path: Path, present: bool, downloads: dict[Path, int], in_package: bool) -> Place | None:
    bundled = artifacts.bundled_root()
    if not present:
        return None
    if in_package or (bundled is not None and path.is_relative_to(bundled)):
        return "bundled"
    return "downloaded" if path in downloads else "own"


def _onnx_file(entry: DetectorEntry, artifact: ArtifactEntry, sidecar: Any, address: Any, downloads: dict[Path, int]) -> LibraryFile:
    in_package = entry.source == sources.BUILTIN_SOURCE and artifact.path.parent == entry.sidecar_path.parent
    place = _place_of(artifact.path, artifact.downloaded, downloads, in_package)
    item = None if artifact.downloaded else download_item(entry, artifact, sidecar, address)
    size = artifact.path.stat().st_size if artifact.downloaded else item.bytes if item is not None else None
    return LibraryFile(file_id(entry.key, entry.version, artifact.filename), artifact.filename, artifact.size, artifact.precision,
                       size, place, item is not None, artifact.path)


def _onnx_models(user_root: Path | str | None, downloads: dict[Path, int]) -> tuple[dict[str, LibraryModel], set[str]]:
    """Each version of each model of the catalog, and the ids of the versions that a reference with no version does not select."""
    by_name = {source.name: source for source in sources.list_model_sources(user_root)}
    look_online, cache = sources.online(user_root), HashCache()
    found, quiet = {}, set()
    for sidecar in scan_sidecar_roots(user_root):
        entry, spec = sidecar_entry(sidecar, cache), sidecar.model
        key, source = model_id(entry.key, entry.version or ""), by_name.get(entry.source)
        if key in found:
            continue
        address = _place(entry, by_name)
        files = () if spec is None else tuple(_onnx_file(entry, artifact, spec, address, downloads) for artifact in entry.artifacts)
        license = None if spec is None else model_license(spec.license)
        found[key] = LibraryModel(
            key, entry.display_name, entry.version or "", entry.role,
            len(spec.keypoint.point_names) if spec is not None and spec.keypoint is not None else None,
            entry.source, entry.channel, entry.channel == "user", source is not None and source.experimental,
            sidecar.reason, files, license, commercial_use([license]), training_terms([license]), (),
            entry.sidecar_path if entry.source == sources.USER_SOURCE else None,
            spec is not None and any(port.name == "boxes" and port.direction == "input" for port in model_ports(spec)))
        if entry.superseded or (source is not None and is_off(source, look_online)):
            quiet.add(key)
    cache.save()
    return found, quiet


def _task_models(downloads: dict[Path, int]) -> dict[str, LibraryModel]:
    found = {}
    for task in mediapipe_files.task_files().values():
        path = mediapipe_files.task_path(task)
        present = path.is_file()
        file = LibraryFile(file_id(task.key, "", task.filename), task.filename, "", "", path.stat().st_size if present else task.bytes,
                           _place_of(path, present, downloads, in_package=False), not present, path)
        license = ModelLicense(license_info(task.license), (), TASK_TRAINING_NOTE)
        found[task.key] = LibraryModel(
            task.key, task.name, "", ("keypoint_detector",), None, MEDIAPIPE_SOURCE, "builtin", False, False, None, (file,),
            license, commercial_use([license]), training_terms([license]), ())
    return found


TASK_TRAINING_NOTE = "The model page of Google does not give a license for the training images."


def _other_downloads(models: Iterable[LibraryModel], downloads: dict[Path, int]) -> list[LibraryModel]:
    """The downloaded files whose description is gone, for example after the user removed an online repository."""
    known = {file.path for model in models for file in model.files}
    return [
        LibraryModel(f"file:{path.name}", path.name, "", (), None, "", "user", False, False, None,
                     (LibraryFile(f"file:{path.name}", path.name, "", "", size, "downloaded", False, path),), None, "unknown", "unknown", ())
        for path, size in sorted(downloads.items()) if path not in known]


# ---------------------------------------------------------------------------------------------
# The pipelines
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Needs:
    """For each node with a model, the model and the files that it can use: one file for each precision."""

    nodes: tuple[tuple[str, tuple[str, ...]], ...]

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(file for _, files in self.nodes for file in files))

    @property
    def models(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(model for model, _ in self.nodes))


def _needs(config: Any, sidecars: list[Any], models: dict[str, LibraryModel]) -> _Needs:
    nodes = []
    for node in config.nodes:
        if node.type == "onnx_model":
            sidecar = select_entry(node.params.key, sidecars, node.params.sidecar_sha256)
            key = model_id(sidecar.key, sidecar.version)
            nodes.append((key, tuple(file.id for file in models[key].files if file.size == node.params.size
                                     and node.params.precision in (None, file.precision))))
        elif node.type == "mediapipe_tasks":
            key = mediapipe_files.node_task_file(node.params).key
            nodes.append((key, (models[key].files[0].id,)))
    return _Needs(tuple(nodes))


def _is_ready(needs: _Needs, files: dict[str, LibraryFile]) -> bool:
    """True when each node has a file, and the nodes with a choice of precisions share one. A run uses one precision for all its models."""
    present = [{files[file].precision for file in choices if files[file].place is not None} for _, choices in needs.nodes]
    chosen = [found for found, (_, choices) in zip(present, needs.nodes, strict=True) if len(choices) > 1]
    return all(present) and (not chosen or bool(set.intersection(*chosen)))


def _pipelines(user_root: Path | str | None, models: dict[str, LibraryModel]) -> list[LibraryPipeline]:
    offers = list_pipeline_offers(user_root)
    files = {file.id: file for model in models.values() for file in model.files}
    entries = {entry.key: entry for entry in reversed(scan_pipelines(user_root)) if not entry.superseded}
    sidecars, needs = scan_sidecar_roots(user_root), {}
    for offer in offers:
        try:
            needs[offer.key] = _needs(load_offered_pipeline(offer.key, user_root), sidecars, models)
        except (KeyError, ValueError, RuntimeError, OSError):
            needs[offer.key] = _Needs(())  # `problem` of the offer has the reason
    ready = {key: _is_ready(need, files) for key, need in needs.items()}
    result = []
    for offer in offers:
        need, entry = needs[offer.key], entries[offer.key]
        others = {file: tuple(key for key in needs if key != offer.key and ready[key] and file in needs[key].files)
                  for file in need.files if files[file].place == "downloaded"}
        licenses = [models[model].license for model in need.models]
        own = entry.source == sources.USER_SOURCE
        result.append(LibraryPipeline(
            offer.key, offer.name, offer.description, offer.version, entry.source, entry.channel, offer.is_default, offer.made_by_user,
            offer.experimental, offer.problem, need.files, need.models, offer.problem is None and ready[offer.key],
            tuple(file for file, keys in others.items() if not keys), tuple((file, keys) for file, keys in others.items() if keys),
            entry.path if own else None, commercial_use(licenses or [None]), training_terms(licenses or [None])))
    return result


# ---------------------------------------------------------------------------------------------
# The whole list
# ---------------------------------------------------------------------------------------------


def _providers() -> list[LibraryProvider]:
    from skellytracker.core.eps.state import status

    places = {"bundled": "bundled", "store": "downloaded", None: None}
    return [LibraryProvider(
        row.key, row.label, row.description, row.catalog_status == "field-test", row.installed,
        "downloaded" if row.installed and row.place is None else places[row.place],  # a package of Windows ML is in no folder of skellytracker
        row.download_bytes, row.disk_bytes, row.pack_version, tuple(LicenseInfo(name, (LicensePart(name, "check"),), url, "check") for name, url in row.licences),
        None if row.usable else row.reason) for row in status().eps if row.state != "unsupported"]


def read_library(user_root: Path | str | None = None) -> Library:
    """Read the list. It uses no network, but it reads many small files, and it hashes a new model file one time."""
    downloads = downloaded_files()
    models, quiet = _onnx_models(user_root, downloads)
    models |= _task_models(downloads)
    pipelines = _pipelines(user_root, models)
    used = {key: tuple(pipeline.key for pipeline in pipelines if key in pipeline.models) for key in models}

    def is_shown(key: str, model: LibraryModel) -> bool:
        if used[key] or model.own_file is not None or any(file.place is not None for file in model.files):
            return True
        return key not in quiet and (model.source != MEDIAPIPE_SOURCE or key in _PIPELINE_TASKS)

    shown = [replace(model, used_by=used[key]) for key, model in models.items() if is_shown(key, model)]
    repositories = [LibrarySource(source.name, f"{sources.HUGGING_FACE}{source.repository}", source.experimental, source.enabled, source.fetched_at)
                    for source in sources.list_model_sources(user_root) if source.channel == "user" and source.repository is not None]
    return Library(tuple(pipelines), (*shown, *_other_downloads(models.values(), downloads)), tuple(_providers()), tuple(repositories),
                   tuple(sources.skipped_model_sources(user_root)), sources.online(user_root))


__all__ = [
    "Library",
    "LibraryFile",
    "LibraryModel",
    "LibraryPipeline",
    "LibraryProvider",
    "LibrarySource",
    "Place",
    "file_id",
    "read_library",
]
