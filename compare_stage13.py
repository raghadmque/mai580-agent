"""Stage 13 report: mean and spread over 3 runs per version, failure categories, judge agreement.
Reads eval/results_<version>_r<run>.json (made by eval/run_eval.py) and writes notes/stage13_results.md.
"""
import csv
import json
import statistics
from collections import Counter
from pathlib import Path

VERSIONS = ["stage03", "stage05", "stage10", "stage10fix"]
METRICS = ["correct", "route_ok", "tools_ok", "extra_calls", "latency", "cost", "tokens"]

# Failure categories, assigned by reading each failed answer, its trace and the judge's reason.
CATEGORY = {
    "po05": "retrieval miss (policy answered without searching)",
    "po09": "retrieval miss (policy answered without searching)",
    "po11": "retrieval miss (policy answered without searching)",
    "po13": "retrieval miss (policy answered without searching)",
    "g03": "tool bug (calculate_gpa grade table differs from policy)",
    "g04": "tool bug (calculate_gpa grade table differs from policy)",
    "o05": "should have refused",
    "o07": "should have refused",
    "x03": "hallucination (D treated as a passed prerequisite)",
    "p05": "incomplete answer (dropped one tool result)",
    "po12": "judge error (answer correct, extra true fact marked wrong)",
}


def load(version):
    return [json.load(open(f"eval/results_{version}_r{r}.json")) for r in (1, 2, 3)
            if Path(f"eval/results_{version}_r{r}.json").exists()]


def mean_sd(values, digits):
    m = statistics.mean(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{m:.{digits}f} ± {sd:.{digits}f}"


def main():
    lines = ["# Stage 13 results", "",
             "Mean ± standard deviation over 3 runs of the 47-case test set.", "",
             "| Version | Correct (judge) | Route OK | Tools OK | Extra tool calls | Latency (s) | Cost ($) | Tokens |",
             "|---|---|---|---|---|---|---|---|"]
    for v in VERSIONS:
        runs = load(v)
        if not runs:
            continue
        cells = []
        for m in METRICS:
            per_run = [statistics.mean(r[m] for r in run["rows"]) for run in runs]
            cells.append(mean_sd(per_run, 5 if m == "cost" else (0 if m == "tokens" else 3)))
        lines.append(f"| {v} | " + " | ".join(cells) + " |")

    for v in ["stage10", "stage10fix"]:
        failed = Counter()
        for run in load(v):
            for row in run["rows"]:
                if not row["correct"]:
                    failed[CATEGORY.get(row["id"], "uncategorised: " + row["id"])] += 1
        lines += ["", f"## Failure categories: {v} (failed answers over 3 runs x 47 cases)", "",
                  "| Category | Failures |", "|---|---|"]
        lines += [f"| {c} | {n} |" for c, n in failed.most_common()]

    grades = Path("eval/hand_grades.csv")
    if grades.exists():
        # the sheet does not show the judge's verdict; it is joined here from the results file
        judge = {r["id"]: r["correct"] for r in json.load(open("eval/results_stage10fix_r1.json"))["rows"]}
        rows = [r for r in csv.DictReader(open(grades)) if r["my_grade"].strip()]
        agree = sum((r["my_grade"].strip().lower() in ("1", "yes", "y", "correct", "true")) ==
                    judge[r["id"]] for r in rows)
        lines += ["", "## Judge agreement", "",
                  f"I graded {len(rows)} answers by hand. The judge agreed with me on {agree} of {len(rows)} "
                  f"({agree / len(rows):.0%})." if rows else "Hand grades not filled in yet."]
    Path("notes/stage13_results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
