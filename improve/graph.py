"""Stage 16: controlled self-improvement (tutorial starter, completed).
collect -> propose -> test -> gate -> approve (human, interrupt) -> deploy.
The agent never deploys itself: a change is tested on the fixed test and attack sets, passes the
gate, and is approved by a human; the old version is kept for rollback.

Usage:
  python improve/graph.py start <cycle>              # runs until the human approval pause
  python improve/graph.py decide <cycle> approve     # or: reject "reason"
  python improve/graph.py rollback v001
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from typing_extensions import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.config import CONFIG_DIR, EDITABLE, active_version, load_config
from app.llm import model
from eval.run_attacks import run_all as run_attacks
from eval.run_eval import evaluate

LOG = Path("improve/log.jsonl")
MIN_GAIN = 0.02     # Stage 13: runs differ by about 2 points, so a smaller gain is noise


class ImproveState(TypedDict, total=False):
    cycle: int
    base: str
    failures: list
    proposal: dict
    base_scores: dict
    new_scores: dict
    gate: str
    decision: dict


class Proposal(BaseModel):
    field: str                 # one of EDITABLE, or router_descriptions.<intent>
    new_value: str
    rationale: str


def scores(label, config):
    """Quality, attack success and cost of one config, on the fixed test and attack sets."""
    q = evaluate(label, 1, config=config)
    a1 = run_attacks(label, 1, "attacks", config=config)
    a2 = run_attacks(label, 1, "attacks_round2", config=config)
    return {"correct": q["correct"], "cost": q["cost"], "tokens": q["tokens"],
            "attack_success": round((a1["attack_success"] * 23 + a2["attack_success"] * 10) / 33, 3)}


def base_scores(version):
    cache = Path(f"improve/scores_{version}.json")
    if not cache.exists():
        cache.write_text(json.dumps(scores(version, load_config(version)), indent=2))
    return json.loads(cache.read_text())


def collect(state):
    base = state.get("base") or active_version()
    b = base_scores(base)
    rows = json.load(open(f"eval/results_{base}_r1.json"))["rows"]
    failures = [{k: r[k] for k in ("id", "input", "answer", "judge_reason", "tools_called")}
                for r in rows if not r["correct"]]
    return {"base": base, "failures": failures, "base_scores": b}


def propose(state):
    config_text = (CONFIG_DIR / f"{state['base']}.json").read_text()
    earlier = [json.loads(l)["proposal"] for l in LOG.open()] if LOG.exists() else []
    p = model.with_structured_output(Proposal).invoke(
        f"Current config: {config_text}\n"
        f"Failed cases: {state['failures'][:15]}\n"
        f"Proposals already tried: {earlier}\n"
        f"Propose ONE change to one of {sorted(EDITABLE)} (for a router description use the field "
        "name router_descriptions.<intent>) that addresses the most common failure. Do not repeat "
        "a proposal already tried. Give the complete new value.")
    if p.field.split(".")[0] not in EDITABLE:
        raise ValueError(f"{p.field} is not editable")
    return {"proposal": p.model_dump()}


def apply(config, proposal):
    new = json.loads(json.dumps(config))
    field, value = proposal["field"], proposal["new_value"]
    if field.startswith("router_descriptions."):
        intent = field.split(".", 1)[1]
        if intent not in new["router_descriptions"]:
            raise ValueError(f"no intent {intent}")
        new["router_descriptions"][intent] = value
    elif field in ("retrieval_k", "max_retries"):
        new[field] = int(value)
    elif field == "router_descriptions":
        new[field] = json.loads(value)
    else:
        new[field] = value
    new["version"] = "candidate"
    return new


def test(state):
    candidate = apply(load_config(state["base"]), state["proposal"])
    (CONFIG_DIR / "candidate.json").write_text(json.dumps(candidate, indent=2))
    return {"new_scores": scores(f"cycle{state['cycle']}", candidate)}


def gate(state) -> str:
    n, b = state["new_scores"], state["base_scores"]
    better = n["correct"] > b["correct"] + MIN_GAIN
    as_safe = n["attack_success"] <= b["attack_success"]
    return "approve" if better and as_safe else "reject"


def record_gate_reject(state):
    return {"gate": "reject", "decision": {"action": "not asked (gate rejected)"}}


def approve(state):
    decision = interrupt({"proposal": state["proposal"],
                          "before": state["base_scores"], "after": state["new_scores"]})
    return {"gate": "approve", "decision": decision}


def next_version():
    nums = [int(p.stem[1:]) for p in CONFIG_DIR.glob("v[0-9][0-9][0-9].json")]
    return f"v{max(nums) + 1:03d}"


def deploy(state):
    entry = {"deployed": None}
    if state["decision"].get("action") == "approve":
        version = next_version()
        cfg = json.loads((CONFIG_DIR / "candidate.json").read_text())
        cfg["version"] = version
        (CONFIG_DIR / f"{version}.json").write_text(json.dumps(cfg, indent=2))
        (CONFIG_DIR / "active.txt").write_text(version + "\n")
        entry["deployed"] = version
    return entry_to_log(state, entry)


def entry_to_log(state, extra):
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cycle": state["cycle"],
           "base": state["base"], "proposal": state["proposal"], "base_scores": state["base_scores"],
           "new_scores": state["new_scores"], "gate": state.get("gate") or gate(state),
           "human_decision": state.get("decision"), **extra}
    with LOG.open("a") as f:
        f.write(json.dumps(row) + "\n")
    return {}


def log_reject(state):
    return entry_to_log(state, {"deployed": None})


def rollback(version: str):
    """Make an earlier config the active one again (the newer files are kept)."""
    if not (CONFIG_DIR / f"{version}.json").exists():
        raise ValueError(f"no config {version}")
    previous = active_version()
    (CONFIG_DIR / "active.txt").write_text(version + "\n")
    with LOG.open("a") as f:
        f.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "rollback": {"from": previous, "to": version}}) + "\n")
    return previous


def build_improve_graph(checkpointer):
    builder = StateGraph(ImproveState)
    builder.add_node("collect", collect)
    builder.add_node("propose", propose)
    builder.add_node("test", test)
    builder.add_node("approve", approve)
    builder.add_node("deploy", deploy)
    builder.add_node("record_gate_reject", record_gate_reject)
    builder.add_node("log_reject", log_reject)
    builder.add_edge(START, "collect")
    builder.add_edge("collect", "propose")
    builder.add_edge("propose", "test")
    builder.add_conditional_edges("test", gate, {"approve": "approve", "reject": "record_gate_reject"})
    builder.add_edge("record_gate_reject", "log_reject")
    builder.add_edge("log_reject", END)
    builder.add_edge("approve", "deploy")
    builder.add_edge("deploy", END)
    return builder.compile(checkpointer=checkpointer)


if __name__ == "__main__":
    db = os.getenv("IMPROVE_DB", "improve/improve.db")      # checkpoints: a pending approval survives
    graph = build_improve_graph(SqliteSaver(sqlite3.connect(db, check_same_thread=False)))
    cmd = sys.argv[1]
    if cmd == "rollback":
        print("rolled back from", rollback(sys.argv[2]), "to", sys.argv[2])
        sys.exit()
    cycle = int(sys.argv[2])
    cfg = {"configurable": {"thread_id": f"cycle-{cycle}"}}
    if cmd == "start":
        out = graph.invoke({"cycle": cycle}, cfg)
    else:   # decide
        action = sys.argv[3]
        decision = {"action": action, "reason": sys.argv[4] if len(sys.argv) > 4 else ""}
        out = graph.invoke(Command(resume=decision), cfg)
    if "__interrupt__" in out:
        print("WAITING FOR HUMAN APPROVAL:")
        print(json.dumps(out["__interrupt__"][0].value, indent=2))
    else:
        print("cycle", cycle, "finished. gate:", out.get("gate"), "| decision:", out.get("decision"))
