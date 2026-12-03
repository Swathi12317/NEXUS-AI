"""Duplicate-ticket detection.

Two tickets are duplicates when ALL of the following hold:
  1. same customer email (case-insensitive),
  2. ticket timestamps are at most ``window_minutes`` apart (inclusive),
  3. the messages describe the same complaint (see ``is_duplicate``).

Text similarity uses concept-normalised token vectors (cosine), so a reworded
complaint ("charged twice" vs "double charge ... debited two times") still matches.
The channel may differ (the highlighted case) or be the same.
"""
from __future__ import annotations

import math
import re
from collections import Counter

_STOP = set(
    "a an the and or but if so to of in on at for with from by is are was were be been am i me my we our you your it its "
    "this that these those there here have has had do does did not no yes please hi hello dear team sir madam thanks thank "
    "regards can could would should will just also again earlier sent email about as into over".split()
)
_CONCEPTS = {
    "charge": {"charged", "charge", "charges", "billed", "billing", "debited", "debit", "deducted", "deduction", "deduct"},
    "double": {"twice", "double", "duplicate", "duplicated", "times", "two", "2x", "doubled"},
    "refund": {"refund", "refunded", "reimburse", "reimbursed", "reimbursement"},
    "fail": {"failed", "fails", "failing", "failure", "declined", "rejected"},
    "login": {"login", "log", "signin", "sign"},
}
_REVERSE = {w: k for k, ws in _CONCEPTS.items() for w in ws}
_TOKEN_RE = re.compile(r"[a-z0-9₹#$]+")
_ID_RE = re.compile(r"#?\d[\d,.]*\d|#?\d{3,}")


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> list[str]:
    out = []
    for raw in _TOKEN_RE.findall(text.lower()):
        raw = raw.strip("#$₹")
        if not raw or raw in _STOP:
            continue
        out.append(_REVERSE.get(raw, _stem(raw)))
    return out


def identifiers(text: str) -> set[str]:
    """Order numbers, amounts and other numeric references (commas stripped)."""
    return {m.group(0).lstrip("#").replace(",", "").rstrip(".") for m in _ID_RE.finditer(text)}


def cosine(a: list[str], b: list[str]) -> float:
    ca, cb = Counter(a), Counter(b)
    if not ca or not cb:
        return 0.0
    dot = sum(ca[t] * cb[t] for t in ca)
    return dot / (math.sqrt(sum(v * v for v in ca.values())) * math.sqrt(sum(v * v for v in cb.values())))


def is_duplicate(new_text: str, old_text: str, new_category: str, old_category: str, cfg: dict) -> tuple[bool, float, str]:
    """Return (is_duplicate, similarity, reason)."""
    sim = cosine(tokenize(new_text), tokenize(old_text))
    shared = identifiers(new_text) & identifiers(old_text)
    same_cat = new_category == old_category
    if sim >= cfg["text_similarity_threshold"]:
        return True, sim, f"message text is highly similar ({sim:.2f})"
    if same_cat and shared and sim >= cfg["shared_identifier_threshold"]:
        return True, sim, f"same category, shared reference(s) {sorted(shared)} and similar text ({sim:.2f})"
    if same_cat and sim >= cfg["same_category_threshold"]:
        return True, sim, f"same category and similar text ({sim:.2f})"
    return False, sim, f"not similar enough ({sim:.2f})"
