"""Run the curated NEXUS regression benchmark and report classification metrics.

This is a transparent, hand-labelled regression set, not an independent real-world
accuracy estimate. Each case is isolated to prevent duplicate linking across cases.
"""
from __future__ import annotations

import json
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from support_agent import SupportTicketAgent

CASES = ROOT / "evaluation" / "benchmark.jsonl"
LABELS = ["P1", "P2", "P3", "P4"]


def metrics(expected: list[str], predicted: list[str], labels: list[str]) -> dict:
    result = {}
    for label in labels:
        tp = sum(e == label and p == label for e, p in zip(expected, predicted))
        fp = sum(e != label and p == label for e, p in zip(expected, predicted))
        fn = sum(e == label and p != label for e, p in zip(expected, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result[label] = {"precision": precision, "recall": recall, "f1": f1, "support": sum(e == label for e in expected)}
    result["macro_avg"] = {k: sum(result[label][k] for label in labels) / len(labels) for k in ("precision", "recall", "f1")}
    return result


def main() -> int:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = []
    with tempfile.TemporaryDirectory(prefix="nexus-eval-") as tmp:
        agent = SupportTicketAgent(db_path=str(Path(tmp) / "benchmark.sqlite"))
        for index, case in enumerate(cases):
            ticket = agent.process({
                "customer_name": "Benchmark Customer",
                "customer_email": f"benchmark-{index}@example.com",
                "customer_tier": "Standard",
                "channel": "Web Form",
                "message": case["message"],
            })
            checks = {
                "priority": ticket["final_priority"] == case["expected_priority"],
                "category": ticket["category"] == case["expected_category"],
                "department": ticket["department"] == case["expected_department"],
                "review": ticket["needs_review"] == case["expected_review"],
            }
            rows.append({"id": case["id"], "predicted_priority": ticket["final_priority"],
                        "expected_priority": case["expected_priority"], "predicted_category": ticket["category"],
                        "expected_category": case["expected_category"], "checks": checks})

    expected = [r["expected_priority"] for r in rows]
    predicted = [r["predicted_priority"] for r in rows]
    correct = sum(r["predicted_priority"] == r["expected_priority"] for r in rows)
    category_correct = sum(r["predicted_category"] == r["expected_category"] for r in rows)
    print(f"Curated regression cases: {len(rows)}")
    print(f"Priority exact matches: {correct}/{len(rows)} ({correct / len(rows):.1%})")
    print(f"Category exact matches: {category_correct}/{len(rows)} ({category_correct / len(rows):.1%})")
    print("Priority macro metrics:")
    print(json.dumps(metrics(expected, predicted, LABELS), indent=2))
    failures = [r for r in rows if not all(r["checks"].values())]
    print(f"Failed cases: {len(failures)}")
    for row in failures:
        print(json.dumps(row, ensure_ascii=False))
    # Exit non-zero if any hand-labelled expected behaviour regresses.
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
