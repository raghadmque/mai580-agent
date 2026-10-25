from langchain_core.messages import HumanMessage
from langchain_core.callbacks import get_usage_metadata_callback
from app.graph import build_stage4_graph, build_graph, safe_invoke

requests = [
    "Look up AI 350, then check whether I can take each of its prerequisites. I completed CS 201 and STAT 220.",
    "Look up SE 444 and tell me if I can take it. I completed SE 301 and CS 102.",
    "Which Fall courses can I take now? I completed CS 101, CS 102, and MATH 101.",
    "What do I need to finish before SE 490, and which of those can I take right now? I completed CS 101, CS 102, and SE 201.",
    "I completed CS 101 and CS 102. Which courses can I take next, and how many credits is each?",
    "Compare the credits of SE 444 and AI 301, and tell me which one is offered in Spring.",
    "My grades: A in CS 201 and B in MATH 201. Look up their credits and compute my GPA.",
    "Is SE 320 offered in Fall? If not, list the Fall courses I can take instead. I completed SE 201 and CS 102.",
    "Which prerequisites of AI 301 am I missing? I completed CS 101 and MATH 101.",
    "List the Spring timetable, then tell me which of those courses I can take. I completed CS 101, CS 102, CS 201, and MATH 101.",
]

for name, graph in [("Stage 4", build_stage4_graph()), ("Stage 5", build_graph())]:
    print("#" * 70)
    print(name)
    for i, text in enumerate(requests, start=1):
        with get_usage_metadata_callback() as cb:
            out = safe_invoke(graph, {"messages": [HumanMessage(text)]})
        tokens = sum(u["total_tokens"] for u in cb.usage_metadata.values())
        calls = [c["name"] for m in out["messages"] for c in getattr(m, "tool_calls", [])]
        print("=" * 70)
        print(name, "| request", i, "|", text)
        print("tool calls:", len(calls), calls)
        print("tokens:", tokens)
        print("answer:", out["messages"][-1].content)
        print()
