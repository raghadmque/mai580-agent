from langgraph.types import Command
import sqlite3
import uuid
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.memory import InMemoryStore
from app.graph import build_graph
from app.monitor import run_traced
from app.state import Context

def ask_human(request):
    """Shows the paused tool calls and returns the advisor's decision."""
    print("\nAPPROVAL NEEDED:")
    for c in request["tool_calls"]:
        print("   ", c["name"], c["args"])
    answer = input("approve / reject / edit? ").strip().lower()
    if answer == "approve":
        return {"action": "approve"}
    if answer == "edit":
        new_calls = []
        for c in request["tool_calls"]:
            args = dict(c["args"])
            for key, value in args.items():
                new_value = input(f"  {key} [{value}]: ").strip()
                if new_value:
                    args[key] = new_value
            new_calls.append({"name": c["name"], "args": args, "id": c["id"], "type": "tool_call"})
        return {"action": "edit", "tool_calls": new_calls}
    reason = input("Reason for rejection: ").strip()
    return {"action": "reject", "reason": reason}


def ask_traced(graph, question, config, ctx):
    """Stage 12: every request (and every resume after an approval) is written to eval/traces.jsonl."""
    run = run_traced(graph, {"messages": [HumanMessage(question)]}, config, ctx)
    while run.get("interrupt"):                                          # Stage 11
        run = run_traced(graph, Command(resume=ask_human(run["interrupt"])), config, ctx)
    return run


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
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 30}
    ctx = Context(user_id=user_id)
    run = ask_traced(graph, question, config, ctx)
    if run["status"] == "error":
        print("agent> Sorry, something went wrong:", run["error"])
    else:
        print("agent>", run["answer"])
    print(f"   [route {run['route']} | {run['latency_s']} s | "
          f"{run['tokens_in'] + run['tokens_out']} tokens | ${run['cost_usd']}]")
