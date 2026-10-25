from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from app.graph import build_stage1_graph, build_graph

questions = [
    "What are the prerequisites of SE 444?",
    "How many credits is AI 350?",
    "Which semester is SE 401 offered?",
    "What is my GPA if I got A in 3 credits and B+ in 4 credits?",
    "I got B in 3 credits and C in 3 credits. What is my GPA?",
    "Look up SE 444 and tell me if I can take it. I completed SE 301 and CS 102.",
]

stage1 = build_stage1_graph()
stage4 = build_graph()

for q in questions:
    print("=" * 70)
    print("QUESTION:", q)

    s1 = stage1.invoke({"messages": [HumanMessage(q)]})
    print("\nSTAGE 1 ANSWER:")
    print(s1["messages"][-1].content)

    s4 = stage4.invoke({"messages": [HumanMessage(q)]})
    print("\nSTAGE 4 INTENT:", s4.get("intent"))
    for m in s4["messages"]:
        if isinstance(m, AIMessage) and m.tool_calls:
            for call in m.tool_calls:
                print("TOOL CALLED:", call["name"], call["args"])
        if isinstance(m, ToolMessage):
            print("TOOL RESULT:", m.content)
    print("\nSTAGE 4 ANSWER:")
    print(s4["messages"][-1].content)
    print()
