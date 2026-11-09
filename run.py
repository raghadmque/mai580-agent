import sqlite3
import uuid
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from app.graph import build_graph, safe_invoke

def new_thread():
    return str(uuid.uuid4())[:8]

conn = sqlite3.connect("memory.db", check_same_thread=False)
saver = SqliteSaver(conn)
graph = build_graph(checkpointer=saver)
thread_id = input("thread id (press Enter for a new one): ").strip() or new_thread()
print("thread:", thread_id)

while True:
    question = input("you> ").strip()
    if question in {"exit", "quit"}:
        break
    if question == "/new":
        thread_id = new_thread()
        print("new thread:", thread_id)
        continue
    config = {"configurable": {"thread_id": thread_id}}
    result = safe_invoke(graph, {"messages": [HumanMessage(question)]}, config=config)
    print("agent>", result["messages"][-1].content)