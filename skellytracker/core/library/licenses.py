"""What the license of a model file permits, in the words of an application (decision 7QKD item 5).

The texts of the licenses decide. This module only sorts the ids of the sidecars, so that a user can filter them. An id that
is not in the table is `check` and never `allowed`.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from skellytracker.core.model_spec.model import LicenseObject, LicenseSpec

Terms = Literal["allowed", "not-allowed", "check", "unknown"]
"""Commercial use: `check` is a license with its own terms, and `unknown` is a license that nobody found."""
TrainingTerms = Literal["open", "non-commercial", "custom", "unknown"]

_ALLOWED = re.compile(
    r"(Apache-2\.0|MIT|MIT-0|ISC|Zlib|BSD-[23]-Clause|CC0-1\.0|Unlicense|CC-BY(-SA)?-[234]\.0|MPL-2\.0|(A|L)?GPL-[23](\.[01])?(-only|-or-later)?)")
_NOT_ALLOWED = re.compile(r"CC-BY-NC(-SA|-ND)?-[0-9.]+")


@dataclass(frozen=True)
class LicensePart:
    id: str
    terms: Terms


@dataclass(frozen=True)
class LicenseInfo:
    """One license. `parts` are the ids of an expression with `AND`: each one applies."""

    id: str
    parts: tuple[LicensePart, ...]
    url: str | None
    terms: Terms


@dataclass(frozen=True)
class DatasetInfo:
    """One set of training data. `note` tells why its license is not known, or why nobody can confirm that the data made the weights."""

    name: str
    use: str
    license: LicenseInfo
    note: str | None = None
    confirmed: bool = True


@dataclass(frozen=True)
class ModelLicense:
    """The license of the weights and those of the training data. `datasets` is empty when the data is not known."""

    model: LicenseInfo
    datasets: tuple[DatasetInfo, ...] = ()
    training_note: str | None = None

    @property
    def training(self) -> TrainingTerms:
        return training_terms([self])


def _part_terms(part: str) -> Terms:
    if part == "unknown":
        return "unknown"
    if _NOT_ALLOWED.fullmatch(part):
        return "not-allowed"
    return "allowed" if _ALLOWED.fullmatch(part) else "check"


def license_info(identity: str, url: str | None = None) -> LicenseInfo:
    parts = tuple(LicensePart(part.strip(), _part_terms(part.strip())) for part in identity.split(" AND "))
    return LicenseInfo(identity, parts, url, _strictest(part.terms for part in parts))


def _strictest(terms: Iterable[Terms]) -> Terms:
    found = set(terms)
    return next((item for item in ("not-allowed", "check", "unknown") if item in found), "allowed")


def model_license(spec: LicenseSpec) -> ModelLicense:
    """The licenses of a sidecar."""
    def info(license: LicenseObject) -> LicenseInfo:
        return license_info(license.id, license.url)

    if isinstance(spec.training_data, str):
        return ModelLicense(info(spec.model), (), spec.training_data_unknown_reason)
    return ModelLicense(info(spec.model), tuple(DatasetInfo(
        data.name, data.use, info(data.license),
        " ".join(filter(None, (data.unconfirmed_reason and f"Not confirmed, and the list can be incomplete. {data.unconfirmed_reason}", data.license.unknown_reason))) or None,
        confirmed=data.unconfirmed_reason is None) for data in spec.training_data))


def commercial_use(licenses: Iterable[ModelLicense | None]) -> Terms:
    """If the licenses of the weights of all these models permit commercial use. None is a model with no known license."""
    return _strictest("unknown" if item is None else item.model.terms for item in licenses)


def training_terms(licenses: Iterable[ModelLicense | None]) -> TrainingTerms:
    """The kind of the training data of all these models: `non-commercial` when one set of data is for non-commercial use only.

    Data that nobody can confirm is never `open`: the list can be incomplete. A limit of such data still counts.
    """
    found: set[Terms] = set()
    for item in licenses:
        found |= {data.license.terms for data in item.datasets} if item is not None and item.datasets else {"unknown"}
        if item is not None and not all(data.confirmed for data in item.datasets):
            found.add("unknown")
    for terms, name in (("not-allowed", "non-commercial"), ("unknown", "unknown"), ("check", "custom")):
        if terms in found:
            return name
    return "open"


__all__ = ["DatasetInfo", "LicenseInfo", "LicensePart", "ModelLicense", "commercial_use", "license_info", "model_license", "training_terms"]
