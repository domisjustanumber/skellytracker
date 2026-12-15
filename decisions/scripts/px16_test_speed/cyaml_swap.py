# script-purpose: local-study (it made the evidence of one decision entry; no step runs it)
"""A pytest plugin that makes the libyaml loader the default before the package imports. Evidence of ADR-PX16.

It measured the time of the tests with the libyaml parser before the package code used it. Run it from the
repository root, with the folder of this file on `PYTHONPATH`:

    PYTHONPATH=decisions/scripts/px16_test_speed uv run --no-sync python -m pytest -q -p no:cacheprovider -p cyaml_swap \
        skellytracker/tests/pipelines skellytracker/tests/detectors/test_generic_detectors.py

Leave out `-p cyaml_swap` for the time with the Python parser.
"""
import yaml

yaml.SafeLoader = yaml.CSafeLoader
