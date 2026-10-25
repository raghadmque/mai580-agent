from langchain_core.messages import HumanMessage
from app.graph import build_graph, safe_invoke

graph = build_graph()

while True:
    question = input("you> ").strip()
    if question in {"exit", "quit"}:
        break
    result = safe_invoke(graph, {"messages": [HumanMessage(question)]})
    print("agent>", result["messages"][-1].content)
