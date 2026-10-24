import time
from langchain_core.messages import HumanMessage
from langchain_core.callbacks import get_usage_metadata_callback
from app.graph import build_stage1_graph, build_graph

questions = [
    "What is a credit hour?",
    "Can I take 21 credits?",
    "How is GPA calculated?",
    "What happens if I fail a course?",
    "What are the prerequisites of SE 444 at Alfaisal?",
    "Can I drop a course after week 6?",
    "Can I withdraw from a course after week 6?",
    "Can I take a course pass/fail?",
    "how long does it take to graduate?",
    "how many credits do I need to graduate?",
]

for name, graph in [( "Stage 1", build_stage1_graph() ), ( "Stage 2", build_graph() )]:
    for q in questions:
        with get_usage_metadata_callback() as cb:
            start = time.time()
            result = graph.invoke({ "messages": [HumanMessage(q)] })
            seconds = round(time.time() - start, 1)
            tokens = sum(u[ "total_tokens" ] for u in cb.usage_metadata.values())
            print( "=====", name, "|", q )
            print( "seconds:", seconds, "| tokens:", tokens )
            print( result[ "messages" ][-1].content )
            print()
