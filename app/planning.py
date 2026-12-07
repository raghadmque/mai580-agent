# Stage 9: plan-then-execute with replanning.
from typing import Optional
from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langgraph.errors import GraphRecursionError
from app.llm import model
from langgraph.config import get_stream_writer

MAX_STEPS = 8                  # safety cap: never run more than 8 steps per request
STATS = {"tool_calls": 0}      # counted by the executor, read by the experiment


class Plan(BaseModel):
    steps: list[str] = Field(description="Ordered, concrete steps. Each step is one sub-task.")


class Decision(BaseModel):
    done: bool
    final_answer: Optional[str] = None
    remaining_steps: list[str] = []


planner_llm = model.with_structured_output(Plan)
replanner_llm = model.with_structured_output(Decision)


def _request(state):
    """The student's latest message (the request we are planning for)."""
    for m in reversed(state["messages"]):
        if m.type == "human":
            return m.content
    return ""


def _this_run(state):
    """Only the steps done for the current request, not older requests in the thread."""
    return state.get("past_steps", [])[state.get("step_start", 0):]


def planner(state):
    plan = planner_llm.invoke([
        SystemMessage(
            "You plan for an academic advisor agent. Break the request into at most 6 steps. "
            "Each step must be one sub-task the advisor can do with its tools: course lookup, "
            "prerequisite check, eligible courses, timetable, GPA calculation, policy search. "
            f"Student profile: {state.get('profile', {})}"),
        HumanMessage(_request(state)),
    ])
    return {"plan": plan.steps[:6], "step_start": len(state.get("past_steps", []))}


def make_executor(react_graph):
    def executor(state):
        step = state["plan"][0]
        earlier = "\n".join(f"- {s}: {r}" for s, r in _this_run(state))
        text = f"Original request: {_request(state)}\nDo only this step: {step}"
        if earlier:
            text += f"\n\nResults of earlier steps:\n{earlier}"
        try:
            out = react_graph.invoke(
                {"messages": [HumanMessage(text)], "profile": state.get("profile", {})},
                {"recursion_limit": 12})
            result = out["messages"][-1].content
            STATS["tool_calls"] += sum(len(getattr(m, "tool_calls", None) or [])
                                       for m in out["messages"])
        except GraphRecursionError:
            result = "This step stopped: the step budget ran out."
            get_stream_writer()({"event": "step_budget_exhausted", "step": step})   # Stage 12
        return {"past_steps": [(step, result)]}
    return executor


def replanner(state):
    done = _this_run(state)
    d = replanner_llm.invoke([SystemMessage(
        f"Original request: {_request(state)}\n"
        f"Plan: {state['plan']}\nCompleted: {done}\n"
        "If the request is fully answered, set done=true and write final_answer for the student, "
        "covering every part of the request. Otherwise list ONLY the remaining steps.")])
    if d.done or not d.remaining_steps or len(done) >= MAX_STEPS:
        answer = d.final_answer or "\n\n".join(r for _, r in done)
        return {"plan": [], "messages": [AIMessage(answer)]}
    return {"plan": d.remaining_steps}


def should_continue(state) -> str:
    return "executor" if state["plan"] else "__end__"
