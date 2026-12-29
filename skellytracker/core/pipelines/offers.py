"""The pipelines that an application offers to its user, with each fact and text that it shows.

    list_pipeline_offers()       # in the order of the menu, with one default
    load_offered_pipeline(key)   # the config of `<key>`, also of a file of the user
    refresh_pipeline_offers()    # get the small description files of the online repositories

An application holds no list of pipelines of its own. It saves the key of the choice of its user.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from skellytracker.core.detectors.models import sources
from skellytracker.core.io.pipeline_observations import (
    ObservationLayout,
    observation_layout,
)
from skellytracker.core.pipelines._runtime.resolve import MISSING_DEPENDENCY
from skellytracker.core.pipelines.catalog import (
    PipelineEntry,
    PipelineNotFoundError,
    PipelineUnavailableError,
    get_pipeline,
    scan_pipelines,
)
from skellytracker.core.pipelines.config import PipelineConfig
from skellytracker.core.pipelines.editing import find_entry, pipeline_problems
from skellytracker.core.pipelines.loading import (
    check_pipeline,
    load_pipeline,
    plan_pipeline_download,
    read_pipeline_file,
)

_BUILT_IN = {
    "yolox-rtmw-wholebody": "body, hands and face. The best choice for most recordings.",
    "yolox-rtmw-wholebody-high-res": "the same points from a larger image of the person: more accurate, and slower.",
    "mediapipe-holistic-tasks": "body, hands and face with the models of Google. It runs on the CPU.",
    "mediapipe-hands-tasks": "up to two hands. It runs on the CPU.",
}
"""The built-in pipelines in the order of preference, with the text for a menu: the `description` of a file is for its
developers. The first one is the default."""
_ORDER = tuple(_BUILT_IN)
_CHANNELS = ("builtin", "prod", "experimental", "user")


@dataclass(frozen=True)
class PipelineOffer:
    """One pipeline for the menu of an application."""

    key: str
    name: str
    description: str
    """What it finds and when to use it, in a few words: a text that can follow the name."""
    version: str
    is_default: bool
    experimental: bool
    made_by_user: bool
    problem: str | None
    """Why the pipeline cannot track, as a sentence for the user. None also when only its model files are absent."""
    needs_download: bool
    """True when no precision has each of its model files. `plan_run_download` gives what one choice of the user needs."""
    needs_execution_provider: bool
    """False for a pipeline that runs only on the CPU."""
    layout: ObservationLayout | None
    """What the pipeline finds. None with a `problem`."""


@dataclass(frozen=True)
class PrecisionText:
    key: str
    label: str
    description: str


_AUTO_PRECISION = PrecisionText("auto", "Auto", "FP16 on a graphics card that supports it well, and FP32 on the CPU.")
_PRECISIONS = {
    "fp16": PrecisionText("fp16", "FP16", "usually faster on a graphics card, with a very small loss of accuracy."),
    "fp32": PrecisionText("fp32", "FP32", "full accuracy, and usually slower on a graphics card."),
}


def precision_texts(precisions: tuple[str, ...]) -> list[PrecisionText]:
    """Auto and each of `PipelineCheck.precisions`, with the texts for a settings screen. The key `auto` stands for no choice."""
    return [_AUTO_PRECISION, *(_PRECISIONS.get(key, PrecisionText(key, key.upper(), "")) for key in precisions)]


def list_pipeline_offers(user_root: Path | str | None = None) -> list[PipelineOffer]:
    """Return the newest version of each pipeline: the built-in ones, the experimental ones, then the files of the user.

    A pipeline of a repository that the user stopped is in the list only when its model files are on the computer.
    """
    def place(entry: PipelineEntry) -> tuple[int, int, str]:
        name = entry.key.partition("@")[0]
        return _CHANNELS.index(entry.channel), _ORDER.index(name) if name in _ORDER else len(_ORDER), entry.name.lower() or name

    newest: dict[str, PipelineEntry] = {}
    for entry in scan_pipelines(user_root):
        if not entry.superseded:
            newest.setdefault(entry.key, entry)
    by_name = {source.name: source for source in sources.list_model_sources(user_root)}
    look_online = sources.online(user_root)
    found = [(by_name.get(entry.source), _offer(entry, user_root)) for entry in sorted(newest.values(), key=place)]
    return [replace(offer, experimental=source is not None and source.experimental) for source, offer in found
            if not (offer.needs_download and source is not None and is_off(source, look_online))]


def is_off(source: sources.ModelSourceEntry, look_online: bool) -> bool:
    """True for a repository that the user stopped. Only what is on the computer already is then offered."""
    return source.repository is not None and not (look_online and source.enabled)


def default_pipeline_key() -> str:
    return f"{_ORDER[0]}@{sources.BUILTIN_SOURCE}"


def _reason(entry: PipelineEntry, error: Exception, user_root: Path | str | None) -> str:
    """Why the pipeline does not load, in one line for a menu. The error of a file has the layout of a log."""
    if entry.channel == "user":
        try:
            if problems := pipeline_problems(read_pipeline_file(entry.path)):
                return problems[0].message
        except (ValueError, OSError):
            pass  # no YAML or no mapping: the error itself says so
    return " ".join(str(error.args[0] if isinstance(error, KeyError) else error).split())


def _offer(entry: PipelineEntry, user_root: Path | str | None) -> PipelineOffer:
    problem, needs_download, needs_ep, layout = None, False, False, None
    try:
        entry = get_pipeline(f"{entry.key}=={entry.version}", user_root)
        config = load_pipeline(entry.path, user_root=user_root)
        check = check_pipeline(config, user_root=user_root)
        needs_ep = check.needs_execution_provider
        layout = pipeline_layout(config, user_root)
        plans = (plan_pipeline_download(config, user_root=user_root, select=lambda *_, precision=precision: precision)
                 for precision in check.precisions or (None,))
        needs_download = all(plan.items for plan in plans)
        missing = [warning.message for warning in entry.warnings if warning.code == MISSING_DEPENDENCY]
        if missing and not needs_download:
            problem = "; ".join(missing)
    except (PipelineUnavailableError, PipelineNotFoundError, ValueError, OSError) as exc:
        problem = _reason(entry, exc, user_root)
    return PipelineOffer(
        entry.key, entry.name or entry.key.partition("@")[0], _menu_text(entry), entry.version, entry.key == default_pipeline_key(),
        False, entry.channel == "user", problem, needs_download, needs_ep, None if problem else layout)


def _menu_text(entry: PipelineEntry) -> str:
    first_paragraph = " ".join(entry.description.strip().partition("\n\n")[0].split())
    return _BUILT_IN.get(entry.key.partition("@")[0], first_paragraph) if entry.channel == "builtin" else first_paragraph


def pipeline_layout(config: PipelineConfig, user_root: Path | str | None = None) -> ObservationLayout:
    """What `config` finds. Raise `ValueError`, with a sentence for the user, when an application cannot track with it."""
    if config.instrumentation.taps:
        raise ValueError("The pipeline has taps, which are only for tests.")
    return observation_layout(check_pipeline(config, user_root=user_root).output_schema)


def load_offered_pipeline(key: str | None = None, user_root: Path | str | None = None) -> PipelineConfig:
    """Load the pipeline of an offer. With None, load the default. Raise as `load_pipeline`, with a sentence for the user."""
    entry = find_entry(key or default_pipeline_key(), scan_pipelines(user_root))
    return load_pipeline(f"{entry.key}=={entry.version}", user_root=user_root)


def refresh_pipeline_offers(user_root: Path | str | None = None, *, wanted: str | None = None, force: bool = False) -> str | None:
    """Get the description files of the online repositories. It downloads no model. Return why it did not work, or None.

    It asks each repository one time each day, and at once with `force` or when the pipeline `wanted` is not on this computer.
    It uses no network after `set_online(False)`.
    """
    if wanted is not None and _present(wanted, user_root):
        return None
    if wanted is not None and wanted.partition("==")[0].endswith((f"@{sources.USER_SOURCE}", f"@{sources.BUILTIN_SOURCE}")):
        return f"The pipeline {wanted} is not on this computer."
    from skellytracker.core.detectors.models.source_refresh import refresh_model_sources
    failed = [check for check in refresh_model_sources(user_root, force=force or wanted is not None) if check.error is not None]
    if wanted is not None and _present(wanted, user_root):
        return None
    if failed:
        return " ".join(f"Could not check {sources.HUGGING_FACE}{check.repository} ({check.error})." for check in failed)
    if wanted is None:
        return None
    if not sources.online(user_root):
        return f"The pipeline {wanted} is not on this computer, and online pipeline repositories are off."
    return f"The pipeline {wanted} is not on this computer, and it is no longer available."


def _present(key: str, user_root: Path | str | None) -> bool:
    try:
        find_entry(key, scan_pipelines(user_root))
    except PipelineNotFoundError:
        return False
    return True


__all__ = [
    "PipelineOffer",
    "PrecisionText",
    "default_pipeline_key",
    "list_pipeline_offers",
    "load_offered_pipeline",
    "pipeline_layout",
    "precision_texts",
    "refresh_pipeline_offers",
]
