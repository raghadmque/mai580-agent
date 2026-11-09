from langchain_core.messages import AIMessage, SystemMessage
from app.llm import model
from app.state import State
from langchain_core.messages import trim_messages
TRIM = True

def recent(messages):
    if not TRIM:
        return messages
    return trim_messages(messages, strategy="last", max_tokens=20,token_counter=len, start_on="human", include_system=True)


def call_model(state: State) -> dict:
    reply = model.invoke(state["messages"])
    return {"messages": [reply]}          # an update, not the whole state

#worker 1:
def analyze(state: State) -> dict:
    prompt = SystemMessage(
        "Restate the student's request in one sentence and list the facts needed to answer it."
    )
    return {"analysis": model.invoke([prompt] + state["messages"]).content}

#worker 2:
def generate(state: State) -> dict:
    prompt = SystemMessage(f"You are an academic advisor. Request analysis:\n{state['analysis']}")
    return {"draft": model.invoke([prompt] + state["messages"]).content}

#worker 3:
def review(state: State) -> dict:
    prompt = SystemMessage(
        "Rewrite the draft so it is correct, polite, and under 120 words. "
        "If it states a fact you cannot verify, say so explicitly.\n\nDRAFT:\n" + state["draft"]
    )
    final = model.invoke([prompt]).content
    return {"messages": [AIMessage(final)]}

from typing import Literal
from pydantic import BaseModel, Field

Intent = Literal["policy", "course_info", "gpa", "planning", "other"]


class Classification(BaseModel):
    intent: Intent = Field(description="The single best category for the request")

classifier = model.with_structured_output(Classification)

def classify(state: State) -> dict:
    system = SystemMessage(
        "Classify the student’s latest request. "
        "policy = university rules, deadlines, probation, withdrawal; "
        "course_info = a specific course code like SE 444, its prerequisites, credits, or teacher; "
        "gpa = grade calculations; planning = choosing future courses; other = anything else."
    )
    result = classifier.invoke([system] + state["messages"])
    return {"intent": result.intent}

def route_by_intent(state: State) -> str:
    return state["intent"]

def answer_with(instructions: str, state: State) -> dict:
    system = SystemMessage(instructions)
    reply = model.invoke([system] + recent(state["messages"]))
    return {"messages": [reply]}

def answer_policy(state: State) -> dict:
    return answer_with("You are an academic advisor. Explain the university rule the student asks about.", state)

def answer_course(state: State) -> dict:
    return answer_with("You are an academic advisor. Answer the question about this specific course.", state)

def answer_gpa(state: State) -> dict:
    return answer_with("You are an academic advisor. Do the GPA calculation step by step.", state)

def answer_general(state: State) -> dict:
    return answer_with("You are a friendly academic advisor. Answer briefly.", state)

from app.tools import TOOLS

model_with_tools = model.bind_tools(TOOLS)


def agent(state: State) -> dict:
    system = SystemMessage("You are an academic advisor. Use tools for course facts and arithmetic.")
    return {"messages": [model_with_tools.invoke([system] + recent(state["messages"]))]}



def final_answer(state: State) -> dict:
    return {"messages": [model.invoke(state["messages"])]}
