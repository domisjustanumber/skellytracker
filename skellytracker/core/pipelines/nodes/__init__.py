"""The node types of a pipeline.

`types.py` has the ports of each node type, `params.py` its settings and `catalog.py` its facts for people and for an editor.
`registry.py` tells the runtime how to run it. The code of a node is in the folder of its family: `detectors`, `boxes`,
`keypoints` or `flow`.
"""
from skellytracker.core.pipelines.nodes.catalog import (
    NodeParam,
    NodePort,
    NodeTypeInfo,
    list_node_types,
)

__all__ = ["NodeParam", "NodePort", "NodeTypeInfo", "list_node_types"]
