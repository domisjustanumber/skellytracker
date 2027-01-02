"""What the licenses of a model permit (decision 7QKD item 5)."""
import pytest

from skellytracker.core.library import (
    DatasetInfo,
    ModelLicense,
    commercial_use,
    license_info,
    training_terms,
)
from skellytracker.core.library.licenses import model_license
from skellytracker.core.model_spec.model import LicenseSpec


@pytest.mark.parametrize(("identity", "terms"), [
    ("Apache-2.0", "allowed"), ("MIT", "allowed"), ("AGPL-3.0-or-later", "allowed"), ("CC-BY-4.0", "allowed"), ("CC-BY-SA-4.0", "allowed"),
    ("CC-BY-NC-4.0", "not-allowed"), ("CC-BY-NC-SA-4.0", "not-allowed"), ("unknown", "unknown"),
    ("LicenseRef-LaPa-NonCommercial", "check"), ("Some-New-License", "check"), ("OpenRAIL", "check"),
    ("CC-BY-4.0 AND LicenseRef-COCO-Images", "check"), ("CC-BY-NC-4.0 AND LicenseRef-COCO-Images", "not-allowed"),
])
def test_only_a_known_license_is_allowed_and_the_strictest_part_decides(identity, terms):
    assert license_info(identity).terms == terms


def model(weights: str, *data: str) -> ModelLicense:
    return ModelLicense(license_info(weights), tuple(DatasetInfo(name, "training", license_info(name)) for name in data))


def test_a_pipeline_has_the_strictest_license_of_its_models():
    open_model, closed = model("Apache-2.0", "CC-BY-4.0"), model("CC-BY-NC-4.0", "MIT")
    assert commercial_use([open_model]) == "allowed" and commercial_use([open_model, closed]) == "not-allowed"
    assert commercial_use([open_model, None]) == "unknown"


def test_the_training_data_is_apart_from_the_license_of_the_weights():
    assert training_terms([model("Apache-2.0", "CC-BY-4.0")]) == "open"
    assert training_terms([model("Apache-2.0", "CC-BY-4.0"), model("MIT", "unknown", "CC-BY-NC-4.0")]) == "non-commercial"
    assert training_terms([model("Apache-2.0", "unknown", "LicenseRef-X")]) == "unknown"
    assert training_terms([model("Apache-2.0", "LicenseRef-X")]) == "custom"
    assert training_terms([model("Apache-2.0")]) == training_terms([None]) == "unknown"  # no list of the data


def test_training_data_that_nobody_can_confirm_is_never_open_and_keeps_its_limits():
    def data(license: str, **extra: str) -> dict:
        return {"name": license, "use": "training", "license": {"id": license}, **extra}

    def of(*entries: dict) -> ModelLicense:
        return model_license(LicenseSpec.model_validate({"model": {"id": "Apache-2.0"}, "training_data": list(entries)}))

    reason = "Only the paper names it. Checked 2027-01-01."
    assert of(data("CC-BY-4.0")).training == "open"
    unconfirmed = of(data("MIT"), data("CC-BY-4.0", unconfirmed_reason=reason))
    assert unconfirmed.training == "unknown"
    assert [item.confirmed for item in unconfirmed.datasets] == [True, False]
    assert unconfirmed.datasets[0].note is None and unconfirmed.datasets[1].note.startswith("Not confirmed") and reason in unconfirmed.datasets[1].note
    assert of(data("CC-BY-NC-4.0", unconfirmed_reason=reason)).training == "non-commercial"
