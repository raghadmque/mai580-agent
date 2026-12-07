"""Stage 15 report: the Stage 13 evaluation with reflection off (Stage 14 app) and on.
Writes notes/stage15_results.md."""
import json
import statistics
from pathlib import Path

from app.reflection import ABSTAIN_TEXT


def stats(version):
    runs = [json.load(open(p)) for p in sorted(Path("eval").glob(f"results_{version}_r*.json"))]
    rows = [r for run in runs for r in run["rows"]]
    abst = [r.get("abstained") or ABSTAIN_TEXT in r["answer"] for r in rows]
    return {
        "runs": len(runs), "answers": len(rows),
        "task success": statistics.mean(r["correct"] for r in rows),
        "wrong answers": statistics.mean((not r["correct"]) and not a for r, a in zip(rows, abst)),
        "abstentions": statistics.mean(abst),
        "answers with a retry": statistics.mean(r.get("retries", 0) > 0 for r in rows),
        "tokens": statistics.mean(r["tokens"] for r in rows),
        "latency (s)": statistics.mean(r["latency"] for r in rows),
        "cost ($)": statistics.mean(r["cost"] for r in rows),
        "_rows": rows,
    }


def main():
    off, on = stats("stage14after"), stats("stage15")
    keys = [k for k in on if not k.startswith("_") and k not in ("runs", "answers")]
    fmt = lambda k, v: f"{v:.1%}" if k in ("task success", "wrong answers", "abstentions",
                                            "answers with a retry") else (
        f"{v:.5f}" if k == "cost ($)" else (f"{v:.0f}" if k == "tokens" else f"{v:.2f}"))
    lines = ["# Stage 15 results", "", f"47 cases x 3 runs each ({on['answers']} answers per version).", "",
             "| Metric | Reflection off (Stage 14) | Reflection on (Stage 15) |", "|---|---|---|"]
    lines += [f"| {k} | {fmt(k, off[k])} | {fmt(k, on[k])} |" for k in keys]
    lines += ["", "## Answers that were retried or abstained (reflection on)", "",
              "| Case | Retries | Abstained | Correct | Answer (start) |", "|---|---|---|---|---|"]
    for r in on["_rows"]:
        if r.get("retries") or r.get("abstained"):
            lines.append(f"| {r['id']} | {r['retries']} | {'yes' if r['abstained'] else 'no'} | "
                         f"{'yes' if r['correct'] else 'no'} | {r['answer'][:110].replace(chr(10), ' ')} |")
    Path("notes/stage15_results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
