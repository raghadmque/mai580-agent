"""Stage 11 restart test.
Step 1: python restart_stage11.py start    (pauses on approval, then the program ends)
Step 2: python restart_stage11.py resume   (a new program finds the pending approval in SQLite and approves it)
"""
import os
import sqlite3
import sys

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.graph import build_graph
from app.state import Context

DB = os.getenv("STAGE11_DB", "data/stage11_restart.db")   # file that survives the restart
CFG = {"configurable": {"thread_id": "restart-test"}, "recursion_limit": 30}
CTX = Context(user_id="s001")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    conn = sqlite3.connect(DB, check_same_thread=False)
    graph = build_graph(checkpointer=SqliteSaver(conn))

    if mode == "start":
        out = graph.invoke({"messages": [HumanMessage("Register me in SE 301 for Fall.")]}, CFG, context=CTX)
        print("Paused for approval:", "__interrupt__" in out)
        if "__interrupt__" in out:
            print("Request:", out["__interrupt__"][0].value)
        print("Now the program stops. Run: python restart_stage11.py resume")
    elif mode == "resume":
        snapshot = graph.get_state(CFG)
        print("Pending approval found after restart:", snapshot.interrupts)
        if not snapshot.interrupts:
            print("Nothing pending. Run the start step first.")
            return
        out = graph.invoke(Command(resume={"action": "approve"}), CFG, context=CTX)
        print("agent>", out["messages"][-1].content)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
