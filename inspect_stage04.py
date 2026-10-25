from langchain_core.messages import HumanMessage
from app.graph import build_graph

graph = build_graph()

questions = [
"What are the prerequisites of SE 444?",
"What is my GPA if I got A in 3 credits and B+ in 4 credits?",
"Look up SE 444 and tell me if I can take it. I completed SE 301 and CS 102.",
]

for q in questions:
    print("=" * 70)
    print("QUESTION:", q)
    result = graph.invoke({"messages": [HumanMessage(q)]})
    print("INTENT:", result.get("intent"))
    for message in result["messages"]:
        message.pretty_print()
