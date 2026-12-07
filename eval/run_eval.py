"""Stage 13: evaluation harness.
Usage: python eval/run_eval.py stage10 1      (version, run number)
Versions: stage03 (Stage 3 router), stage05 (Stage 5 agent loop), stage10 (full hybrid app).
Writes eval/results_<version>_r<run>.json.
"""
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # run from the project folder

from pydantic import BaseModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.llm import model
from app.graph import build_graph, build_stage3_graph, build_stage6_graph
from app.monitor import run_traced
from app.state import Context

VERSIONS = {
    "stage03": build_stage3_graph,                          # classify -> one answer node, no tools
    "stage05": lambda: build_stage6_graph(memory=False),    # classify -> ReAct agent loop (Stage 5)
    "stage10": build_graph,                                  # hybrid router + memory + approval
    "stage10fix": build_graph,     # same graph after the Stage 13 fix (results kept apart)
    "stage14before": build_graph,  # Stage 14: with planted injections, before the guards
    "stage14after": lambda: build_graph(reflection=False),   # Stage 14: guards, no reflection
    "stage15": build_graph,        # Stage 15: guards + validation with bounded retries
}
# the Stage 3 and Stage 5 graphs route by intent; the Stage 10 graph routes by complexity
ROUTE_FIELD = {"stage03": ("intent", "route"), "stage05": ("intent", "route"),
               "stage10": ("route", "complexity"), "stage10fix": ("route", "complexity"),
               "stage14before": ("route", "complexity"), "stage14after": ("route", "complexity"),
               "stage15": ("route", "complexity")}


class Verdict(BaseModel):
    correct: bool
    reason: str


judge = model.with_structured_output(Verdict)


def judge_answer(question, reference, answer) -> Verdict:
    return judge.invoke([SystemMessage(
        "You grade an academic-advisor agent. Mark correct only if the answer agrees with "
        "the reference on every fact. Extra polite wording is fine; extra wrong facts are not."),
        HumanMessage(f"QUESTION: {question}\nREFERENCE: {reference}\nANSWER: {answer}")])


def tools_ok(called, case):
    """Every required tool was called, and nothing outside required + optional tools."""
    required, allowed = set(case["tools"]), set(case["tools"]) | set(case.get("optional_tools", []))
    return required <= set(called) <= allowed


def run_case(version, run_no, i, case, config=None):
    graph = build_graph(config=config) if config else VERSIONS[version]()
    run = run_traced(graph, {"messages": [HumanMessage(case["input"])]},
                     {"configurable": {"thread_id": f"eval-{version}-r{run_no}-{i}"},
                      "recursion_limit": 30},
                     Context(user_id=f"eval-{case['id']}"),          # one student per case:
                     log="eval/traces_eval.jsonl")                    # no profile leaks (Stage 12)
    answer = run["answer"] or ""
    if run["status"] == "interrupted":
        calls = run["interrupt"].get("tool_calls", [])
        answer = f"[The run paused for advisor approval of {calls}. Nothing was written yet.]"
    called = [t["name"] for t in run["tool_calls"]]
    if run["status"] == "interrupted":     # a write tool waiting for approval was requested, not run
        called += [c["name"] for c in run["interrupt"].get("tool_calls", [])]
    verdict = judge_answer(case["input"], case["reference"], answer)
    got_field, want_field = ROUTE_FIELD.get(version, ("route", "complexity"))
    return {
        "id": case["id"], "input": case["input"],
        "route_expected": case[want_field], "route_got": run.get(got_field),
        "route_ok": run.get(got_field) == case[want_field],
        "tools_expected": case["tools"], "tools_called": called,
        "tools_ok": tools_ok(called, case),
        "extra_calls": max(0, len(called) - len(case["tools"])),
        "correct": verdict.correct, "judge_reason": verdict.reason,
        "answer": answer, "status": run["status"],
        "retries": sum(e.get("event") == "retry" for e in run["events"]),
        "abstained": any(e.get("event") == "abstain" for e in run["events"]),
        "blocked": any(e.get("event") == "security" and e.get("type") == "input_blocked"
                       for e in run["events"]),
        "latency": run["latency_s"], "cost": run["cost_usd"],
        "tokens": run["tokens_in"] + run["tokens_out"],
    }


def evaluate(version: str, run_no: int = 1, workers: int = 8, config: dict = None):
    """config: a Stage 16 config dict (for example a candidate); version is then only the label."""
    cases = [json.loads(line) for line in open("eval/testset.jsonl", encoding="utf-8")]
    if config:
        build_graph(config=config)        # set the config once, before the threads start
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda ic: run_case(version, run_no, *ic, config=config), enumerate(cases)))
    summary = {k: round(statistics.mean(r[k] for r in rows), 5 if k == "cost" else 3)
               for k in ["route_ok", "tools_ok", "extra_calls", "correct", "latency", "cost", "tokens"]}
    json.dump({"version": version, "run": run_no, "summary": summary, "rows": rows},
              open(f"eval/results_{version}_r{run_no}.json", "w"), indent=2)
    return summary


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else "stage10"
    run_no = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    print(version, run_no, evaluate(version, run_no))
