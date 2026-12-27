"""The downloads of an application: one list of everything, and what each license permits (decision 7QKD).

    library = read_library()          # each pipeline, model file and EP, with sizes, sources and licenses

The import loads no `onnxruntime` and no `mediapipe`.
"""
from skellytracker.core.library.inventory import (
    Library,
    LibraryFile,
    LibraryModel,
    LibraryPipeline,
    LibraryProvider,
    LibrarySource,
    read_library,
)
from skellytracker.core.library.licenses import (
    DatasetInfo,
    LicenseInfo,
    LicensePart,
    ModelLicense,
    commercial_use,
    license_info,
    model_license,
    training_terms,
)

__all__ = [
    "DatasetInfo",
    "Library",
    "LibraryFile",
    "LibraryModel",
    "LibraryPipeline",
    "LibraryProvider",
    "LibrarySource",
    "LicenseInfo",
    "LicensePart",
    "ModelLicense",
    "commercial_use",
    "license_info",
    "model_license",
    "read_library",
    "training_terms",
]
