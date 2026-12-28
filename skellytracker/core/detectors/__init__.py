from skellytracker.core.detectors.detector_base_classes import (
    KEYPOINT_DETECTOR_REGISTRY,
    OBJECT_DETECTOR_REGISTRY,
    KeypointDetector,
    ObjectDetector,
    build_keypoint_detector,
    build_object_detector,
)
from skellytracker.core.detectors.factory import create_detector
from skellytracker.core.detectors.models.catalog import (
    ArtifactEntry,
    DetectorDescription,
    DetectorEntry,
    DetectorNotFoundError,
    DetectorUnavailableError,
    describe_detector,
    get_detector,
    list_detectors,
    load_detector_sidecar,
)
from skellytracker.core.detectors.models.model_download import (
    ArtifactDownloadError,
    DownloadCancelledError,
    ModelDownloadItem,
    ModelDownloadPlan,
    download_models,
    plan_model_download,
)
from skellytracker.core.detectors.models.source_refresh import (
    SourceCheck,
    SourceRefreshResult,
    refresh_model_source,
    refresh_model_sources,
)
from skellytracker.core.detectors.models.sources import (
    ModelSourceEntry,
    ModelSourceError,
    add_model_repository,
    add_model_source,
    list_model_sources,
    remove_model_source,
    set_online,
    skipped_model_sources,
    update_model_source,
)
from skellytracker.core.legacy.detectors.object_detectors.keypoint_bbox import (
    KeypointBoundingBoxDetector,
    KeypointBoundingBoxDetectorConfig,
)
from skellytracker.core.legacy.detectors.object_detectors.precomputed import (
    PrecomputedObjectDetector,
    PrecomputedObjectDetectorConfig,
)

# Register concrete detector implementations here:
#
#   from skellytracker.core.legacy.detectors.object_detectors.yolox import YoloxPersonDetector
#   OBJECT_DETECTOR_REGISTRY["yolox_person"] = YoloxPersonDetector
#
#   from skellytracker.core.legacy.detectors.keypoint_detectors.rtmpose import RTMPoseKeypointDetector
#   KEYPOINT_DETECTOR_REGISTRY["rtmpose"] = RTMPoseKeypointDetector

__all__ = [
    "KEYPOINT_DETECTOR_REGISTRY",
    "OBJECT_DETECTOR_REGISTRY",
    "ArtifactDownloadError",
    "ArtifactEntry",
    "DetectorDescription",
    "DetectorEntry",
    "DetectorNotFoundError",
    "DetectorUnavailableError",
    "DownloadCancelledError",
    "KeypointBoundingBoxDetector",
    "KeypointBoundingBoxDetectorConfig",
    "KeypointDetector",
    "ModelDownloadItem",
    "ModelDownloadPlan",
    "ModelSourceEntry",
    "ModelSourceError",
    "ObjectDetector",
    "PrecomputedObjectDetector",
    "PrecomputedObjectDetectorConfig",
    "SourceCheck",
    "SourceRefreshResult",
    "add_model_repository",
    "add_model_source",
    "build_keypoint_detector",
    "build_object_detector",
    "create_detector",
    "describe_detector",
    "download_models",
    "get_detector",
    "list_detectors",
    "list_model_sources",
    "load_detector_sidecar",
    "plan_model_download",
    "refresh_model_source",
    "refresh_model_sources",
    "remove_model_source",
    "set_online",
    "skipped_model_sources",
    "update_model_source",
]
