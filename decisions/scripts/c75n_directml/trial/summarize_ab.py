"""Print the table of ../results/ab.json (it was results/ab_summary.md). Run it in this folder.

Evidence of ADR-C75N, for the DirectML trial of 2026-11-18 that ADR-W4NW cites. Run it with
`sh run.sh <file> <timeout_seconds> [args]` (common.py gives the layout). It has no local path; the logic did
not change. No test runs it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import json, collections  # noqa: E401
rows = json.load(open("../results/ab.json"))
agg = collections.OrderedDict()
for r in rows:
    a = agg.setdefault(r["config"], dict(runs=0, cpu=0, cpu_ops=set(), dml_nodes=set(), ref_ok=True, ref_max=0, ref_share=0, cpuep_ref_max=0, cpuep_share=0, dml_cpuep_px=0, dml_cpuep_share=0, tens=0, dtype=""))  # noqa: C408
    a["runs"] += 1
    p = r["placement"]; a["cpu"] = max(a["cpu"], p["nodes_by_ep"].get("CPUExecutionProvider", 0)); a["cpu_ops"] |= set(p["cpu_op_types"])  # noqa: E702
    a["dml_nodes"].add(p["nodes_by_ep"].get("DmlExecutionProvider", 0))
    v = r["vs_reference"]; a["ref_ok"] &= v["dml"]["within_resize_limit"] and v["cpuep"]["within_resize_limit"]  # noqa: E702
    a["ref_max"] = max(a["ref_max"], v["dml"]["max_abs"]); a["ref_share"] = max(a["ref_share"], v["dml"]["share_differ"])  # noqa: E702
    a["cpuep_ref_max"] = max(a["cpuep_ref_max"], v["cpuep"]["max_abs"]); a["cpuep_share"] = max(a["cpuep_share"], v["cpuep"]["share_differ"])  # noqa: E702
    a["dml_cpuep_px"] = max(a["dml_cpuep_px"], r["dml_vs_cpuep"]["pixels"]["max_abs"]); a["dml_cpuep_share"] = max(a["dml_cpuep_share"], r["dml_vs_cpuep"]["pixels"]["share_differ"])  # noqa: E702
    a["tens"] = max(a["tens"], r["dml_tensor_vs_preprocess_image"]["max_abs"]); a["dtype"] = r["dtype"]  # noqa: E702
print("| config | runs | DML nodes | CPU nodes (ops) | within limit (DML and CPU EP) | DML vs ref max / max share | CPU EP vs ref max / max share | DML vs CPU EP pixels max / max share | tensor vs preprocess_image max | dtype |")
print("|---|---|---|---|---|---|---|---|---|---|")
for k, a in agg.items():
    print(f"| {k} | {a['runs']} | {min(a['dml_nodes'])}-{max(a['dml_nodes'])} | {a['cpu']} {sorted(a['cpu_ops']) or ''} | {'yes' if a['ref_ok'] else 'NO'} | {a['ref_max']:g} / {a['ref_share']:.2e} | {a['cpuep_ref_max']:g} / {a['cpuep_share']:.2e} | {a['dml_cpuep_px']:g} / {a['dml_cpuep_share']:.2e} | {a['tens']:.4g} | {a['dtype']} |")
