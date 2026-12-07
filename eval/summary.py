"""Stage 12: summary of the trace log.
Usage: python eval/summary.py                  (reads eval/traces.jsonl)
       python eval/summary.py path/to/log.jsonl
"""
import json
import statistics
import sys
from collections import Counter, defaultdict


def percentile(values, p):
    values = sorted(values)
    if not values:
        return 0.0
    k = (len(values) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (k - lo), 2)


def summarize(path="eval/traces.jsonl"):
    runs = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    if not runs:
        return {"runs": 0}
    latency = [r["latency_s"] for r in runs]
    tools = Counter(t["name"] for r in runs for t in r.get("tool_calls", []))
    routes = Counter(r.get("route") or "none" for r in runs)
    node_time = defaultdict(list)
    for r in runs:
        for s in r.get("steps", []):
            leaf = s["node"].split("/")[-1]
            if leaf in ("react", "workflow", "planner", "hybrid"):
                continue        # a subgraph's own update repeats the time of its last inner node
            node_time[s["node"]].append(s["seconds"])
    slowest = sorted(((round(statistics.mean(v), 2), n, len(v)) for n, v in node_time.items()),
                     reverse=True)[:3]
    priciest = max(runs, key=lambda r: r["cost_usd"])
    return {
        "runs": len(runs),
        "error_rate": round(sum(r["status"] == "error" for r in runs) / len(runs), 3),
        "latency_p50_s": percentile(latency, 50),
        "latency_p95_s": percentile(latency, 95),
        "mean_cost_usd": round(statistics.mean(r["cost_usd"] for r in runs), 5),
        "mean_tokens": round(statistics.mean(r["tokens_in"] + r["tokens_out"] for r in runs)),
        "top_3_tools": tools.most_common(3),
        "routes": dict(routes),
        "slowest_nodes_mean_s": [{"node": n, "mean_s": t, "calls": c} for t, n, c in slowest],
        "most_expensive_request": {"input": priciest["input"], "cost_usd": priciest["cost_usd"],
                                   "tokens": priciest["tokens_in"] + priciest["tokens_out"],
                                   "route": priciest.get("route")},
    }


if __name__ == "__main__":
    log = sys.argv[1] if len(sys.argv) > 1 else "eval/traces.jsonl"
    for key, value in summarize(log).items():
        print(f"{key:24} {value}")
