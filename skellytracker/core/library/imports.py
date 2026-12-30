"""Models and pipelines that another program made for the user: check a folder of them, and store it (ADR-T6XK).

    question = replace_question("roboflow", "mouse")     # what a new import with this id replaces, or None
    import_files(folder, "roboflow", models=["roboflow/mouse/mouse.yaml"], pipelines=["pipelines/mouse.pipeline.yaml"],
                 landmark_schemas=["landmark_schemas/roboflow_mouse.yaml"], replace=["mouse"])

The folder has the layout of a user root. `source` is the `source.name` of each model and pipeline in it.
"""
from __future__ import annotations

import contextlib
import shutil
import tempfile
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from skellytracker.core.detectors import sources
from skellytracker.core.detectors.catalog import list_detectors, resolve_user_root
from skellytracker.core.eps._download import CancelledError, file_lock
from skellytracker.core.library.inventory import read_library
from skellytracker.core.library.results import LibraryError
from skellytracker.core.pipelines.catalog import scan_pipelines, user_pipelines_folder
from skellytracker.core.pipelines.offers import list_pipeline_offers

STAGE, OLD = ".import", "old"
SCHEMAS = "landmark_schemas"
PIPELINE_SUFFIX = ".pipeline.yaml"


class ImportRefusedError(LibraryError):
    """The files cannot be stored. `problems` has a sentence for each reason."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class ImportedFiles:
    """The keys of what is new on the computer."""

    pipelines: tuple[str, ...]
    models: tuple[str, ...]


def replace_question(source: str, model_id: str, user_root: Path | str | None = None) -> str | None:
    """What a new import with this id replaces, as a sentence for the user. None when the id is free."""
    key = f"{model_id}@{source}"
    model = resolve_user_root(user_root) / source / model_id / f"{model_id}.yaml"
    if not model.exists() and _source_of(_pipeline_file(model_id, user_root)) != source:
        return None
    others = [pipeline for item in read_library(user_root).models if item.id.partition("==")[0] == key for pipeline in item.used_by if pipeline != key]
    broken = f" These other pipelines use it and can stop working when you replace it: {', '.join(dict.fromkeys(others))}." if others else ""
    return f"{model_id} is on this computer already.{broken}"


def import_files(
    folder: Path | str, source: str, *, models: Collection[str], pipelines: Collection[str] = (), landmark_schemas: Collection[str] = (),
    replace: Collection[str] = (), user_root: Path | str | None = None, cancel: Any = None,
) -> ImportedFiles:
    """Check the files and store them in the user root. Raise `ImportRefusedError`, and leave each file as it was, when one has a problem.

    The paths are relative to `folder`. `replace` has the ids of the older imports that the user gave up.
    """
    folder, root = Path(folder).resolve(), resolve_user_root(user_root)
    if source in {row.name for row in sources.list_model_sources(user_root)} | {sources.BUILTIN_SOURCE, sources.USER_SOURCE}:
        raise ImportRefusedError([f"{source} is the name of a source of models already."])
    root.mkdir(parents=True, exist_ok=True)
    # Beside the user root: a rename to its place needs the same disk, and the catalog must not read it before.
    with file_lock(root.parent / f"{STAGE}.lock", cancel), stage_folder(root.parent) as temporary:
        stage = Path(temporary)
        moves, problems = _copy(folder, stage, source, models, pipelines, landmark_schemas, user_root)
        problems = problems or _taken(moves, source, replace, user_root) or _model_problems(stage, len(models))
        if problems:
            raise ImportRefusedError(problems)
        if cancel is not None and cancel.is_set():
            raise CancelledError(source)
        try:
            with moved(moves, stage / OLD):
                # Only here: a pipeline can use a model that is on the computer, beside those of the import.
                if problems := _pipeline_problems([place for _, place in moves], user_root):
                    raise ImportRefusedError(problems)
        except OSError as error:
            raise ImportRefusedError(["The old files could not be replaced. Stop tracking first, then import again."]) from error
    return ImportedFiles(tuple(f"{Path(path).name.removesuffix(PIPELINE_SUFFIX)}@{source}" for path in pipelines),
                         tuple(f"{Path(path).stem}@{source}" for path in models))


def _pipeline_file(pipeline_id: str, user_root: Path | str | None) -> Path:
    return user_pipelines_folder(user_root) / f"{pipeline_id}{PIPELINE_SUFFIX}"


def _read(path: Path) -> dict[str, Any]:
    """The mapping of a YAML file, or an empty one."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _source_of(path: Path) -> str | None:
    source = _read(path).get("source")
    return source.get("name") if isinstance(source, dict) else None


def _copy(
    folder: Path, stage: Path, source: str, models: Collection[str], pipelines: Collection[str], schemas: Collection[str], user_root: Path | str | None,
) -> tuple[list[tuple[Path, Path]], list[str]]:
    """Copy each file to the stage. Return the moves to the user root, and the problems. It copies nothing else that is in the folder."""
    root, moves, problems = resolve_user_root(user_root), [], []

    def take(path: str, place: str, target: Path) -> bool:
        file = folder / path
        if Path(path).as_posix() != place or not file.resolve().is_relative_to(folder) or not file.is_file():
            problems.append(f"{path}: the file must be at {place}.")
            return False
        (stage / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, stage / place)
        moves.append((stage / place, target))
        return True

    for path in schemas:
        name = Path(path).name
        take(path, f"{SCHEMAS}/{name}", root / SCHEMAS / name)
    for path in models:
        model_id = Path(path).stem
        if not take(path, f"{source}/{model_id}/{model_id}.yaml", root / source / model_id):
            continue
        moves[-1] = (stage / source / model_id, root / source / model_id)  # the whole folder, so no file of an old import stays
        if _source_of(folder / path) != source:
            problems.append(f"{path}: `source.name` must be {source}.")
        for name in _onnx_names(_read(folder / path)):
            file = (folder / path).parent / name
            if Path(name).name != name or file.is_symlink() or not file.is_file():
                problems.append(f"{path}: the ONNX file {name} is not beside the sidecar.")
            else:
                shutil.copyfile(file, stage / source / model_id / name)
    for path in pipelines:
        name = Path(path).name
        if take(path, f"pipelines/{name}", user_pipelines_folder(user_root) / name) and _source_of(folder / path) != source:
            problems.append(f"{path}: `source.name` must be {source}.")
    return moves, problems


def _onnx_names(sidecar: dict[str, Any]) -> list[str]:
    """The files that a sidecar names. A sidecar with another form gives none, and its check then has the reason."""
    try:
        return [str(artifact["filename"]) for size in sidecar["sizes"].values() for artifact in size["onnx"]["precision_artifacts"].values()]
    except (AttributeError, KeyError, TypeError):
        return []


def _taken(moves: list[tuple[Path, Path]], source: str, replace: Collection[str], user_root: Path | str | None) -> list[str]:
    """What the import would replace with no word of the user."""
    problems, new_ids = [], {place.name for _, place in moves if place.parent.name == source}
    for new, place in moves:
        if not place.exists():
            continue
        if place.parent.name == source:
            taken, name = place.name not in replace, place.name
        elif place.parent.name == SCHEMAS:
            users = [path.stem for path in (resolve_user_root(user_root) / source).glob("*/*.yaml")
                     if path.stem not in new_ids and (_read(path).get("keypoint") or {}).get("landmark_schema") == place.stem]
            if users and place.read_bytes() != new.read_bytes():
                problems.append(f"The landmark schema {place.stem} belongs to {', '.join(users)}, which stays. Give the new one another name.")
            continue
        else:
            name = place.name.removesuffix(PIPELINE_SUFFIX)
            if _source_of(place) != source:  # all sources share this folder
                problems.append(f"Another pipeline on this computer has the id {name}. Give another name.")
                continue
            taken = name not in replace
        if taken:
            problems.append(f"{name} is on this computer already.")
    return list(dict.fromkeys(problems))


def _model_problems(stage: Path, count: int) -> list[str]:
    entries = [entry for entry in list_detectors(stage, full_hash=True) if entry.sidecar_path and entry.sidecar_path.is_relative_to(resolve_user_root(stage))]
    problems = [f"{entry.key}: {entry.unavailable_reason}" for entry in entries if not entry.available]
    # The catalog skips a file with no `schema_version` and no `model_id`.
    return problems or ([] if len(entries) == count else ["One of the files of the models is not a sidecar."])


def _pipeline_problems(places: list[Path], user_root: Path | str | None) -> list[str]:
    files = {place for place in places if place.name.endswith(PIPELINE_SUFFIX)}
    if not files:
        return []
    keys = {entry.key for entry in scan_pipelines(user_root) if entry.path in files}
    # An offer, and not the catalog entry: a pipeline can use a model of a source that the user must still download.
    problems = [f"{offer.key}: {offer.problem}" for offer in list_pipeline_offers(user_root) if offer.key in keys and offer.problem]
    return problems or ([] if len(keys) == len(files) else ["One of the files of the pipelines is not a pipeline."])


@contextlib.contextmanager
def stage_folder(parent: Path) -> Iterator[str]:
    """A temporary folder for one import. It first deletes what a killed import left, but never a folder that can hold the old files of the user."""
    for left in parent.glob(f"{STAGE}-*"):
        if not (left / OLD).exists():
            shutil.rmtree(left, ignore_errors=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=f"{STAGE}-", ignore_cleanup_errors=True) as temporary:
        yield temporary


@contextlib.contextmanager
def moved(moves: list[tuple[Path, Path]], old: Path) -> Iterator[None]:
    """Move each new file or folder to its place, and what was there to `old`. An error, also one in the block, moves everything back."""
    old.mkdir()
    done: list[tuple[Path, Path]] = []
    try:
        for index, (new, place) in enumerate(moves):
            place.parent.mkdir(parents=True, exist_ok=True)
            for source, target in ((place, old / str(index)), (new, place)):
                if source.exists():
                    source.rename(target)
                    done.append((source, target))
        yield
    except BaseException:
        for source, target in reversed(done):
            target.rename(source)
        raise


__all__ = ["ImportRefusedError", "ImportedFiles", "import_files", "replace_question"]
