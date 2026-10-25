from app.graph import build_graph, build_prebuilt_graph

print("===== MY STAGE 5 GRAPH =====")
print(build_graph().get_graph().draw_mermaid())

print("===== PREBUILT AGENT =====")
print(build_prebuilt_graph().get_graph().draw_mermaid())
