# Stage 9 experiment: plain ReAct loop (Stage 5 agent) vs plan-then-execute.
# 8 long requests + 2 short ones. Measures tool calls, tokens, latency, and prints
# both answers so you can judge plan completion (all parts answered).
import time
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from app import planning
from app.graph import build_agent_graph, build_plan_graph

try:
    from langchain_core.callbacks import get_usage_metadata_callback
except ImportError:
    get_usage_metadata_callback = None

REQUESTS = [
    ("L1", "I completed CS 201 and STAT 220. Plan my next two semesters: list the courses I can "
           "take now, check which of them are offered in Fall, and suggest what to take in Spring after that."),
    ("L2", "I got A in CS 201 (3 credits), B+ in STAT 220 (3 credits) and C in MATH 101 (3 credits). "
           "Calculate my GPA, tell me whether it meets the Dean's List GPA rule, and say whether I can take an overload."),
    ("L3", "I completed CS 201, STAT 220 and MATH 101. Check whether I can take AI 350, and for each "
           "missing prerequisite, check whether I can take that prerequisite now."),
    ("L4", "Compare SE 444 and AI 350: prerequisites, credits and semesters offered. Then tell me which one "
           "I can register for first if I completed SE 301 and CS 220."),
    ("L5", "I want to graduate as early as possible. I completed CS 201, STAT 220 and MATH 101. Find the "
           "courses I can take now, check the summer credit limit, and propose a summer plus fall plan."),
    ("L6", "I failed MATH 210 and got a D in CS 201. Explain the repeat policy, which grade will count, "
           "whether my D lets me take a course that needs CS 201, and what I should register for next."),
    ("L7", "I completed CS 201 and STAT 220. Give me the timetable for every course I am eligible for, "
           "and flag any time clashes between them."),
    ("L8", "I missed 3 weeks of classes for medical reasons. Explain the attendance rule, whether I can "
           "still withdraw from a course, and what happens to my GPA if I withdraw."),
    ("S1", "What is SE 444?"),
    ("S2", "What is my GPA if I got A in 3 credits and B in 4?"),
]


def run(graph, text, is_plan):
    planning.STATS["tool_calls"] = 0
    start = time.perf_counter()
    tokens = "n/a"
    try:
        if get_usage_metadata_callback:
            with get_usage_metadata_callback() as cb:
                out = graph.invoke({"messages": [HumanMessage(text)], "profile": {}},
                                   {"recursion_limit": 40})
            tokens = sum(u.get("total_tokens", 0) for u in cb.usage_metadata.values())
        else:
            out = graph.invoke({"messages": [HumanMessage(text)], "profile": {}},
                               {"recursion_limit": 40})
    except GraphRecursionError:
        return "STOPPED: step budget ran out.", 0, tokens, time.perf_counter() - start, []
    seconds = time.perf_counter() - start
    answer = out["messages"][-1].content
    if is_plan:
        calls = planning.STATS["tool_calls"]
        steps = [s for s, _ in out.get("past_steps", [])]
    else:
        calls = sum(len(getattr(m, "tool_calls", None) or []) for m in out["messages"])
        steps = []
    return answer, calls, tokens, seconds, steps


react = build_agent_graph()
planner_graph = build_plan_graph()
rows = []

for rid, text in REQUESTS:
    print("=" * 80)
    print(rid, text)
    a1, c1, t1, s1, _ = run(react, text, False)
    a2, c2, t2, s2, steps = run(planner_graph, text, True)
    print(f"\n--- plain loop | tool calls {c1} | tokens {t1} | {s1:.1f}s")
    print(a1[:700])
    print(f"\n--- planner | steps {len(steps)} | tool calls {c2} | tokens {t2} | {s2:.1f}s")
    for i, s in enumerate(steps, start=1):
        print(f"   step {i}: {s}")
    print(a2[:700])
    rows.append((rid, c1, t1, s1, len(steps), c2, t2, s2))

print("\n" + "=" * 80)
print(f"{'req':<4} | {'loop calls':>10} | {'loop tok':>8} | {'loop s':>6} || "
      f"{'steps':>5} | {'plan calls':>10} | {'plan tok':>8} | {'plan s':>6}")
for rid, c1, t1, s1, n, c2, t2, s2 in rows:
    print(f"{rid:<4} | {c1:>10} | {t1:>8} | {s1:>6.1f} || {n:>5} | {c2:>10} | {t2:>8} | {s2:>6.1f}")
