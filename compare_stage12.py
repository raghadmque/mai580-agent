"""Stage 12 experiment: the 30 Stage 10 requests through the hybrid system, every run traced.
From the traces alone: the slowest node, the most expensive request, and the failures.
Writes eval/traces_stage12.jsonl and notes/stage12_experiment.md.
"""
import ast
import json
from pathlib import Path

from langchain_core.messages import HumanMessage

from app.graph import build_graph
from app.monitor import run_traced
from app.state import Context

LOG = "eval/traces_stage12.jsonl"

# Reuse the exact 30 requests and the keyword check of Stage 10 (without running that script).
_tree = ast.parse(Path("compare_stage10.py").read_text())
REQUESTS = next(ast.literal_eval(n.value) for n in _tree.body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "REQUESTS")


def passed(answer, facts):
    text = (answer or "").lower()
    return all(any(alt in text for alt in fact) for fact in facts)


def main(start=1, end=len(REQUESTS)):
    """Runs requests start..end one after another (latency is only fair without parallel runs).
    Example: python compare_stage12.py 1 10, then 11 20, then 21 30."""
    if start == 1:
        Path(LOG).unlink(missing_ok=True)    # start a fresh log for this experiment
    graph = build_graph()
    rows = []
    for i, (cls, text, facts) in enumerate(REQUESTS, start=1):
        if not start <= i <= end:
            continue
        run = run_traced(graph, {"messages": [HumanMessage(text)]},
                         {"configurable": {"thread_id": f"s12-{i}"}, "recursion_limit": 30},
                         Context(user_id="s12"), log=LOG)
        ok = run["status"] == "ok" and passed(run["answer"], facts)
        rows.append({"n": i, "class": cls, "ok": ok, **run})
        print(f"[{i:02d}] {cls:11} route={str(run['route']):11} ok={ok} "
              f"{run['latency_s']:6.1f}s ${run['cost_usd']:.5f} {run['status']}")
    labels_file = Path("eval/stage12_labels.json")
    labels = json.loads(labels_file.read_text()) if start > 1 and labels_file.exists() else []
    labels += [{k: r[k] for k in ("n", "class", "ok", "run_id")} for r in rows]
    labels_file.write_text(json.dumps(labels, indent=2))
    print("\nTraces saved to", LOG, "- now run: python eval/summary.py", LOG)


if __name__ == "__main__":
    import sys
    main(*map(int, sys.argv[1:3]))
