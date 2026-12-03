# NEXUS AI v2.5.0 — curated regression benchmark results

**Run command:** `python scripts/evaluate_agent.py`  
**Cases:** 20 hand-labelled examples  
**Result:** 20/20 priority matches; 20/20 category matches; 0 failed cases.

| Priority | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| P1 | 1.00 | 1.00 | 1.00 | 6 |
| P2 | 1.00 | 1.00 | 1.00 | 4 |
| P3 | 1.00 | 1.00 | 1.00 | 8 |
| P4 | 1.00 | 1.00 | 1.00 | 2 |
| Macro average | 1.00 | 1.00 | 1.00 | 20 |

This is a curated regression suite designed to lock in expected examples and known safety behaviours. It is not an independently sampled test set and must not be represented as 100% real-world accuracy. Add independently labelled, representative tickets and evaluate on a held-out set before making production performance claims.
