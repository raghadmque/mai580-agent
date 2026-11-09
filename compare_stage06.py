import uuid
from langchain_core.messages import HumanMessage
from app import nodes
from app.graph import build_graph

TURNS = [
    "Hi, my name is Raghad and I study Software Engineering.",
    "I have completed CS 201 and STAT 220.",
    "What is my name and what do I study?",
    "Which courses did I say I completed?",
]

def ask(graph, text, config=None):
    inputs = {"messages": [HumanMessage(text)]}
    out = graph.invoke(inputs, config) if config else graph.invoke(inputs)
    return out["messages"][-1]

print("PART A")
for name, graph, mode in [("No checkpointer", build_graph(memory=False), "none"),
                          ("Same thread", build_graph(), "same"),
                          ("New thread per turn", build_graph(), "new")]:
    print("---", name, "---")
    same_id = str(uuid.uuid4())
    for text in TURNS:
        if mode == "none":
            config = None
        elif mode == "same":
            config = {"configurable": {"thread_id": same_id}}
        else:
            config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        print("you>", text)
        print("agent>", ask(graph, text, config).content[:200])

exit() 
print("PART B")
QUESTIONS = TURNS + [
    "What are the prerequisites of AI 301?", "Can I take AI 301?",
    "What is my GPA if I got A in 3 credits and B in 4?",
    "Can I withdraw after week 10?", "What is AI 350 about?",
    "What does MATH 210 need?", "Thanks.", "What is SE 444?",
    "Can I take SE 444?", "What is my name?", "Summarise our chat.",
]
for label, trim in [("no trim", False), ("trim", True)]:
    nodes.TRIM = trim
    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 12}
    print("---", label, "---")
    for i, text in enumerate(QUESTIONS, start=1):
        usage = ask(graph, text, config).usage_metadata or {}
        print("turn", i, "input tokens:", usage.get("input_tokens", 0))