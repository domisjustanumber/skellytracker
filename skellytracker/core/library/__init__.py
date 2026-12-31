"""The downloads of an application: one list of everything, what each license permits, and the removal of a download (decision 7QKD).

    library = read_library()          # each pipeline, model file and EP, with sizes, sources and licenses
    plan_file_download([file_id])     # the plan for `download_models` of single model files
    remove_pipeline(key)              # its model files, but not those that another complete pipeline uses
    remove_files([file_id])           # single model files
    remove_provider(key)              # one downloaded EP
    delete_all_downloads()            # each download of skellytracker, and no file of the user
    import_files(folder, source, ...) # models and pipelines that another program made for the user (decision T6XK)
    make_environment(folder)          # a Python of its own for a program outside the process, such as a converter (decision T6XK)

The import loads no `onnxruntime` and no `mediapipe`.
"""
from skellytracker.core.eps._download import CancelledError, fetch, https_opener
from skellytracker.core.library.environment import (
    ENVIRONMENT_FOLDERS,
    delete_folder,
    environment_python,
    make_environment,
)
from skellytracker.core.library.imports import (
    ImportedFiles,
    ImportRefusedError,
    import_files,
    replace_question,
)
from skellytracker.core.library.inventory import (
    Library,
    LibraryFile,
    LibraryModel,
    LibraryPipeline,
    LibraryProvider,
    LibrarySource,
    file_id,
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
from skellytracker.core.library.removal import (
    delete_all_downloads,
    plan_file_download,
    remove_files,
    remove_pipeline,
    remove_provider,
)
from skellytracker.core.library.results import LibraryError, RemovalResult

__all__ = [
    "ENVIRONMENT_FOLDERS",
    "CancelledError",
    "DatasetInfo",
    "ImportRefusedError",
    "ImportedFiles",
    "Library",
    "LibraryError",
    "LibraryFile",
    "LibraryModel",
    "LibraryPipeline",
    "LibraryProvider",
    "LibrarySource",
    "LicenseInfo",
    "LicensePart",
    "ModelLicense",
    "RemovalResult",
    "commercial_use",
    "delete_all_downloads",
    "delete_folder",
    "environment_python",
    "fetch",
    "file_id",
    "https_opener",
    "import_files",
    "license_info",
    "make_environment",
    "model_license",
    "plan_file_download",
    "read_library",
    "remove_files",
    "remove_pipeline",
    "remove_provider",
    "replace_question",
    "training_terms",
]
