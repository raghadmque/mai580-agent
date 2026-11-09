from dataclasses import dataclass
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


@dataclass
class Context:
    user_id: str  # Stage 7: set by the app at login, never by the model


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]   # Stage 1

    analysis: str      # Stage 2: what the user is really asking
    draft: str         # Stage 2: first answer before review
    intent: str
    profile: dict      # Stage 7: facts about the student, loaded from the store
    retrieved_docs: list[dict]   # Stage 8: passages found by retrieve