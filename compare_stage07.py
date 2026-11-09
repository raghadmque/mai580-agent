# Stage 7 experiment.
# Part A: 2 users, 2 threads each. A's facts must appear in A's new thread, never in B's.
# Part B: tell the agent a wrong fact, correct it, check which version is stored.
from langchain_core.messages import HumanMessage
from langgraph.store.memory import InMemoryStore
from app.graph import build_graph
from app.state import Context

store = InMemoryStore()
graph = build_graph(store=store)


def ask(user, thread, text):
    out = graph.invoke({"messages": [HumanMessage(text)]},
                       {"configurable": {"thread_id": thread}, "recursion_limit": 15},
                       context=Context(user_id=user))
    print("[" + user + " | " + thread + "] you>  ", text)
    print("[" + user + " | " + thread + "] agent>", out["messages"][-1].content[:250])
    print()


def show(user):
    item = store.get(("students", user), "profile")
    print("PROFILE", user, ":", item.value if item else {})
    print()


print("PART A: two users, two threads each")
ask("s001", "A-1", "Hi, I study Software Engineering and I completed CS 201 and STAT 220.")
ask("s002", "B-1", "Hi, I study Data Science and I completed MATH 101.")
show("s001")
show("s002")
ask("s001", "A-2", "Which courses have I completed, and what do I study?")
ask("s002", "B-2", "Which courses have I completed, and what do I study?")
ask("s002", "B-2", "Have I completed CS 201?")

print("PART B: wrong fact, then correction")
ask("s001", "A-3", "I also completed MATH 210.")
show("s001")
ask("s001", "A-3", "Sorry, that was wrong. I did not complete MATH 210. I completed MATH 101 instead.")
show("s001")
ask("s001", "A-4", "Which courses have I completed?")
