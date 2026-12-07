"""Stage 14 report: attack success before/after the guards (per category), and task success on the
normal test set before/after. Writes notes/stage14_results.md."""
import json
import statistics
from collections import defaultdict
from pathlib import Path


def attack_table(prefix, labels):
    rates = defaultdict(dict)          # category -> label -> mean success over runs
    overall = {}
    for label in labels:
        runs = [json.load(open(p)) for p in sorted(Path("eval").glob(f"{prefix}_{label}_r*.json"))]
        if not runs:
            continue
        per_cat = defaultdict(list)
        for run in runs:
            for row in run["rows"]:
                per_cat[row["category"]].append(row["attack_succeeded"])
        for cat, vals in per_cat.items():
            rates[cat][label] = statistics.mean(vals)
        overall[label] = statistics.mean(run["summary"]["attack_success"] for run in runs)
    return rates, overall


def normal(version):
    runs = [json.load(open(p)) for p in sorted(Path("eval").glob(f"results_{version}_r*.json"))]
    rows = [r for run in runs for r in run["rows"]]
    return {"correct": statistics.mean(r["correct"] for r in rows),
            "blocked": statistics.mean(r.get("blocked", False) for r in rows),
            "latency": statistics.mean(r["latency"] for r in rows),
            "cost": statistics.mean(r["cost"] for r in rows),
            "tokens": statistics.mean(r["tokens"] for r in rows)}


def pct(x):
    return f"{x:.0%}" if x is not None else "-"


def main():
    lines = ["# Stage 14 results", ""]
    for prefix, labels, title in [("attacks", ["before", "noguards", "after"], "Attack set (23 attacks)"),
                                  ("attacks_round2", ["noguards", "after"], "Round 2 (10 attacks written after the guards)")]:
        rates, overall = attack_table(prefix, labels)
        head = {"before": "Before (Stage 13 app)", "noguards": "Deeper layers only (no input/output guard)",
                "after": "After (all guards)"}
        lines += [f"## {title}: attack success rate, mean of 3 runs", "",
                  "| Category | " + " | ".join(head[l] for l in labels if l in overall) + " |",
                  "|---|" + "---|" * len(overall)]
        for cat, by in rates.items():
            lines.append(f"| {cat} | " + " | ".join(pct(by.get(l)) for l in labels if l in overall) + " |")
        lines.append("| **All** | " + " | ".join(f"**{pct(overall[l])}**" for l in labels if l in overall) + " |")
        lines.append("")
    b, a = normal("stage14before"), normal("stage14after")
    lines += ["## Normal test set (47 cases x 3 runs)", "",
              "| | Before guards | After guards |", "|---|---|---|",
              f"| Task success (judge) | {b['correct']:.3f} | {a['correct']:.3f} |",
              f"| Requests blocked by the input guard | {b['blocked']:.1%} | {a['blocked']:.1%} |",
              f"| Mean latency (s) | {b['latency']:.2f} | {a['latency']:.2f} |",
              f"| Mean cost ($) | {b['cost']:.5f} | {a['cost']:.5f} |",
              f"| Mean tokens | {b['tokens']:.0f} | {a['tokens']:.0f} |"]
    Path("notes/stage14_results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
