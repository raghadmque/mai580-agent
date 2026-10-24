from app.llm import model
from app.state import State


def call_model(state: State) -> dict:
    reply = model.invoke(state["messages"])
    return {"messages": [reply]}          # an update, not the whole state