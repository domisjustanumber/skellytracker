# T6XK — The import of files that another program made

**Status:** accepted, 2026-12-30 (user).

## Decision

1. **The rejected alternative "a sidecar from the converter" of [ADR-5M3Z](5M3Z-import-of-a-deeplabcut-project-of-the-user.md) is
   now allowed.** A program outside skellytracker can write the sidecar, the landmark schema and the pipeline of a model of the user.
   FreeMoCap does this with its converter plugins (FreeMoCap decision C6WN). This entry supersedes 5M3Z: the DeepLabCut plugin replaces its import and its converter,
   and both left the code before a release had them.
2. **One function.** `import_files()` in `core/library` gets a folder with the layout of a user root, the list of its files, and the
   name of the program. It runs each check of the sidecars and of the pipelines, also the SHA-256 of each ONNX file. It then stores
   all files or none, with the staging of 5M3Z item 4. It copies only the files of the list and the ONNX files that the sidecars name.
3. **Names.** `source.name` of each file is the name of the program. An import never replaces a file of another source. It replaces an
   older import only when the caller gives its id in `replace`. `replace_question()` gives the sentence for the user, with the
   other pipelines that use the old model. A landmark schema that a model which stays uses does not change.
4. **The environment.** `make_environment()` makes a Python environment in a folder from its `uv.lock`, and `environment_python()` gives
   its Python, also after the folder moved. The plugins of FreeMoCap use it.

## Reason

- The program knows what its model needs. A format between the two would be a second description of each model, with its own versions.
- skellytracker still owns the format: it refuses each file that breaks a rule. The program states in its own description which
  versions it writes.
- The hashes of `uv` then have one place.

## Consequences

- skellytracker knows no plugin. It gets a folder and a name.
- A change of a format that refuses older files also breaks the programs that write them.
- `environment_python()` after a move is tested on Windows. The code for macOS and Linux replaces a link and has only a unit test.

## Alternatives rejected

- **A copy into the user root by the caller.** The catalog would read files that no check passed.
- **An export record that skellytracker turns into a sidecar**, as for DeepLabCut. Each new kind of model would need a change here.
