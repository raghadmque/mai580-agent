# Stage 9 task: stream one planning request with stream_mode="updates"
# and save the full plan trace to notes/stage09_trace.md.
from langchain_core.messages import HumanMessage
from app.graph import build_graph
from app.state import Context

REQUEST = ("I completed CS 201 and STAT 220. Plan my next two semesters: find the courses "
           "I can take now, check when they are offered, and suggest what to take after them.")

graph = build_graph()
config = {"configurable": {"thread_id": "trace-09"}, "recursion_limit": 40}
lines = ["# Stage 9: full plan trace", "", "**Request:** " + REQUEST, ""]


def add(text):
    print(text)
    lines.append(text)


for namespace, chunk in graph.stream({"messages": [HumanMessage(REQUEST)]}, config,
                                     context=Context(user_id="trace"),
                                     stream_mode="updates", subgraphs=True):
    for node, value in chunk.items():
        if not value:
            continue
        if node == "classify":
            add(f"- **classify** → intent: `{value.get('intent')}`")
        elif node == "planner":
            add("- **planner** → plan:")
            for i, s in enumerate(value["plan"], start=1):
                add(f"    {i}. {s}")
        elif node == "agent":
            msg = value["messages"][-1]
            for call in getattr(msg, "tool_calls", None) or []:
                add(f"    - tool call: `{call['name']}({call['args']})`")
        elif node == "executor":
            step, result = value["past_steps"][0]
            add(f"- **executor** → step: {step}")
            add(f"    - result: {result[:400]}")
        elif node == "replanner":
            if value.get("plan"):
                add("- **replanner** → remaining steps:")
                for s in value["plan"]:
                    add(f"    - {s}")
            else:
                add("- **replanner** → done. Final answer:")
                add("")
                add(value["messages"][-1].content)
                add("")

with open("notes/stage09_trace.md", "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\nSaved to notes/stage09_trace.md")
