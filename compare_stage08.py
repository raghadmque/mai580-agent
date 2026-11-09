# Stage 8 experiment.
# Part A: retrieval hit rate (correct source in the top 4) for chunk sizes 400, 800, 1600.
# Part B: no RAG vs workflow RAG vs agentic RAG on the same questions.
from langchain_core.messages import HumanMessage, AIMessage
from app.rag import build_store, retrieve_docs
from app.graph import build_graph
from app.state import Context

QUESTIONS = [
    ("What is the last week I can withdraw from a course?", "withdrawal.md"),
    ("Does a W grade affect my GPA?", "withdrawal.md"),
    ("Until when can I add a new course to my schedule?", "add_drop.md"),
    ("What happens if I miss more than 20% of my classes?", "attendance.md"),
    ("What is the minimum passing grade in a course?", "grading.md"),
    ("What GPA do I need to be on the Dean's List?", "grading.md"),
    ("What happens if my cumulative GPA falls below 2.0?", "academic_probation.md"),
    ("How many credit hours can I take in the summer term?", "course_load.md"),
    ("What grade do I need in a prerequisite to take the next course?", "prerequisites.md"),
    ("If I repeat a course, which grade counts in my GPA?", "repeat_course.md"),
    ("How long do I have to finish an incomplete grade?", "incomplete_grade.md"),
    ("I missed my final exam because I was sick. Can I take a make-up exam?", "final_exams.md"),
    ("What is the penalty for plagiarism the first time?", "academic_integrity.md"),
    ("How many credit hours do I need to graduate?", "graduation.md"),
    ("How many days do I have to appeal a final grade?", "grade_appeal.md"),
    ("What is the parking fee for students on campus?", None),
    ("Is there a dress code for students?", None),
]

UNKNOWN_WORDS = ["don't know", "do not know", "not contain", "no information",
                 "not available", "couldn't find", "could not find", "not mentioned",
                 "not provided", "not specified", "does not include", "doesn't include"]


def part_a():
    print("=" * 70)
    print("PART A: retrieval hit rate by chunk size (top 4)")
    print("=" * 70)
    answerable = [(q, s) for q, s in QUESTIONS if s]
    for size in [400, 800, 1600]:
        overlap = min(150, size // 4)
        vs = build_store(size=size, overlap=overlap)
        hits = 0
        for q, src in answerable:
            found = [h["source"] for h in retrieve_docs(q, vs=vs)]
            ok = src in found
            hits += ok
            if not ok:
                print(f"  size {size} MISS: {q} (expected {src}, got {found})")
        print(f"chunk size {size}: hit rate {hits}/{len(answerable)} = {hits / len(answerable):.0%}")
        print()


def tokens(messages):
    total = 0
    for m in messages:
        if isinstance(m, AIMessage) and m.usage_metadata:
            total += m.usage_metadata.get("total_tokens", 0)
    return total


def part_b():
    print("=" * 70)
    print("PART B: no RAG vs workflow RAG vs agentic RAG")
    print("=" * 70)
    summary = {}
    for version in ["none", "workflow", "agentic"]:
        graph = build_graph(memory=False, rag=version)
        cited = 0
        unknown_ok = 0
        token_sum = 0
        print(f"\n--- version: {version} ---")
        for n, (q, src) in enumerate(QUESTIONS, start=1):
            out = graph.invoke({"messages": [HumanMessage(q)]},
                               {"recursion_limit": 15},
                               context=Context(user_id="eval-" + version))
            answer = out["messages"][-1].content
            used_tool = any(getattr(m, "tool_calls", None) and
                            any(c["name"] == "search_policies" for c in m.tool_calls)
                            for m in out["messages"])
            t = tokens(out["messages"])
            token_sum += t
            if src:
                ok = src in answer
                cited += ok
                check = "cites " + src + ": " + ("YES" if ok else "NO")
            else:
                ok = any(w in answer.lower() for w in UNKNOWN_WORDS)
                unknown_ok += ok
                check = "says I don't know: " + ("YES" if ok else "NO")
            print(f"Q{n} [{out.get('intent')}] {q}")
            print(f"   {check} | searched: {used_tool} | tokens: {t}")
            print(f"   answer: {answer[:300]}")
        summary[version] = (cited, unknown_ok, token_sum)

    answerable = sum(1 for _, s in QUESTIONS if s)
    print("\n" + "=" * 70)
    print(f"{'version':<10} | {'correct citation':>16} | {'I dont know':>11} | {'tokens':>7}")
    for v, (c, u, t) in summary.items():
        print(f"{v:<10} | {c:>2}/{answerable:<13} | {u:>2}/2{'':<7} | {t:>7}")


if __name__ == "__main__":
    part_a()
    part_b()
