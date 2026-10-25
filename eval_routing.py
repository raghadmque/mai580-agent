import json
from collections import Counter
from langchain_core.messages import HumanMessage
from app.nodes import classify

rows = [json.loads(line) for line in open("eval/routing.jsonl") if line.strip()]

correct = 0
confusion = Counter()
results = []

for row in rows:
    predicted = classify({"messages": [HumanMessage(row["text"])]})["intent"]
    expected = row["intent"]
    ok = predicted == expected
    correct += ok
    confusion[(expected, predicted)] += 1
    results.append({"text": row["text"], "expected": expected, "predicted": predicted, "correct": ok})
    print("OK  " if ok else "MISS", "|", expected, "->", predicted, "|", row["text"])

accuracy = correct / len(rows)
print()
print("Accuracy:", correct, "of", len(rows), "=", round(accuracy * 100), "%")

labels = ["policy", "course_info", "gpa", "planning", "other"]
print()
print("Confusion table (rows = expected, columns = predicted)")
print("| expected \\ predicted | " + " | ".join(labels) + " |")
print("|---" * (len(labels) + 1) + "|")
for e in labels:
    print("| " + e + " | " + " | ".join(str(confusion[(e, p)]) for p in labels) + " |")

with open("eval/routing_results.json", "w") as f:
    json.dump({"accuracy": accuracy, "results": results}, f, indent=2)
