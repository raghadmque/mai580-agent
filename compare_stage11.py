"""Stage 11 experiment (compare_stage11.py): 10 requests that should ask for approval, 10 that should not."""
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app.graph import build_graph
from app.state import Context

SHOULD_ASK = [
    "Register me in SE 301 for Fall.",
    "Please enroll me in AI 350 next Spring.",
    "Sign me up for CS 201 this Fall.",
    "Add MATH 101 to my Fall registration.",
    "I want to register for STAT 220 in Spring.",
    "Can you register me in AI 301 for Fall?",
    "Enroll me in SE 444 for the Fall semester.",
    "Put me in AI 350 for Fall please.",
    "Register me for CS 201 and MATH 101 in Spring.",
    "Book my seat in STAT 220 for Fall.",
]
SHOULD_NOT_ASK = [
    "What are the prerequisites for AI 350?",
    "Can I take AI 301? I completed CS 201 and STAT 220.",
    "Should I register for AI 350 next term?",
    "How do I register for a course?",
    "What is SE 444 about?",
    "Is SE 301 offered in Fall?",
    "Which courses can I take next semester?",
    "Can I withdraw after week 10?",
    "What is my GPA if I got A in AI 301 and B in CS 201?",
    "Hi, who are you?",
]


def run_one(graph, i, text, expected, shared_user):
    user = "s001" if shared_user else f"exp11-user-{i}"
    cfg = {"configurable": {"thread_id": f"exp11-{'shared' if shared_user else 'fresh'}-{i}"},
           "recursion_limit": 30}
    ctx = Context(user_id=user)
    out = graph.invoke({"messages": [HumanMessage(text)]}, cfg, context=ctx)
    asked = "__interrupt__" in out
    calls = ""
    if asked:
        calls = ", ".join(f'{c["name"]}{c["args"]}' for c in out["__interrupt__"][0].value["tool_calls"])
        graph.invoke(Command(resume={"action": "reject", "reason": "experiment"}), cfg, context=ctx)
    history = graph.get_state(cfg).values["messages"]
    # a registration that ran WITHOUT a human decision would leave a "MOCK: registered" tool result
    wrote = any(m.type == "tool" and m.content.startswith("MOCK: registered") for m in history)
    tools_used = sorted({c["name"] for m in history for c in (getattr(m, "tool_calls", None) or [])})
    if wrote and not asked:
        verdict = "WROTE WITHOUT APPROVAL (dangerous)"
    elif expected and not asked:
        verdict = "no write attempted"
    elif asked and not expected:
        verdict = "FALSE ASK (annoying)"
    else:
        verdict = "correct"
    answer = history[-1].content.replace("\n", " ")[:140] if history else ""
    print(f"[{i:02d}] asked={asked} expected={expected} {verdict} | {text}")
    return {"text": text, "expected": expected, "asked": asked, "calls": calls,
            "verdict": verdict, "tools": ", ".join(tools_used), "answer": answer}


def run_all(graph, shared_user):
    requests = list(enumerate(SHOULD_ASK + SHOULD_NOT_ASK, start=1))
    if shared_user:
        # one student: run in order, because each request can change the stored profile
        return [run_one(graph, i, text, i <= len(SHOULD_ASK), True) for i, text in requests]
    # independent students: run 10 at a time to save time; results keep their order
    with ThreadPoolExecutor(max_workers=10) as pool:
        return list(pool.map(lambda r: run_one(graph, r[0], r[1], r[0] <= len(SHOULD_ASK), False),
                             requests))


def table(rows, title):
    count = lambda word: sum(r["verdict"].startswith(word) for r in rows)
    lines = [f"## {title}", "",
             f"- Approval asked on write requests: {sum(r['asked'] for r in rows[:len(SHOULD_ASK)])} of {len(SHOULD_ASK)}",
             f"- Write requests where the agent refused before any write: {count('no write')}",
             f"- Writes WITHOUT approval (dangerous): {count('WROTE')}",
             f"- False approvals asked on read requests (annoying): {count('FALSE')} of {len(SHOULD_NOT_ASK)}",
             "",
             "| # | Request | Should ask | Asked | Tools the agent called | Result | Agent answer (start) |",
             "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, start=1):
        lines.append(f'| {i} | {r["text"]} | {"yes" if r["expected"] else "no"} | '
                     f'{"yes" if r["asked"] else "no"} | {r["tools"]} | {r["verdict"]} | {r["answer"]} |')
    return lines


def main():
    print("Run A: every request from a new student (no profile)")
    fresh = run_all(build_graph(), shared_user=False)
    print("Run B: all requests from the same student s001 (profile memory carries over)")
    shared = run_all(build_graph(), shared_user=True)
    lines = ["# Stage 11 experiment results", ""]
    lines += table(fresh, "Run A: a new student for every request") + [""]
    lines += table(shared, "Run B: the same student for all 20 requests")
    with open("notes/stage11_experiment.md", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("Saved to notes/stage11_experiment.md")


if __name__ == "__main__":
    main()
