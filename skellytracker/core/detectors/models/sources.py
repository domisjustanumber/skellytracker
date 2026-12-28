"""The model sources: the places that hold sidecars, pipeline files and ONNX files (decision T0C1).

    list_model_sources()                          # the sources of the project, then the sources of the user
    add_model_source("lab", folder="D:/models")   # a local folder
    add_model_source("lab-hf", repository="owner/name")   # a Hugging Face model repository, or its address
    add_model_repository("https://huggingface.co/owner/name", experimental=True)   # the same, with a name that this makes
    update_model_source("lab-hf", enabled=False)  # no online check of this repository
    set_online(False)                             # no online check at all
    remove_model_source("lab")

The sources of the project are in the package file `core/model_zoo/model_sources.yaml`: `prod` and
`experimental`. The sources of the user are in the file `sources.yaml` beside the user root. A person
can also edit that file. These functions use no network.

Each source has a root: a local folder in the storage layout, with a folder `pipelines/` for its
pipeline files. The root of a `folder` source is that folder. The root of a `repository` source is
`sources/<name>/` beside the user root: it holds the files of the repository that a download wrote
(`refresh_model_source` of `source_refresh.py` writes its `.yaml` files).
The detector catalog and the pipeline catalog scan each root that exists. `channel` is `prod`,
`experimental` or `user`. The catalogs give `builtin` for the package root and `user` for the user root.

The rules of the sources (decision T0C1):

- The package holds only the sidecars and the pipeline files of the built-in pipelines. Each other
  sidecar, pipeline file and ONNX file is in a repository.
- A source is a local folder or a Hugging Face repository. No other web address is a source.
- A repository holds no index file and no hash file: its list comes from the file-list API, at one
  commit. The package does not use `huggingface_hub`.
- The start of an application uses no network.
- The place of a file gives its channel. A sidecar has no channel field.
- `experimental` of a source of the user is a label for an application. Its channel stays `user`
  (decision 7QKD).
- `online: false` at the top level of `sources.yaml` stops each online check, and `enabled: false` of a
  source stops its own. Files that are on the computer stay in use.
- A source holds pipeline files in the same way as sidecars. A refresh gets each sidecar that a
  pipeline of the source pins, and the download plan of the pipeline gives the ONNX files of these
  sidecars.
- `model_sources.yaml` gives one commit of `prod`, as `revision`. The ONNX files of the built-in
  pipelines download from that commit. The list of each repository reads the head commit. The
  history of `prod` must not be squashed. `files` of `prod` gives the size of each of these files, for the
  download plan. The sidecars hold their hashes (decision 6NEN).
- The landmark schema registry does not read the root of a source. For now, a sidecar of a source
  can use only a landmark schema of the package. A sidecar with an other schema is not usable.
- `mediapipe` of `model_sources.yaml` gives the task files of MediaPipe, with their hashes
  (`mediapipe_files.py`, decision 7QKD).
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from skellytracker.core.model_spec.landmark_schemas import PACKAGE_SIDECAR_ROOT
from skellytracker.core.model_spec.resolution import lexical_path

logger = logging.getLogger(__name__)

PROJECT_SOURCES_FILE = PACKAGE_SIDECAR_ROOT / "model_sources.yaml"
USER_SOURCES_FILE = "sources.yaml"
SOURCES_FOLDER = "sources"
STATE_FILE = "source.json"
HUGGING_FACE = "https://huggingface.co/"
BUILTIN_SOURCE = "skellytracker"
USER_SOURCE = "user"
USER_FIELDS = {"experimental", "enabled"}
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*")
_REVISION = re.compile(r"[0-9a-f]{40}")


class ModelSourceError(ValueError):
    """A model source is not valid: its name, its folder, its repository or its file."""


@dataclass(frozen=True)
class ModelSourceEntry:
    """One model source. Exactly one of `folder` and `repository` is given.

    `revision` is the pinned commit of a repository, or None. `root` is the local folder that the
    catalogs scan. It can be absent: a repository with no download has no root folder yet.
    `commit` and `fetched_at` are the commit and the UTC time of the last refresh of a repository
    (`refresh_model_source`). They are None for a folder, and for a repository that is not fetched.
    `files` is the size of each ONNX file at `revision` by its path, only for a source of the project.
    """

    name: str
    channel: str
    root: Path
    folder: Path | None = None
    repository: str | None = None
    revision: str | None = None
    commit: str | None = None
    fetched_at: str | None = None
    files: dict[str, int] = field(default_factory=dict)
    experimental: bool = False
    enabled: bool = True
    """False for a source of the user that no online check reads."""


def _beside_user_root(user_root: Path | str | None) -> Path:
    from skellytracker.core.detectors.models.catalog import (
        resolve_user_root,  # the catalog imports this module
    )

    return resolve_user_root(user_root).parent


def _data(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"sources": {}}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ModelSourceError(f"the sources file {path} does not parse: {exc}") from None
    return data if isinstance(data, dict) else {}


def _rows(path: Path) -> dict[str, dict[str, Any]]:
    rows = _data(path).get("sources")
    if not isinstance(rows, dict) or not all(isinstance(name, str) and isinstance(row, dict) for name, row in rows.items()):
        raise ModelSourceError(f"the sources file {path} must hold a mapping `sources` of a name to a mapping")
    return rows


def _source(name: str, row: dict[str, Any], channel: str, beside: Path) -> ModelSourceEntry:
    folder, repository, revision = row.get("folder"), row.get("repository"), row.get("revision")
    if not _NAME.fullmatch(name):
        raise ModelSourceError(f"the source name {name!r} must be lower-case letters, digits and `-`")
    if (folder is None) == (repository is None):
        raise ModelSourceError(f"the source {name!r} must give exactly one of `folder` and `repository`")
    if unknown := set(row) - {"folder", "repository", "revision"} - (USER_FIELDS if channel == USER_SOURCE else {"files"}):
        raise ModelSourceError(f"the source {name!r} has unknown fields: {sorted(unknown)}")
    experimental, enabled = row.get("experimental", channel == "experimental"), row.get("enabled", True)
    if not isinstance(experimental, bool) or not isinstance(enabled, bool):
        raise ModelSourceError(f"`experimental` and `enabled` of the source {name!r} must be true or false")
    if repository is not None:
        if isinstance(repository, str) and repository.startswith(HUGGING_FACE):  # the address form
            repository = repository[len(HUGGING_FACE) :].rstrip("/")
        if not isinstance(repository, str) or not _REPOSITORY.fullmatch(repository):
            raise ModelSourceError(f"the repository of the source {name!r} must be `<owner>/<name>` of Hugging Face; it is {repository!r}")
        if revision is not None and not (isinstance(revision, str) and _REVISION.fullmatch(revision)):
            raise ModelSourceError(f"the revision of the source {name!r} must be a full commit id of 40 hex digits")
        root = beside / SOURCES_FOLDER / name
        try:
            state = json.loads((root / STATE_FILE).read_text(encoding="utf-8"))
            commit, fetched_at = str(state["commit"]), str(state["fetched_at"])
        except (OSError, ValueError, KeyError, TypeError):
            commit = fetched_at = None  # not fetched
        return ModelSourceEntry(name, channel, root, None, repository, revision, commit, fetched_at, row.get("files") or {}, experimental, enabled)
    if not isinstance(folder, str) or not Path(folder).is_absolute() or revision is not None:
        raise ModelSourceError(f"the folder of the source {name!r} must be an absolute path, with no `revision`; it is {folder!r}")
    return ModelSourceEntry(name, channel, lexical_path(folder), lexical_path(folder), experimental=experimental, enabled=enabled)


def list_model_sources(user_root: Path | str | None = None) -> list[ModelSourceEntry]:
    """Return the sources of the project, then the sources of the user in the order of their file.

    `user_root` is the user root, as for `list_detectors`. Raise `ModelSourceError` when a file is
    not valid. A source of the user with the name of a source of the project is not in the list: a new
    release can bring that name, and `skipped_model_sources` gives it.
    """
    beside = _beside_user_root(user_root)
    project = _rows(PROJECT_SOURCES_FILE)
    found = [_source(name, row, name, beside) for name, row in project.items()]
    for name, row in _rows(beside / USER_SOURCES_FILE).items():
        if name in _reserved():
            logger.warning("the source %s of %s is not used: the project has a source with this name", name, beside / USER_SOURCES_FILE)
        else:
            found.append(_source(name, row, "user", beside))
    return found


def _reserved() -> set[str]:
    return {*_rows(PROJECT_SOURCES_FILE), BUILTIN_SOURCE, USER_SOURCE}


def skipped_model_sources(user_root: Path | str | None = None) -> list[str]:
    """The names in `sources.yaml` that no catalog uses, because the project now has a source with the same name."""
    return sorted(_reserved() & set(_rows(_beside_user_root(user_root) / USER_SOURCES_FILE)))


def online(user_root: Path | str | None = None) -> bool:
    """False when the user stopped each online check (`set_online`)."""
    return _data(_beside_user_root(user_root) / USER_SOURCES_FILE).get("online", True) is not False


def set_online(value: bool, user_root: Path | str | None = None) -> None:
    """Permit or stop each online check of a repository. A download that the user starts is no online check."""
    beside = _beside_user_root(user_root)
    _write(beside, _rows(beside / USER_SOURCES_FILE), value)


def _write(beside: Path, rows: dict[str, dict[str, Any]], look_online: bool | None = None) -> None:
    if look_online is None:
        look_online = _data(beside / USER_SOURCES_FILE).get("online", True) is not False
    data = ({} if look_online else {"online": False}) | {"sources": rows}
    beside.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=beside, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
        yaml.safe_dump(data, stream, sort_keys=False)
    os.replace(temporary, beside / USER_SOURCES_FILE)


def add_model_source(
    name: str, *, folder: Path | str | None = None, repository: str | None = None, experimental: bool = False,
    user_root: Path | str | None = None,
) -> ModelSourceEntry:
    """Add a source of the user to `sources.yaml` and return it. Give a local folder or a Hugging Face repository.

    Raise `ModelSourceError` for a name that a source has, for a reserved name, for a folder that
    is not an existing folder, and for a repository that is not `<owner>/<name>`. It uses no network.
    """
    beside = _beside_user_root(user_root)
    if name in _reserved() | set(_rows(beside / USER_SOURCES_FILE)):
        raise ModelSourceError(f"a source has the name {name!r}, or the name is reserved")
    row: dict[str, Any] = {"repository": repository} if folder is None else {"folder": str(Path(folder).absolute()), "repository": repository}
    row = {field: value for field, value in row.items() if value is not None} | ({"experimental": True} if experimental else {})
    source = _source(name, row, "user", beside)
    if source.folder is not None and not source.folder.is_dir():
        raise ModelSourceError(f"the folder of the source {name!r} is not an existing folder: {source.folder}")
    _write(beside, _rows(beside / USER_SOURCES_FILE) | {name: row})
    return source


def add_model_repository(address: str, *, experimental: bool = False, user_root: Path | str | None = None) -> ModelSourceEntry:
    """Add a Hugging Face repository by its address or its `<owner>/<name>`, and make a name for the source.

    Raise `ModelSourceError`, with a sentence for the user, for another address and for a repository that is a source already.
    """
    address = address.strip()
    path = address.removeprefix(HUGGING_FACE).removeprefix(HUGGING_FACE.removeprefix("https://")).strip("/")
    if "://" in path or not _REPOSITORY.fullmatch(path):
        raise ModelSourceError(f"{address or 'An empty address'} is not a Hugging Face repository. It must look like {HUGGING_FACE}owner/name.")
    known = list_model_sources(user_root)
    if any(source.repository is not None and source.repository.lower() == path.lower() for source in known):
        raise ModelSourceError(f"{path} is in the list already.")
    base = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")[:58]
    taken = _reserved() | set(_rows(_beside_user_root(user_root) / USER_SOURCES_FILE))
    name = next(name for name in (base, *(f"{base}-{number}" for number in range(2, 1000))) if name not in taken)
    return add_model_source(name, repository=path, experimental=experimental, user_root=user_root)


def update_model_source(
    name: str, *, experimental: bool | None = None, enabled: bool | None = None, user_root: Path | str | None = None
) -> ModelSourceEntry:
    """Change a source of the user, and return it. `None` keeps a value. An unknown name is a `ModelSourceError`."""
    beside = _beside_user_root(user_root)
    rows = _user_rows(name, beside)
    for field_name, value, default in (("experimental", experimental, False), ("enabled", enabled, True)):
        if value is not None:
            rows[name].pop(field_name, None)
            rows[name] |= {} if value is default else {field_name: value}
    source = _source(name, rows[name], "user", beside)
    _write(beside, rows)
    return source


def _user_rows(name: str, beside: Path) -> dict[str, dict[str, Any]]:
    rows = _rows(beside / USER_SOURCES_FILE)
    if name not in rows:
        raise ModelSourceError(f"the user has no source {name!r}; the sources of the user are {sorted(rows)}")
    return rows


def remove_model_source(name: str, user_root: Path | str | None = None) -> None:
    """Remove a source of the user from `sources.yaml`. It deletes no model file. An unknown name is a `ModelSourceError`."""
    beside = _beside_user_root(user_root)
    rows = _user_rows(name, beside)
    del rows[name]
    _write(beside, rows)


__all__ = [
    "ModelSourceEntry",
    "ModelSourceError",
    "add_model_repository",
    "add_model_source",
    "list_model_sources",
    "online",
    "remove_model_source",
    "set_online",
    "skipped_model_sources",
    "update_model_source",
]
