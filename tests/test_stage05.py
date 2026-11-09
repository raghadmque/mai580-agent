from langchain_core.messages import HumanMessage, AIMessage
from app.graph import build_graph, safe_invoke
from functools import partial
build_graph = partial(build_graph, memory=False)


def test_loop_uses_two_tools():
    out = build_graph().invoke({ "messages": [HumanMessage(
        "Look up SE 444 and check if I can take it. I completed SE 301 and CS 220." )] })
    called = [c["name"] for m in out["messages"] for c in getattr(m, "tool_calls", [])]
    assert "check_prerequisites" in called

def test_step_budget_gives_polite_answer():
    out = safe_invoke(build_graph(), {"messages": [HumanMessage("What is SE 444?")]}, limit=1)
    assert isinstance(out["messages"][-1], AIMessage)
    assert "step budget" in out["messages"][-1].content
                            