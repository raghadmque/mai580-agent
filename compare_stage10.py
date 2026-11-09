# Stage 10 headline experiment: 4 versions x 30 requests (10 simple, 10 predictable, 10 complex).
# Measures task success (keyword check), tokens, latency, cost per request, and router accuracy.
# Saves notes/stage10_results.csv, notes/stage10_summary.md and notes/stage10_chart.png.
import csv
import time
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from langchain_core.callbacks import get_usage_metadata_callback
from app.graph import build_direct_graph, build_workflow_graph, build_agent_graph, build_hybrid_graph

# gpt-4.1-mini prices in US dollars per 1 million tokens. Check them on the OpenAI pricing page.
PRICE_IN = 0.40
PRICE_OUT = 1.60

# Each request: (class, text, required facts). Every inner list is one required fact;
# the answer passes when, for every fact, at least one of the alternatives appears.
REQUESTS = [
    # ---------------- simple ----------------
    ("simple", "What is SE 444?", [["software security"]]),
    ("simple", "How many credits is MATH 101?", [["4"]]),
    ("simple", "Which semester is CS 310 offered?", [["fall"]]),
    ("simple", "What is the title of AI 350?", [["machine learning"]]),
    ("simple", "What are the prerequisites of AI 301?", [["cs 201"], ["stat 220"]]),
    ("simple", "Hi, who are you?", [["advisor", "help", "assist"]]),
    ("simple", "Is CS 220 offered in Spring?", [["yes", "spring"]]),
    ("simple", "What is AI 301 called?", [["artificial intelligence"]]),
    ("simple", "What are the prerequisites of MATH 210?", [["math 101"]]),
    ("simple", "Thanks for your help!", [["welcome", "glad", "pleasure", "happy"]]),
    # ---------------- predictable ----------------
    ("predictable", "Can I register for SE 444? I completed SE 301 and CS 220.",
     [["yes", "eligible", "can register", "can take"]]),
    ("predictable", "Can I take AI 350? I completed AI 301 only.", [["math 210"]]),
    ("predictable", "What is my GPA if I got A in 3 credits and B in 4?", [["3.43"]]),
    ("predictable", "Can I withdraw after week 10?", [["dean"]]),
    ("predictable", "What happens if I miss more than 20% of my classes?", [["final exam", "dn"]]),
    ("predictable", "How many credit hours can I take in the summer term?", [["9"]]),
    ("predictable", "Can I take AI 301? I completed CS 201 and STAT 220.",
     [["yes", "eligible", "can take", "can register"]]),
    ("predictable", "What is my GPA with an A in 3 credits and a C in 3 credits?", [["3.0"]]),
    ("predictable", "How long do I have to finish an incomplete grade?", [["6 weeks", "six weeks"]]),
    ("predictable", "What grade do I need in a prerequisite to take the next course?",
     [["c or higher", "grade of c", "at least c", "c or above", "minimum of c", "minimum grade of c"]]),
    # ---------------- complex ----------------
    ("complex", "I completed CS 201 and STAT 220. Plan my next two semesters: list the courses I can take "
                "now, check which of them are offered in Fall, and suggest what to take in Spring after that.",
     [["ai 301"], ["cs 220"], ["fall"], ["spring"]]),
    ("complex", "I completed CS 201, STAT 220 and MATH 101. Check whether I can take AI 350, and for each "
                "missing prerequisite, check whether I can take that prerequisite now.",
     [["ai 301"], ["math 210"]]),
    ("complex", "Compare SE 444 and AI 350: prerequisites, credits and semesters offered. Then tell me which "
                "one I can register for first if I completed SE 301 and CS 220.",
     [["se 444"], ["ai 350"], ["fall"], ["spring"]]),
    ("complex", "I want to graduate as early as possible. I completed CS 201, STAT 220 and MATH 101. Find the "
                "courses I can take now, check the summer credit limit, and propose a summer plus fall plan.",
     [["9"], ["fall"]]),
    ("complex", "I failed MATH 210 and got a D in CS 201. Explain the repeat policy, which grade will count, "
                "whether my D lets me take a course that needs CS 201, and what I should register for next.",
     [["highest"], ["c or higher", "grade of c", "at least c", "c or above", "minimum grade of c"]]),
    ("complex", "I missed 3 weeks of classes for medical reasons. Explain the attendance rule, whether I can "
                "still withdraw from a course, and what happens to my GPA if I withdraw.",
     [["20%"], ["week 10"], ["not affect", "no effect", "not included", "not counted", "does not count"]]),
    ("complex", "I completed CS 201, STAT 220 and MATH 101. Which courses can I take now, which of them are "
                "offered in Spring, and how many credits would those Spring courses be in total?",
     [["cs 220"], ["spring"], ["credit"]]),
    ("complex", "I got A in CS 201 (3 credits) and B in STAT 220 (3 credits). Calculate my GPA, check if I can "
                "take AI 301, and tell me if AI 301 is offered in Fall.",
     [["3.5"], ["ai 301"], ["fall"]]),
    ("complex", "I am on academic probation. How many credits can I take, how many advising meetings must I "
                "attend, and what happens if I stay on probation for two semesters?",
     [["12"], ["two", "2"], ["dismiss"]]),
    ("complex", "I want to take SE 444 next Fall. I completed CS 201 and STAT 220. What am I missing, when are "
                "the missing courses offered, and can I finish them before Fall?",
     [["se 301"], ["cs 220"]]),
]

VERSIONS = {
    "direct": build_direct_graph(),
    "workflow": build_workflow_graph(),
    "agent": build_agent_graph(),
    "hybrid": build_hybrid_graph(),
}


def passed(answer, facts):
    a = answer.lower()
    return all(any(alt in a for alt in alts) for alts in facts)


def run(graph, text):
    start = time.perf_counter()
    try:
        with get_usage_metadata_callback() as cb:
            out = graph.invoke({"messages": [HumanMessage(text)], "profile": {}}, {"recursion_limit": 40})
        answer = out["messages"][-1].content
        route = out.get("complexity", "")
    except GraphRecursionError:
        answer, route = "STOPPED: step budget ran out.", ""
    seconds = time.perf_counter() - start
    tin = sum(u.get("input_tokens", 0) for u in cb.usage_metadata.values())
    tout = sum(u.get("output_tokens", 0) for u in cb.usage_metadata.values())
    cost = tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT
    return answer, route, tin + tout, seconds, cost


rows = []
for n, (cls, text, facts) in enumerate(REQUESTS, start=1):
    print("=" * 80)
    print(f"R{n} [{cls}] {text}")
    for name, graph in VERSIONS.items():
        answer, route, tokens, seconds, cost = run(graph, text)
        ok = passed(answer, facts)
        rows.append({"id": f"R{n}", "class": cls, "version": name, "success": int(ok),
                     "tokens": tokens, "seconds": round(seconds, 2), "cost_usd": round(cost, 6),
                     "route": route, "answer": answer.replace("\n", " ")[:300]})
        extra = f" | routed: {route}" if route else ""
        print(f"  {name:<8} {'PASS' if ok else 'FAIL'} | {tokens:>6} tok | {seconds:5.1f}s | ${cost:.5f}{extra}")
        if not ok:
            print(f"           answer: {answer.replace(chr(10), ' ')[:200]}")

with open("notes/stage10_results.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

# ---------------- summary ----------------
classes = ["simple", "predictable", "complex"]
lines = ["# Stage 10 results", "",
         "| Version | Success (of 30) | Simple | Predictable | Complex | Avg tokens | Avg seconds | Avg cost per request (USD) |",
         "|---|---|---|---|---|---|---|---|"]
summary = {}
for name in VERSIONS:
    r = [x for x in rows if x["version"] == name]
    succ = sum(x["success"] for x in r)
    per = [sum(x["success"] for x in r if x["class"] == c) for c in classes]
    tok = sum(x["tokens"] for x in r) / len(r)
    sec = sum(x["seconds"] for x in r) / len(r)
    cost = sum(x["cost_usd"] for x in r) / len(r)
    summary[name] = (succ, cost)
    lines.append(f"| {name} | {succ} | {per[0]}/10 | {per[1]}/10 | {per[2]}/10 | {tok:,.0f} | {sec:.1f} | ${cost:.5f} |")

hyb = [x for x in rows if x["version"] == "hybrid"]
correct = sum(1 for x in hyb if x["route"] == x["class"])
lines += ["", f"Router accuracy (hybrid): {correct}/30", "", "| Request | True class | Routed to | Success |", "|---|---|---|---|"]
for x in hyb:
    if x["route"] != x["class"]:
        lines.append(f"| {x['id']} | {x['class']} | {x['route']} | {'PASS' if x['success'] else 'FAIL'} |")

text = "\n".join(lines)
print("\n" + text)
with open("notes/stage10_summary.md", "w", encoding="utf-8") as f:
    f.write(text + "\n")

# ---------------- chart ----------------
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(summary)
    succ = [summary[n][0] / 30 * 100 for n in names]
    cost = [summary[n][1] * 1000 for n in names]
    fig, ax1 = plt.subplots(figsize=(7, 4))
    bars = ax1.bar(names, succ, color="#4C78A8")
    ax1.set_ylabel("Task success (%)")
    ax1.set_ylim(0, 100)
    for b, v in zip(bars, succ):
        ax1.text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.0f}%", ha="center")
    ax2 = ax1.twinx()
    ax2.plot(names, cost, color="#E45756", marker="o", linewidth=2)
    ax2.set_ylabel("Cost per 1,000 requests (USD)", color="#E45756")
    ax2.set_ylim(0, max(cost) * 1.3)
    plt.title("Stage 10: success vs cost, 30 requests")
    fig.tight_layout()
    fig.savefig("notes/stage10_chart.png", dpi=150)
    print("\nSaved notes/stage10_chart.png")
except ImportError:
    print("\nmatplotlib is not installed. Run: python -m pip install matplotlib, then run this script again.")

print("Saved notes/stage10_results.csv and notes/stage10_summary.md")
