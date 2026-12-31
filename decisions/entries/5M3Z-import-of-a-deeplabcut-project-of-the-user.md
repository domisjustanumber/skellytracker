# 5M3Z — The import of a DeepLabCut project of the user

**Status:** superseded by [T6XK](T6XK-import-of-files-that-another-program-made.md), 2026-12-30 (user). Accepted 2026-12-28 (user).

## Decision

1. **Import.** `import_project()` in `core/library` converts a DeepLabCut project on the computer of the user. It writes a sidecar, a
   landmark schema and a pipeline as files of the user. `source.name` is `deeplabcut`, and the version is always `1.0.0`: a new import
   with the same name replaces the old one, after the application asks its user.
2. **Converter.** The converter is the repository `DeepLabCut-Exporter`. It runs in its own Python environment and never in the
   process of skellytracker, because DeepLabCut needs PyTorch. `install_converter()` gets its files from one commit, and a release of
   `uv` for this platform. The code holds the SHA-256 of each one. `uv` makes the environment from the lock file of the converter.
3. **Folder.** The environment is in `deeplabcut_converter/` of the downloads folder. The list of
   [ADR-7QKD](7QKD-one-downloads-folder-with-a-list-and-removal.md) shows it, and "delete all" deletes it. The imported models stay.
4. **All or nothing.** An import writes in a temporary folder beside the user root and loads the result there with each check of the
   sidecar and of the pipeline. Only then it goes to its place. An error on the way
   moves the old files back. A replace deletes the whole folder of the old model, also a file that the user put there. The question
   before it names each other pipeline that uses the old model, because a pipeline holds the hash of its model.
5. **License.** The import does no license research. Each license value is `unknown`, and the reason says that the user gave none.

## Reason

- Users train their models in DeepLabCut, and each project has its own points. There is no model to publish.
- A conversion with PyTorch and DeepLabCut needs about 1.4 GB. Most users never need it, so it is not in the installer.

## Consequences

- The first import needs a network. Each later import needs none.
- A new version of the converter needs a new commit and new hashes in `deeplabcut_converter.py`.
- The import takes only what the converter takes: projects of DeepLabCut 3 with PyTorch, one animal, and a ResNet or HRNet model
  with heatmaps.

## Alternatives rejected

- **The converter as an extra of skellytracker.** Its versions of PyTorch and NumPy would limit those of the application.
- **A sidecar from the converter.** The format of the sidecar would then have two owners.
