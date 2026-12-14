# J400 — No workflow publishes to PyPI; 2.0.0 and later ship only through the installers

**Status:** absorbed into [`AGENTS.md#versions-and-releases`](../../AGENTS.md#versions-and-releases), [`tools/write_build_info.py`](../../tools/write_build_info.py), [`tools/check_dist_onnx.py`](../../tools/check_dist_onnx.py), 2026-12-14 (user; PR: pending).

## Decision

1. **Release path.** skellytracker 2.0.0, its pre-releases and each later version ship only through
   the installers of the product. No version from `2.0.0-alpha.0` goes to PyPI.
2. **The workflow goes.** `.github/workflows/flit_publish_to_pypi.yml` is deleted. A push of a `v`
   tag starts no upload.
3. **The two build tools stay.** `tools/write_build_info.py` and `tools/check_dist_onnx.py` have no
   workflow now. The release build of an installer runs the first one before it builds the wheel, and
   the second one on the wheel.
4. **The install text.** The README and the docs page give the install from source.

## Reason

- The user decided the release path.
- The workflow published on each `v` tag. The release tool of the kit makes such tags. PyPI never lets
  a version number be used again, so one wrong tag could not be taken back.

## Consequences

- `pip install skellytracker` continues to give the last CalVer release, with the old API.
- No installer build runs the two tools yet. Without the first one, a frozen application reports
  `no-commit` ([open-work.md](../open-work.md)).
- The secret `PYPI_TOKEN` of the GitHub repository has no use here. The user can delete it.
