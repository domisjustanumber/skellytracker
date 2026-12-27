# 7QKD — One downloads folder for an application, with a list of its content and removal

**Status:** accepted, 2026-12-27 (user).

This entry replaces item 11 of [ADR-T0C1](T0C1-model-sources-and-user-sources.md) (MediaPipe), and changes its items 2 and 4.
Each other part of that entry stays.

## Decision

1. **One folder.** `use_downloads_folder()` gives skellytracker one folder of an application. The EP packs go to
   `execution_providers/`, the model files to `models/`, and the pipeline files of the user to `pipelines/`. `sources.yaml` and
   `sources/` of the model sources are beside them. With no such folder, each part stays in its place. The bundled folders of
   [ADR-S4T7](S4T7-minimal-and-offline-installers.md) stay read only and go first.
2. **MediaPipe.** `mediapipe` of `model_sources.yaml` gives the address, the size, the SHA-256 and the license of each task file
   that a pipeline can use. A download of one checks the hash, and the download plan of a pipeline holds it. The task files that
   only the `Tracker` uses download as before.
3. **Sources of the user.** Each one has `experimental` and `enabled`. `experimental` is only a label: the channel stays `user`.
   `online: false` in `sources.yaml` stops each online check. A source of the user with the name of a source of the project is
   skipped with a warning, and the other sources stay.
4. **Online check.** `refresh_model_sources()` reads the list of each enabled repository, also of `prod`. An application can run it
   one time each day, and at once when its user asks. A repository that does not answer does not stop the others.
5. **One list.** `core/library` gives each pipeline, model file and EP with its size, its state, its source and its licenses. A
   pipeline has no license of its own: it has those of its models. `commercial_use()` reads a table of license ids. An id that is
   not in the table is never "allowed".
6. **Removal.** The remove of a pipeline deletes its model files, but not a file that another complete pipeline uses. A remove
   deletes only a file that skellytracker downloaded: `.downloads.json` in the folder of the model files records them.
7. **A start needs one precision.** A download of a pipeline gets each precision. A start needs only the one that the run selects.

## Reason

- A user must find, measure and delete what an application downloaded. The files were in four folders.
- The user can put own model files in the same `models/` folder, so a folder alone does not tell whose file it is.
- Google replaced the Holistic task file in January 2026 at the same address. With no hash, two users of one release can have
  different models.
- An error for a name in `sources.yaml` stopped the whole catalog, so a new release could stop the application of a user.

## Consequences

- When Google replaces a pinned task file, a new download fails with `hash-mismatch` until a release has the new hash. A file that
  is present stays in use.
- Files in the old folders are not moved: the EP store and the download folder were in no upstream release.

## Alternatives rejected

- **A variable for each part.** An application would have to know the parts, and a new part would be a change of each application.
- **A license field of a pipeline.** It can become wrong when a model of the pipeline changes.
- **Delete the whole folder.** It also deletes the files of the user.
