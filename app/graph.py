from logging import config
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from app.state import State
from app.nodes import (
    call_model, analyze, generate, review,
    classify, route_by_intent,
    answer_policy, answer_course, answer_gpa, answer_general,
    agent, final_answer,
)
from app.tools import TOOLS
from app.llm import model
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
try:
    from langgraph.checkpoint.memory import InMemorySaver
except ImportError:
    from langgraph.checkpoint.memory import MemorySaver as InMemorySaver
from langgraph.store.memory import InMemoryStore
from app.state import Context
from app.nodes import load_profile, remember, retrieve, grounded_answer, classify_complexity, route_by_complexity
from app.planning import planner, make_executor, replanner, should_continue



def build_stage1_graph():
    builder = StateGraph(State)
    builder.add_node("model", call_model)
    builder.add_edge(START, "model")
    builder.add_edge("model", END)
    return builder.compile()

def build_stage2_graph():
    builder = StateGraph(State)
    builder.add_node("analyze", analyze)
    builder.add_node("generate", generate)
    builder.add_node("review", review)
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "generate")
    builder.add_edge("generate", "review")
    builder.add_edge("review", END)
    return builder.compile()


def build_stage3_graph():
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("answer_course", answer_course)
    builder.add_node("answer_gpa", answer_gpa)
    builder.add_node("answer_general", answer_general)

    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
    route_by_intent,
    {"policy": "answer_policy", "course_info": "answer_course",
     "gpa": "answer_gpa", "planning": "answer_general", "other": "answer_general"},
)
    builder.add_edge("answer_policy", END)
    builder.add_edge("answer_course", END)
    builder.add_edge("answer_gpa", END)
    builder.add_edge("answer_general", END)
    return builder.compile()



def build_stage4_graph():
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node("final_answer", final_answer)
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": "answer_policy", "course_info": "agent",
        "gpa": "agent", "planning": "answer_general", "other": "answer_general"},
    )
    builder.add_edge("answer_policy", END)
    builder.add_edge("answer_general", END)
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "final_answer")
    builder.add_edge("final_answer", END)

    return builder.compile()

def build_stage6_graph(checkpointer=None, memory=True):
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": "answer_policy", "course_info": "agent",
        "gpa": "agent", "planning": "agent", "other": "answer_general"},
    )
    builder.add_edge("answer_policy", END)
    builder.add_edge("answer_general", END)

    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    if not memory:
        return builder.compile()
    return builder.compile(checkpointer=checkpointer or InMemorySaver())

def build_stage7_graph(checkpointer=None, memory=True, store=None):
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node("remember", remember)

    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": "answer_policy", "course_info": "agent",
         "gpa": "agent", "planning": "agent", "other": "answer_general"},
    )
    builder.add_edge("answer_policy", "remember")
    builder.add_edge("answer_general", "remember")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("remember", END)

    store = store or InMemoryStore()
    if not memory:
        return builder.compile(store=store)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), store=store)


def build_stage8_graph(checkpointer=None, memory=True, store=None, rag="workflow"):
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node("remember", remember)

    policy_route = {"none": "answer_policy", "workflow": "retrieve", "agentic": "agent"}[rag]

    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": policy_route, "course_info": "agent",
         "gpa": "agent", "planning": "agent", "other": "answer_general"},
    )
    builder.add_edge("answer_policy", "remember")
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", "remember")
    builder.add_edge("answer_general", "remember")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("remember", END)

    store = store or InMemoryStore()
    if not memory:
        return builder.compile(store=store)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), store=store)


def build_agent_graph():
    """The Stage 5 ReAct loop on its own: agent and tools, no router, no checkpointer."""
    builder = StateGraph(State)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


def build_plan_graph():
    """Stage 9: planner -> executor -> replanner, looping until the plan is empty."""
    builder = StateGraph(State)
    builder.add_node("planner", planner)
    builder.add_node("executor", make_executor(build_agent_graph()))
    builder.add_node("replanner", replanner)
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "executor")
    builder.add_edge("executor", "replanner")
    builder.add_conditional_edges("replanner", should_continue)
    return builder.compile()


def build_direct_graph():
    """Version 1: one model call, no tools (Stage 1)."""
    builder = StateGraph(State)
    builder.add_node("direct_answer", call_model)
    builder.add_edge(START, "direct_answer")
    builder.add_edge("direct_answer", END)
    return builder.compile()


def build_workflow_graph():
    """Version 2: fixed paths by intent, with RAG for policy questions (Stages 3 to 8)."""
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": "retrieve", "course_info": "agent",
         "gpa": "agent", "planning": "agent", "other": "answer_general"},
    )
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", END)
    builder.add_edge("answer_general", END)
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


def build_hybrid_graph():
    """Version 4: the complexity router picks the cheapest architecture for each request."""
    builder = StateGraph(State)
    builder.add_node("classify_complexity", classify_complexity)
    builder.add_node("react", build_agent_graph())       # compiled graphs used as nodes
    builder.add_node("workflow", build_workflow_graph())
    builder.add_node("planner", build_plan_graph())
    builder.add_edge(START, "classify_complexity")
    builder.add_conditional_edges(
        "classify_complexity",
        route_by_complexity,
        {"simple": "react", "predictable": "workflow", "complex": "planner"},
    )
    builder.add_edge("react", END)
    builder.add_edge("workflow", END)
    builder.add_edge("planner", END)
    return builder.compile()


def build_graph(checkpointer=None, memory=True, store=None):
    """The full app: profile memory around the hybrid router."""
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("hybrid", build_hybrid_graph())
    builder.add_node("remember", remember)
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "hybrid")
    builder.add_edge("hybrid", "remember")
    builder.add_edge("remember", END)

    store = store or InMemoryStore()
    if not memory:
        return builder.compile(store=store)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), store=store)


def build_direct_graph():
    """Version 1: one model call, no tools (Stage 1)."""
    builder = StateGraph(State)
    builder.add_node("direct_answer", call_model)
    builder.add_edge(START, "direct_answer")
    builder.add_edge("direct_answer", END)
    return builder.compile()


def build_workflow_graph():
    """Version 2: fixed paths by intent, with RAG for policy questions (Stages 3 to 8)."""
    builder = StateGraph(State)
    builder.add_node("classify", classify)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": "retrieve", "course_info": "agent",
         "gpa": "agent", "planning": "agent", "other": "answer_general"},
    )
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", END)
    builder.add_edge("answer_general", END)
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


def build_hybrid_graph():
    """Version 4: the complexity router picks the cheapest architecture for each request."""
    builder = StateGraph(State)
    builder.add_node("classify_complexity", classify_complexity)
    builder.add_node("react", build_agent_graph())       # compiled graphs used as nodes
    builder.add_node("workflow", build_workflow_graph())
    builder.add_node("planner", build_plan_graph())
    builder.add_edge(START, "classify_complexity")
    builder.add_conditional_edges(
        "classify_complexity",
        route_by_complexity,
        {"simple": "react", "predictable": "workflow", "complex": "planner"},
    )
    builder.add_edge("react", END)
    builder.add_edge("workflow", END)
    builder.add_edge("planner", END)
    return builder.compile()


def build_graph(checkpointer=None, memory=True, store=None):
    """The full app: profile memory around the hybrid router."""
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("hybrid", build_hybrid_graph())
    builder.add_node("remember", remember)
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "hybrid")
    builder.add_edge("hybrid", "remember")
    builder.add_edge("remember", END)

    store = store or InMemoryStore()
    if not memory:
        return builder.compile(store=store)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), store=store)


def build_stage9_graph(checkpointer=None, memory=True, store=None, rag="workflow", plan=True):
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", classify)
    builder.add_node("answer_policy", answer_policy)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node("answer_general", answer_general)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node("plan_flow", build_plan_graph())
    builder.add_node("remember", remember)

    policy_route = {"none": "answer_policy", "workflow": "retrieve", "agentic": "agent"}[rag]
    planning_route = "plan_flow" if plan else "agent"

    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges(
        "classify",
        route_by_intent,
        {"policy": policy_route, "course_info": "agent",
         "gpa": "agent", "planning": planning_route, "other": "answer_general"},
    )
    builder.add_edge("answer_policy", "remember")
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", "remember")
    builder.add_edge("answer_general", "remember")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("plan_flow", "remember")
    builder.add_edge("remember", END)

    store = store or InMemoryStore()
    if not memory:
        return builder.compile(store=store)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), store=store)



def safe_invoke(graph, inputs, limit=30, config=None, context=None):
    config = dict(config or {})
    config["recursion_limit"] = limit
    try:
        return graph.invoke(inputs, config, context=context)
    except GraphRecursionError:
        return {"messages": [AIMessage("I could not finish this request within my step budget.")]}

        
def build_prebuilt_graph():
    try:
        from langchain.agents import create_agent
        return create_agent(model, tools=TOOLS)
    except ImportError:
        from langgraph.prebuilt import create_react_agent
        return create_react_agent(model, TOOLS)


if __name__ == "__main__":
    print(build_graph().get_graph().draw_mermaid())
