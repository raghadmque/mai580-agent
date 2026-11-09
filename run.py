import sqlite3
import uuid
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.memory import InMemoryStore
from app.graph import build_graph, safe_invoke
from app.state import Context


def new_thread():
    return str(uuid.uuid4())[:8]


conn = sqlite3.connect("memory.db", check_same_thread=False)
saver = SqliteSaver(conn)
store = InMemoryStore()
graph = build_graph(checkpointer=saver, store=store)

user_id = input("user id (for example s001): ").strip() or "s001"
thread_id = input("thread id (press Enter for a new one): ").strip() or new_thread()
print("user:", user_id, "| thread:", thread_id)

while True:
    question = input("you> ").strip()
    if question in {"exit", "quit"}:
        break
    if question == "/new":
        thread_id = new_thread()
        print("new thread:", thread_id)
        continue
    if question.startswith("/user "):
        user_id = question.split(" ", 1)[1].strip()
        thread_id = new_thread()
        print("user:", user_id, "| thread:", thread_id)
        continue
    if question == "/profile":
        item = store.get(("students", user_id), "profile")
        print("profile:", item.value if item else {})
        continue
    if question == "/forget":
        store.delete(("students", user_id), "profile")
        print("profile deleted for", user_id)
        continue
    config = {"configurable": {"thread_id": thread_id}}
    result = safe_invoke(graph, {"messages": [HumanMessage(question)]},
                         config=config, context=Context(user_id=user_id))
    print("agent>", result["messages"][-1].content)