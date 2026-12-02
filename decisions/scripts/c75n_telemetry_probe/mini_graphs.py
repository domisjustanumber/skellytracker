"""The two graphs of exit_hang/mini.py (copied unchanged): a preprocess-like graph and a conv stand-in model.

Evidence of ADR-C75N, for ADR-C9ME. child.py imports it. The functions are equal to those of
../c6a5_exit_hang/mini.py (checked on 2026-12-02 with an AST compare). The logic did not change. No test runs it.
"""
import numpy as np
from onnx import TensorProto, helper


def graph(h: int, w: int, cams: int) -> bytes:
    nodes, inits, inputs, parts = [], [], [], []
    inits.append(helper.make_tensor("scale", TensorProto.FLOAT, [], [1 / 255.0]))
    inits.append(helper.make_tensor("sizes", TensorProto.INT64, [4], [1, 3, h // 2, w // 2]))
    for i in range(cams):
        inputs.append(helper.make_tensor_value_info(f"frame_{i}", TensorProto.UINT8, [h, w, 3]))
        nodes += [helper.make_node("Cast", [f"frame_{i}"], [f"f{i}"], to=TensorProto.FLOAT),
                  helper.make_node("Mul", [f"f{i}", "scale"], [f"s{i}"]),
                  helper.make_node("Transpose", [f"s{i}"], [f"t{i}"], perm=[2, 0, 1]),
                  helper.make_node("Unsqueeze", [f"t{i}", "axes0"], [f"u{i}"]),
                  helper.make_node("Resize", [f"u{i}", "", "", "sizes"], [f"r{i}"], mode="linear")]
        parts.append(f"r{i}")
    inits.append(helper.make_tensor("axes0", TensorProto.INT64, [1], [0]))
    nodes.append(helper.make_node("Concat", parts, ["tensor"], axis=0))
    out = helper.make_tensor_value_info("tensor", TensorProto.FLOAT, [cams, 3, h // 2, w // 2])
    model = helper.make_model(helper.make_graph(nodes, "pre", inputs, [out], inits), opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 9
    return model.SerializeToString()


def model_graph(h: int, w: int, cams: int) -> bytes:
    inp = helper.make_tensor_value_info("tensor", TensorProto.FLOAT, [cams, 3, h // 2, w // 2])
    wt = helper.make_tensor("w", TensorProto.FLOAT, [16, 3, 3, 3], np.random.default_rng(0).standard_normal(432).astype(np.float32).tolist())
    nodes = [helper.make_node("Conv", ["tensor", "w"], ["c"], strides=[2, 2]),
             helper.make_node("ReduceMean", ["c"], ["out"], keepdims=0)]
    out = helper.make_tensor_value_info("out", TensorProto.FLOAT, None)
    model = helper.make_model(helper.make_graph(nodes, "m", [inp], [out], [wt]), opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 9
    return model.SerializeToString()
