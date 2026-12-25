"""The capability check of a sidecar: the sections of the sidecar spec that this release does not run."""
from __future__ import annotations

from skellytracker.core.model_spec.model import SidecarSpec


def unimplemented_sections(model: SidecarSpec) -> tuple[str, ...]:
    """Return the IDs of the spec sections that a sidecar uses and that have no processing module.

    Implements: format.versioning

    An empty result means that the package runs each section that the sidecar uses. A case leaves
    this function in the commit that adds the processing module of its section. The conditions are the
    `selectors` of the section files, less the forms of a section that the package runs.
    """
    semantics = {output.semantic for output in model.outputs}
    keypoint = model.keypoint
    # The package runs one form of the two keypoint sections: the packed 2D keypoints of a model with both roles.
    packed = any(output.packed_keypoints is not None for output in model.outputs)
    uses = {
        "post.keypoint.decode.coordinate": "keypoint_coordinates" in semantics
        or (keypoint is not None and keypoint.decode.method == "coordinate" and (not packed or keypoint.geometry == "3d")),
        "post.keypoint.bottom_up": "instance_keypoints" in semantics
        or (keypoint is not None and keypoint.estimator_type == "bottom_up" and not packed),
    }
    return tuple(section for section, used in uses.items() if used)
