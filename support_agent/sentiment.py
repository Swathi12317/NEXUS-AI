"""Sentiment analysis: VADER (offline, free) with a keyword fallback.

VADER is lexicon-based. It produces an intensity score, NOT a calibrated
probability, so we never report a "confidence" for it (confidence=None).
We extend the lexicon with support-domain terms and neutralise words that VADER
scores as positive but that are neutral in support tickets ("help", "support").
"""
from __future__ import annotations

import re
from typing import Optional

from .config import DEFAULT_AGENT, get_logger
from .models import SentimentResult

log = get_logger()

DOMAIN_LEXICON = {
    "unacceptable": -2.6, "scam": -3.0, "fraud": -3.0, "furious": -3.0,
    "ridiculous": -2.2, "sue": -2.0, "lawsuit": -2.5, "outage": -1.8,
    "overcharged": -2.5, "negligence": -2.5, "illegal": -2.5, "escalate": -1.2,
    "cancel": -1.0, "stuck": -1.0, "refund": -0.3, "twice": -0.5,
    "charged": -0.6, "debited": -0.6, "deducted": -0.6, "urgent": -0.8,
    "crash": -1.8, "crashes": -1.8, "crashing": -1.8, "broken": -2.0,
    "nobody": -0.8, "ignored": -2.0, "unresolved": -1.8, "failed": -1.8,
    "fails": -1.8, "failing": -1.8,
    # neutral in support context but scored positive by VADER:
    "help": 0.0, "support": 0.0, "please": 0.2, "important": 0.0, "active": 0.0,
    "like": 0.0, "work": 0.0, "interested": 0.0, "hope": 0.0, "want": 0.0, "ready": 0.0,
}

_NEG_WORDS = {
    "angry", "furious", "terrible", "horrible", "awful", "worst", "unacceptable",
    "ridiculous", "useless", "pathetic", "disappointed", "frustrated", "frustrating",
    "fed", "scam", "fraud", "broken", "failed", "failing", "crash", "ignored",
    "nobody", "never", "unhappy", "poor", "bad", "wrong", "problem", "sue",
    "lawsuit", "illegal", "complaint", "twice", "stuck", "cancel",
}
_POS_WORDS = {
    "thanks", "thank", "great", "love", "excellent", "amazing", "happy", "good",
    "wonderful", "awesome", "perfect", "appreciate", "pleased", "helpful", "fantastic",
}
_WORD_RE = re.compile(r"[a-z']+")


class SentimentAnalyzer:
    def __init__(self, cfg: Optional[dict] = None, force_fallback: bool = False):
        cfg = (cfg or DEFAULT_AGENT)["sentiment"]
        self.pos_t = float(cfg["positive_threshold"])
        self.neg_t = float(cfg["negative_threshold"])
        self._vader = None
        self.method = "keyword-fallback"
        if not force_fallback:
            try:
                from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

                self._vader = SentimentIntensityAnalyzer()
                self._vader.lexicon.update(DOMAIN_LEXICON)
                self.method = "vader+domain-lexicon"
            except Exception as exc:  # ImportError or resource problems
                log.warning("VADER unavailable (%s); using keyword fallback", exc)

    def _label(self, score: float) -> str:
        if score >= self.pos_t:
            return "Positive"
        if score <= self.neg_t:
            return "Negative"
        return "Neutral"

    def analyze(self, text: str) -> SentimentResult:
        if self._vader is not None:
            try:
                score = float(self._vader.polarity_scores(text)["compound"])
                return SentimentResult(self._label(score), round(score, 3), self.method, None)
            except Exception:
                log.exception("VADER failed at runtime; falling back")
        return self._fallback(text)

    def _fallback(self, text: str) -> SentimentResult:
        words = _WORD_RE.findall(text.lower())
        neg = sum(w in _NEG_WORDS for w in words)
        pos = sum(w in _POS_WORDS for w in words)
        total = neg + pos
        score = 0.0 if total == 0 else (pos - neg) / (total + 1.0)
        return SentimentResult(self._label(score), round(score, 3), "keyword-fallback", None)
