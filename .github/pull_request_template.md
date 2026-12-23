## What changes

<!-- One or two sentences. Put one kind of change in a PR. -->

## Model

<!-- Delete this part when the PR adds no model.
The steps: https://github.com/domisjustanumber/skellyspecs/blob/main/model-sidecars/model-addition-workflow/submit-your-work.md#submit-a-model

The place of each file, copied from your payload with no change:
- the sidecar and its fragments: skellytracker/core/model_zoo/detectors/, in the storage layout of the spec
- the reference files `parity/`: skellytracker/tests/sidecar/fixtures/parity/<model_id>/
- `intake.md`: skellytracker/tests/sidecar/fixtures/parity/<model_id>/intake.md
- a new landmark schema: skellytracker/core/model_zoo/landmark_schemas/
Commit no ONNX file. -->

- Hugging Face address and revision (full commit SHA):
- Size and SHA-256 of each ONNX file:
- Repository and commit of the sidecar writer code:
- The skellytracker commit and the skellyspecs commit of your pass:
- Verdict of `batch`:
- Result of `pack --dry-run`:
- Parity numbers (or `to run`):
- Content of `vector-runs.yaml` (or `no host code`):
- The spec PR that the model needs (or `none`):

## Pipeline

<!-- Delete this part when the PR adds no pipeline file.
The steps: https://github.com/domisjustanumber/skellyspecs/blob/main/tracker-pipelines/contributions.md

The place of the file: skellytracker/core/model_zoo/pipelines/ -->

- Content of `pipeline.md`:
- The PRs of its models and of its node types (or `none`):

## Checks

- [ ] `uv run python tools/run_checks.py` passes.
- [ ] The diff and this text have no private data.
