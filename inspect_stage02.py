from langchain_core.messages import HumanMessage
from app.graph import build_graph

graph = build_graph()
question = { "messages": [HumanMessage("Can I take 21 credits?")] }

for update in graph.stream(question, stream_mode="updates"):
    print(update)
    print()
