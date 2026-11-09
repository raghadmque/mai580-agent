from langchain_core.messages import HumanMessage
from app.graph import build_graph

graph = build_graph()
config = {"configurable": {"thread_id": "demo-3-turns"}}

for q in ["My name is Raghad.", "I completed CS 201 and STAT 220.", "What is my name?"]:
    out = graph.invoke({"messages": [HumanMessage(q)]}, config)
print("you>", q)
print("agent>", out["messages"][-1].content)

print(graph.get_state(config).values)
print("Checkpoints saved:", len(list(graph.get_state_history(config))))