import operator 
from dataclasses import dataclass
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


@dataclass
class Context:
    user_id: str  # Stage 7: set by the app at login, never by the model
    role: str = "student"   # Stage 14: decides which tools are allowed (student or staff)


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]   # Stage 1

    analysis: str      # Stage 2: what the user is really asking
    draft: str         # Stage 2: first answer before review
    intent: str
    profile: dict      # Stage 7: facts about the student, loaded from the store
    retrieved_docs: list[dict]   # Stage 8: passages found by retrieve
    plan: list[str]                                              # Stage 9: steps still to do
    past_steps: Annotated[list[tuple[str, str]], operator.add]   # Stage 9: (step, result) pairs done
    step_start: int                                              # Stage 9: where this request's steps begin
    complexity: str   # Stage 10: simple, predictable, or complex
    safety_status: str   # Stage 14: ok, blocked, tool_denied, tool_limit, invalid_args
    evaluation_score: float  # Stage 15: 1.0 if the validator found every claim supported
    critique: list[str]      # Stage 15: the unsupported claims
    retry_count: int         # Stage 15: retries used for this request (reset at its start)
