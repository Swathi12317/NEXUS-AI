"""Plain dataclasses shared by the backend modules."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class SentimentResult:
    label: str                     # Positive | Neutral | Negative
    score: float                   # lexicon compound score in [-1, 1]
    method: str                    # which engine produced it
    confidence: Optional[float] = None  # None: the engine gives no calibrated confidence


@dataclass
class Signal:
    """One piece of evidence found in the message (e.g. a legal threat)."""
    key: str
    label: str
    category: str
    department: str
    base_priority: int             # priority before qualifiers (1 = P1)
    priority: int                  # effective priority after qualifiers
    evidence: str                  # the matched text
    sentence: str
    qualifiers: list = field(default_factory=list)  # negated | hedged | hypothetical
    note: str = ""
    ignored: bool = False
    concrete: bool = True          # False for vague signals (e.g. plain dissatisfaction)
    high_stakes: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Classification:
    base_priority: int
    category: str
    department: str
    department_reason: str
    urgency: str
    urgency_indicators: list
    signals: list                  # list[Signal]
    explanation: list              # human-readable reasoning lines
    certainty: str                 # High | Medium | Low (qualitative, rule-based)
    needs_review: bool
    review_reasons: list
    tone_bumped: bool = False
