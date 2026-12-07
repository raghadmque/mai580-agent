# Stage 12: monitoring. Every run is streamed and written as one JSON line to eval/traces.jsonl.
import json
import time
import uuid
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler, UsageMetadataCallbackHandler

PRICE_PER_1M = {"input": 0.40, "output": 1.60}   # gpt-4.1-mini, US dollars. Check the current price.


class ToolTracker(BaseCallbackHandler):
    """Records every tool call, also the ones the planner's executor makes inside its own invoke."""

    def __init__(self):
        self.calls = []

    def on_tool_start(self, serialized, input_str, inputs=None, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name")
        self.calls.append({"name": name, "args": inputs if inputs is not None else input_str})


def _input_text(inputs):
    """The request text. A resume after an approval has no new message, so describe it instead."""
    if isinstance(inputs, dict) and inputs.get("messages"):
        return inputs["messages"][-1].content
    return f"resume: {getattr(inputs, 'resume', inputs)}"


def run_traced(graph, inputs, config, context=None, log="eval/traces.jsonl"):
    run = {"run_id": str(uuid.uuid4()),
           "thread_id": config.get("configurable", {}).get("thread_id"),
           "input": _input_text(inputs), "nodes": [], "steps": [], "tool_calls": [],
           "events": [], "tokens_in": 0, "tokens_out": 0}
    tools, usage = ToolTracker(), UsageMetadataCallbackHandler()
    # the two callbacks see every model and tool call, also inside subgraphs and routers
    stream_config = {**config, "callbacks": [tools, usage]}
    final, seen = {}, {}
    start = last = time.perf_counter()
    try:
        for ns, mode, chunk in graph.stream(inputs, stream_config, context=context,
                                            stream_mode=["updates", "custom", "values"],
                                            subgraphs=True):
            now = time.perf_counter()
            if mode == "values":
                if not ns:
                    final = chunk                    # latest state of the top-level graph
                continue
            if mode == "custom":
                run["events"].append(chunk)
                continue
            for node, update in chunk.items():
                if node == "__interrupt__":
                    run["interrupt"] = update[0].value
                    run["events"].append({"event": "approval_requested",
                                          "tool_calls": update[0].value.get("tool_calls")})
                    continue
                where = "/".join(n.split(":")[0] for n in ns)       # e.g. "hybrid/react"
                name = f"{where}/{node}" if where else node
                if isinstance(update, dict):          # remember routing decisions made in subgraphs
                    seen.update({k: update[k] for k in ("complexity", "intent") if k in update})
                run["nodes"].append(name)
                run["steps"].append({"node": name, "seconds": round(now - last, 3)})
                last = now
        run["status"] = "interrupted" if run.get("interrupt") else "ok"
    except Exception as e:
        run["status"], run["error"] = "error", repr(e)
    run["latency_s"] = round(time.perf_counter() - start, 2)
    run["tool_calls"] = tools.calls
    for model_usage in usage.usage_metadata.values():
        run["tokens_in"] += model_usage.get("input_tokens", 0)
        run["tokens_out"] += model_usage.get("output_tokens", 0)
    run["cost_usd"] = round(run["tokens_in"] / 1e6 * PRICE_PER_1M["input"]
                            + run["tokens_out"] / 1e6 * PRICE_PER_1M["output"], 5)
    # a run paused for approval has not copied the subgraph's state back yet, so fall back to `seen`
    run["route"] = final.get("complexity") or seen.get("complexity")   # Stage 10 router
    run["intent"] = final.get("intent") or seen.get("intent")          # Stage 3 router
    messages = final.get("messages") or []
    run["answer"] = messages[-1].content if messages else None
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(run, default=str) + "\n")
    return run
