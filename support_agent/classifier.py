"""Context-aware rule-based ticket classifier.

Design
------
* The message is split into sentences; every *signal* (legal threat, double
  charge, outage ...) is matched per sentence with regexes.
* Each match is then *qualified* by its context:
    - negated       ("I am not going to sue you")          -> ignored
    - hedged        ("maybe I was charged twice, not sure") -> severity capped
    - hypothetical  ("what happens if I get charged twice?") -> severity capped
  Capped high-stakes signals are never reported as confirmed emergencies and the
  ticket is flagged for human review.
* Severity refinements use surrounding context: amounts, repeat counts, outage
  scope, business impact.
* Sentiment + urgency can bump a ticket by one level, but never above P2 on tone
  alone (tone must not create a P1).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from .config import DEFAULT_AGENT
from .models import Classification, SentimentResult, Signal

# --------------------------------------------------------------------------- #
# Context detectors
# --------------------------------------------------------------------------- #
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|neither|nor|without|cannot|hardly|avoid|rather than|instead of)\b|n't\b", re.I
)
# A negation only governs the clause it sits in. "If you don't refund me I will take legal
# action" must NOT count as negated, so a fresh "I will / I'll / then / otherwise" clause cuts.
CLAUSE_CUT_RE = re.compile(
    r"[,;:—]|\b(?:but|however|although|though|and|so|then|otherwise|or else)\b|\bi(?:'ll|\s+will|\s+shall)\b", re.I
)
HEDGE_RE = re.compile(
    r"\b(?:maybe|perhaps|possibly|not sure|unsure|not certain|i think|i guess|i believe|i suppose|"
    r"might|may be|could be|seems?|appears?|probably|unclear|if i'?m not mistaken)\b", re.I
)
MODAL_ASK_RE = re.compile(r"\b(?:should i|can i|could i|may i|am i allowed|do i have (?:the )?right)\b", re.I)
HYPOTHETICAL_RE = re.compile(
    r"\b(?:what happens if|what if|what would happen|in case|suppose|hypothetically|"
    r"if (?:someone|a customer|one|i were|i was ever|i ever|i get|i am ever))\b", re.I
)
STRONG_URGENCY_RE = re.compile(
    r"\b(?:urgent(?:ly)?|asap|immediately|emergency|critical|right now|as soon as possible|"
    r"time[- ]sensitive|losing (?:money|customers|revenue))\b", re.I
)
MODERATE_URGENCY_RE = re.compile(
    r"\b(?:today|tonight|deadline|this (?:morning|afternoon|evening|week)|launch|waiting|"
    r"since (?:yesterday|last night|morning)|third time|again)\b", re.I
)

OUTAGE_RE = re.compile(
    r"\b(?:outage|(?:is|are|went|goes|been|has been|have been|keeps?|still)\s+down|down\s+(?:for|since|again)|"
    r"offline|unreachable|unavailable|not (?:loading|responding|working|accessible|reachable)|"
    r"stopped working|crash(?:ed|es|ing)?)\b", re.I
)
SCOPE_RE = re.compile(
    r"\b(?:all (?:of )?(?:our |the )?(?:users|customers|employees|staff|team|clients|agents|stores|accounts)|"
    r"everyone|entire|whole (?:team|company|platform|system|office)|production|live site|nobody|no one|"
    r"company-wide|org(?:anization)?-wide|many users|hundreds|thousands)\b", re.I
)
IMPACT_RE = re.compile(
    r"\b(?:blocking|blocked|can'?t work|cannot work|unable to work|since (?:yesterday|last night|morning|monday)|"
    r"for (?:\d+|several|two|three|many) (?:days|hours)|data (?:loss|lost|missing|deleted)|lost (?:my |our )?data|"
    r"business[- ]critical|revenue|customers affected|deadline)\b", re.I
)
REPEAT_RE = re.compile(
    r"\b(?:again|repeatedly|multiple times|several times|many times|every time|keeps? (?:failing|declining)|"
    r"third time|twice|three times|still failing|continues? to fail)\b", re.I
)

_MONEY_RE = re.compile(
    r"(?P<cur>₹|rs\.?|inr|\$|usd|eur|€|£|gbp)\s?(?P<num>\d[\d,]*(?:\.\d+)?)\s?"
    r"(?P<mult>k|l|lakhs?|lacs?|crores?|cr|m|million)?\b", re.I
)
_CUR_MAP = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD",
            "eur": "EUR", "€": "EUR", "£": "GBP", "gbp": "GBP"}
_MULT = {"k": 1e3, "l": 1e5, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
         "crore": 1e7, "crores": 1e7, "cr": 1e7, "m": 1e6, "million": 1e6}
_MANY_TIMES_RE = re.compile(r"\b(?:three|3|four|4|five|5|several|many|multiple)\s+times\b|\bthrice\b", re.I)


def extract_amounts(text: str) -> list[tuple[str, float]]:
    """Return [(currency_code, amount)] found in the text."""
    out = []
    for m in _MONEY_RE.finditer(text):
        cur = _CUR_MAP.get(m.group("cur").lower().rstrip("."), _CUR_MAP.get(m.group("cur").lower()))
        if not cur:
            continue
        try:
            value = float(m.group("num").replace(",", ""))
        except ValueError:
            continue
        mult = (m.group("mult") or "").lower()
        out.append((cur, value * _MULT.get(mult, 1.0)))
    return out


# --------------------------------------------------------------------------- #
# Signal definitions
# --------------------------------------------------------------------------- #
def _p(*patterns: str) -> tuple:
    return tuple(re.compile(p, re.I) for p in patterns)


@dataclass(frozen=True)
class SignalDef:
    key: str
    label: str
    category: str
    department: str
    priority: int
    weight: int                      # tie-break among equal priorities (higher wins)
    patterns: tuple
    concrete: bool = True
    high_stakes: bool = False        # capped at P2 (not P3) when hedged/hypothetical
    modal_hedge: bool = False        # "should I / can I ..." counts as a hedge
    refine: Optional[Callable] = None


def _refine_double_charge(ctx: dict) -> tuple[int, str]:
    cfg = ctx["cfg"]["severity"]
    thresholds = cfg["high_value_amount"]
    for cur, value in extract_amounts(ctx["full_text"]):
        limit = thresholds.get(cur)
        if limit and value >= limit:
            return 1, f"high-value amount ({cur} {value:,.0f} >= {limit:,.0f}) -> major financial harm"
    if _MANY_TIMES_RE.search(ctx["window"]):
        return 1, "charged three or more times -> major financial harm"
    return 2, ""


def _refine_payment_failure(ctx: dict) -> tuple[int, str]:
    if REPEAT_RE.search(ctx["window"]):
        return 2, "payment failure is repeated"
    return 3, ""


def _refine_technical(ctx: dict) -> tuple[int, str]:
    w = ctx["window"]
    if OUTAGE_RE.search(w) and SCOPE_RE.search(w):
        return 1, "service outage affecting many users/production"
    if IMPACT_RE.search(w):
        return 2, "technical problem with stated business impact or duration"
    return 3, ""


SIGNAL_DEFS: tuple = (
    SignalDef(
        "legal_threat", "Legal threat", "Legal / Regulatory", "Legal and Compliance", 1, 100,
        _p(
            r"\b(?:going to|gonna|will|shall|about to|'ll|have to|must|plan to|plan on|intend to|prepared to|ready to)\s+sue\b",
            r"\bsue\s+(?:you|u|the company|your company|them|for|against)\b",
            r"\bsuing\s+(?:you|the company|your)\b",
            r"\blawsuit\b",
            r"\blegal\s+(?:action|proceedings|notice|steps|recourse)\b",
            r"\b(?:take|taking|drag|dragging)\b[^.!?]{0,30}\bcourt\b",
            r"\b(?:my|our)\s+(?:lawyer|attorney|advocate|solicitor)s?\b(?!\s+(?:friend|cousin|brother|sister|uncle|aunt|neighbou?r|colleague))",
            r"\b(?:consult|contact|involve|hire|engage|call|talk to|speak to|speak with)(?:ing)?\s+(?:my|our|a|the)?\s*(?:lawyer|attorney|advocate|solicitor)\b",
            r"\b(?:file|filing|filed)\s+(?:a\s+)?(?:case|lawsuit|suit|fir|police complaint)\b",
        ),
        high_stakes=True, modal_hedge=True,
    ),
    SignalDef(
        "regulatory_complaint", "Regulatory complaint", "Legal / Regulatory", "Legal and Compliance", 1, 95,
        _p(
            r"(?=[^.!?]*\b(?:complain\w*|report\w*|escalat\w*|fil(?:e|ed|ing)|lodg\w+|approach\w*|notif\w+|"
            r"raise\w*|submit\w*|violat\w+|breach\w*|illegal\w*|going to|will)\b)"
            r"[^.!?]*?\b(?P<auth>rbi|reserve bank|sebi|irdai|trai|ombudsman|consumer (?:court|forum|commission|protection)|"
            r"national consumer helpline|cfpb|ftc|data protection (?:authority|board|commissioner)|"
            r"information commissioner|regulator(?:y)?(?: authority| body)?|financial conduct authority|attorney general)\b",
        ),
        high_stakes=True, modal_hedge=True,
    ),
    SignalDef(
        "data_breach", "Data breach / privacy violation", "Legal / Regulatory", "Legal and Compliance", 1, 90,
        _p(
            r"\bdata (?:breach|leak)\b",
            r"\bprivacy (?:violation|breach)\b",
            r"\bpersonal (?:data|information) (?:was |has been |got )?(?:leaked|exposed|misused|shared without)\b",
        ),
        high_stakes=True,
    ),
    SignalDef(
        "account_compromised", "Account compromised", "Technical", "Technical Support", 1, 88,
        _p(
            r"\baccount\s+(?:was |has been |got |is )?(?:hacked|compromised|hijacked)\b",
            r"\b(?:someone|somebody|a stranger|an attacker)\s+(?:has )?(?:hacked|compromised|hijacked)\s+(?:my|our) account\b",
            r"\bmy account (?:was |has been |got )?(?:hacked|compromised|hijacked)\b",
            r"\bsomeone (?:else )?(?:logged into|accessed|is using|has access to) my account\b",
        ),
        high_stakes=True,
    ),
    SignalDef(
        "unauthorized_transaction", "Unauthorized transaction", "Billing", "Billing Department", 1, 87,
        _p(
            r"\bunauthori[sz]ed\s+(?:transaction|charge|debit|payment|purchase)s?\b",
            r"\bfraudulent\s+(?:transaction|charge|debit|payment)s?\b",
            r"\b(?:someone|somebody) (?:else )?(?:charged|used) my (?:card|account)\b",
            r"\bcard (?:was |has been )?(?:stolen|compromised)\b",
        ),
        high_stakes=True,
    ),
    SignalDef(
        "double_charge", "Double charge / double billing", "Billing", "Billing Department", 2, 80,
        _p(
            r"\b(?:charged|billed|debited|deducted|invoiced)\b[^.!?]{0,25}\b(?:twice|two times|2 times|2x|double|three times|thrice|multiple times|again|more than once)\b",
            r"\b(?:double|duplicate|repeated|multiple)\s+(?:charge[sd]?|billing|payment|debit|deduction|transaction|invoice)s?\b",
            r"\b(?:twice|two times|double)\b[^.!?]{0,20}\b(?:charged|billed|debited|deducted)\b",
        ),
        refine=_refine_double_charge,
    ),
    SignalDef(
        "payment_failed_but_debited", "Payment failed but money debited", "Billing", "Billing Department", 2, 78,
        _p(
            r"\bpayment (?:failed|failure)\b[^.!?]{0,40}\b(?:but|yet)\b[^.!?]{0,40}\b(?:debited|deducted|charged)\b",
            r"\b(?:debited|deducted|charged)\b[^.!?]{0,40}\b(?:but|yet)\b[^.!?]{0,40}\b(?:not|no|didn't|did not)\b[^.!?]{0,20}\b(?:received|confirmed|activated|processed|reflect\w*)\b",
        ),
    ),
    SignalDef(
        "payment_debited_order_unpaid", "Payment debited but order unpaid", "Billing", "Billing Department", 2, 79,
        _p(
            r"\b(?:amount|money|payment|funds)\b[^.!?]{0,60}\b(?:deducted|debited|taken)\b[^.!?]{0,100}\b(?:order|booking|purchase)\b[^.!?]{0,60}\b(?:unpaid|not paid|pending|failed|unsuccessful)\b",
            r"\b(?:order|booking|purchase)\b[^.!?]{0,60}\b(?:unpaid|not paid|payment pending)\b[^.!?]{0,100}\b(?:deducted|debited|charged)\b",
            r"\b(?:amount|money|payment)\b[^.!?]{0,60}\b(?:deducted|debited)\b[^.!?]{0,100}\b(?:order|booking|purchase)\b[^.!?]{0,60}\b(?:not showing|still showing|shows as)\b[^.!?]{0,30}\b(?:unpaid|pending|failed)\b",
        ),
    ),
    SignalDef(
        "payment_failure", "Payment failure", "Billing", "Billing Department", 3, 70,
        _p(
            r"\bpayments?\b[^.!?]{0,30}\b(?:fail(?:ed|s|ing|ure)?|declin(?:ed|es|ing)|not (?:going through|working|processing|processed|successful)|rejected|stuck|error)\b",
            r"\b(?:transaction|checkout|card)\b[^.!?]{0,30}\b(?:fail(?:ed|s|ing)|declined|rejected)\b",
            r"\b(?:unable|can'?t|cannot|couldn'?t|could not|not able)\s+to\s+(?:pay|make (?:a )?payment|complete (?:the )?(?:payment|purchase|checkout))\b",
        ),
        refine=_refine_payment_failure,
    ),
    SignalDef(
        "technical_issue", "Technical failure / outage", "Technical", "Technical Support", 3, 65,
        _p(
            r"\boutage\b",
            r"\b(?:is|are|went|goes|been|has been|have been|keeps?|still)\s+down\b",
            r"\bdown\s+(?:for|since|again)\b",
            r"\b(?:offline|unreachable|unavailable)\b",
            r"\bnot (?:loading|responding|working|accessible|reachable)\b",
            r"\b(?:isn'?t|doesn'?t|does not) work(?:ing)?\b",
            r"\bstopped working\b",
            r"\b(?:crash(?:ed|es|ing)?|bug|glitch|broken|freez(?:e|es|ing)|lag(?:gy|ging)?)\b",
            r"\berror\b",
            r"\bfails? to\b|\bfailed to\b",
            r"\bunable to (?:upload|download|export|sync|load|open|install)\b",
            r"\bslow\b",
        ),
        refine=_refine_technical,
    ),
    SignalDef(
        "account_access", "Account access issue", "Account Access", "Technical Support", 3, 60,
        _p(
            r"\b(?:can'?t|cannot|can not|unable to|not able to|couldn'?t|could not|won'?t let me|doesn'?t let me)\s+(?:log ?in|login|sign ?in|access (?:my|the|our) (?:account|dashboard|profile))\b",
            r"\b(?:locked out|account (?:locked|suspended|blocked|disabled)|forgot(?:ten)? (?:my )?(?:password|username)|reset (?:my )?password|password reset)\b",
            r"\b(?:otp|2fa|mfa|two[- ]factor)\b[^.!?]{0,30}\b(?:not|isn'?t|doesn'?t|never)\b",
        ),
    ),
    SignalDef(
        "routine_billing", "Billing enquiry", "Billing", "Billing Department", 3, 50,
        _p(
            r"\binvoices?\b", r"\breceipts?\b", r"\bgst\b", r"\brefunds?\b",
            r"\bbilling\b", r"\bbills?\b", r"\bcharged\b", r"\bsubscription (?:charges?|fees?)\b",
            r"\bpayment (?:methods?|details|options?)\b",
        ),
    ),
    SignalDef(
        "churn_risk", "Churn risk (cancellation / competitor)", "Customer Retention", "Customer Success", 2, 55,
        _p(
            r"\b(?:cancel(?:l?ing)?|terminat\w+|discontinu\w+|end)\s+(?:my|our|the)\s+(?:subscription|account|contract|plan|service|membership|agreement)\b",
            r"\b(?:switch(?:ing)?|mov(?:e|ing)|shift(?:ing)?|go(?:ing)?)\s+to\s+(?:a\s+|your\s+)?(?:competitors?|another (?:provider|vendor|service|platform|company)|a different (?:provider|vendor|service|platform))\b",
            r"\b(?:will not|won'?t|do not|don'?t|not going to)\s+renew\w*\b",
            r"\bstop using (?:your|the) (?:product|service|platform|app)\b",
        ),
    ),
    SignalDef(
        "escalation_request", "Strong escalation request", "Customer Retention", "Customer Success", 2, 54,
        _p(
            r"\bescalat(?:e|ed|ion|ing)\b",
            r"\b(?:speak|talk) (?:to|with) (?:a |your |the |someone )?(?:manager|supervisor|senior|head)\b",
            r"\b(?:senior management|your (?:manager|supervisor|ceo))\b",
            r"\b(?:third|fourth|fifth|\d+(?:th|rd)) times? (?:i(?:'m| am| have)?|we(?:'re| are| have)?) (?:writing|contacting|emailing|calling|asking|raising)\b",
            r"\bno (?:one|body) (?:has )?(?:responded|replied|got back|answered)\b",
        ),
    ),
    SignalDef(
        "dissatisfaction", "Customer dissatisfaction", "Customer Retention", "Customer Success", 3, 30,
        _p(
            r"\b(?:unacceptable|disappointed|disappointing|frustrated|frustrating|worst|terrible|horrible|pathetic|fed up|poor service|bad experience|not happy|unhappy|dissatisfied)\b",
        ),
        concrete=False,
    ),
    SignalDef(
        "order_status", "Routine status enquiry", "General Inquiry", "General Support", 4, 20,
        _p(
            r"\b(?:order|shipment|delivery|package|parcel|request|application)\b[^.!?]{0,30}\b(?:status|update|tracking|arrive|delivered|dispatch(?:ed)?|shipped)\b",
            r"\b(?:where is|track(?:ing)?|status of|update on|when (?:will|is))\b[^.!?]{0,30}\b(?:order|delivery|package|shipment|refund|request|application)\b",
        ),
    ),
    SignalDef(
        "compliance_inquiry", "Compliance / privacy question", "Legal / Regulatory", "Legal and Compliance", 3, 25,
        _p(r"\b(?:gdpr|dpdp|hipaa|soc ?2|iso ?27001|data (?:residency|processing agreement)|privacy policy)\b"),
    ),
    SignalDef(
        "general_question", "General question / feature request", "General Inquiry", "General Support", 4, 10,
        _p(
            r"\b(?:how (?:do|can|to|does)|do you (?:offer|have|support|provide)|can you (?:tell|explain|share)|is it possible|"
            r"what (?:is|are)|where can|any (?:plan|way)|information (?:on|about)|more details|pricing|demo|brochure|"
            r"documentation|feature request|would (?:be )?(?:great|nice|helpful)|love to|suggestion|wish you|please add|"
            r"add support for|working hours|office hours|integrat\w+)\b",
        ),
    ),
)

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text) if s and s.strip()]


# --------------------------------------------------------------------------- #
# Classifier
# --------------------------------------------------------------------------- #
class TicketClassifier:
    def __init__(self, cfg: Optional[dict] = None):
        self.cfg = cfg or DEFAULT_AGENT

    # -- context qualifiers --------------------------------------------------
    @staticmethod
    def _is_negated(sentence: str, start: int) -> bool:
        prefix = sentence[:start]
        parts = CLAUSE_CUT_RE.split(prefix)
        clause = parts[-1] if parts else prefix
        window = " ".join(clause.split()[-6:])
        return bool(NEGATION_RE.search(window))

    def _match_def(self, d: SignalDef, sentences: list, full_text: str) -> Optional[Signal]:
        best: Optional[tuple] = None
        for i, sent in enumerate(sentences):
            for pat in d.patterns:
                m = pat.search(sent)
                if not m:
                    continue
                window = " ".join(sentences[max(0, i - 1): i + 2])
                qualifiers: list = []
                if self._is_negated(sent, m.start()):
                    qualifiers.append("negated")
                if HEDGE_RE.search(sent) or (d.modal_hedge and MODAL_ASK_RE.search(sent)):
                    qualifiers.append("hedged")
                if sent.rstrip().endswith("?") and HYPOTHETICAL_RE.search(sent):
                    qualifiers.append("hypothetical")
                priority, note = d.priority, ""
                if d.refine and "negated" not in qualifiers:
                    priority, note = d.refine({"window": window, "full_text": full_text, "cfg": self.cfg})
                effective = priority
                ignored = "negated" in qualifiers
                if not ignored and ("hedged" in qualifiers or "hypothetical" in qualifiers):
                    cap = 2 if d.high_stakes else 3
                    effective = max(priority, cap)
                    if effective != priority:
                        note = (note + "; " if note else "") + (
                            f"severity reduced from P{priority} to P{effective} because the wording is "
                            f"{' / '.join(q for q in qualifiers if q != 'negated')} - not treated as confirmed"
                        )
                evidence = (m.groupdict().get("auth") or m.group(0)).strip()[:80]
                sig = Signal(
                    key=d.key, label=d.label, category=d.category, department=d.department,
                    base_priority=priority, priority=effective, evidence=evidence,
                    sentence=sent[:200], qualifiers=qualifiers, note=note, ignored=ignored,
                    concrete=d.concrete, high_stakes=d.high_stakes,
                )
                rank = (sig.ignored, len(qualifiers), sig.priority)
                if best is None or rank < best[0]:
                    best = (rank, sig)
        return best[1] if best else None

    # -- urgency -------------------------------------------------------------
    @staticmethod
    def _urgency(text: str) -> tuple[str, list]:
        strong = sorted({m.group(0).lower() for m in STRONG_URGENCY_RE.finditer(text)})
        moderate = sorted({m.group(0).lower() for m in MODERATE_URGENCY_RE.finditer(text)})
        if len(strong) >= 2 or (strong and moderate):
            level = "High"
        elif strong or len(moderate) >= 2:
            level = "Medium"
        else:
            level = "Low"
        return level, strong + moderate

    # -- main entry ----------------------------------------------------------
    def classify(self, message: str, sentiment: SentimentResult) -> Classification:
        text = " ".join(message.split()) if "\n" not in message else message.strip()
        sentences = split_sentences(text)
        signals = [s for d in SIGNAL_DEFS if (s := self._match_def(d, sentences, text))]
        live = [s for s in signals if not s.ignored]
        urgency, indicators = self._urgency(text)
        n_words = len(text.split())
        explanation: list[str] = []
        review: list[str] = []
        tone_bumped = False

        weights = {d.key: d.weight for d in SIGNAL_DEFS}
        if live:
            primary = min(live, key=lambda s: (s.priority, -weights[s.key]))
            base = primary.priority
            category, department = primary.category, primary.department
            explanation.append(
                f"Primary signal: {primary.label} (matched “{primary.evidence}”) → P{primary.priority}."
            )
            if primary.note:
                explanation.append(f"Context: {primary.note}.")
            others = [s for s in live if s is not primary]
            if others:
                explanation.append(
                    "Also detected: " + "; ".join(f"{s.label} (P{s.priority})" for s in others) + "."
                )
            dept_reason = f"{primary.label} → {primary.department}."
            extra_depts = sorted({s.department for s in others if s.department != department and s.priority <= 3})
            if extra_depts:
                dept_reason += " Consider looping in: " + ", ".join(extra_depts) + "."
        else:
            primary = None
            base, category, department = 4, "General Inquiry", "General Support"
            dept_reason = "No specific issue detected → General Support."

        for s in signals:
            if s.ignored:
                explanation.append(
                    f"Ignored: “{s.evidence}” looks like {s.label.lower()} language but is negated "
                    f"in context (“{s.sentence[:90]}”)."
                )

        # --- decide certainty / review ------------------------------------
        certainty = "High"
        if primary is None:
            vague = sentiment.label == "Negative" or re.search(
                r"\b(?:problem|issue|wrong|complain\w*|not happy|help|concern|error)\b", text, re.I
            )
            if vague:
                base, category, department = 3, "Unclassified", "General Support"
                dept_reason = "Complaint tone but no identifiable issue → General Support for human triage."
                explanation.append(
                    "No concrete issue could be identified; set to P3 as a cautious default pending human review."
                )
                certainty = "Low"
                review.append("Complaint is unclear - no concrete issue identified.")
            else:
                explanation.append("No severity indicators found; treated as a routine enquiry (P4).")
                certainty = "Medium"
        else:
            if not primary.concrete:
                certainty = "Low"
                review.append("Customer is unhappy but the underlying problem is not described.")
                explanation.append("Dissatisfaction detected without a concrete issue; human review recommended.")
            elif primary.qualifiers:
                certainty = "Low" if primary.priority != primary.base_priority else "Medium"
            if any(s.priority != s.base_priority for s in live):
                certainty = "Low"
                for s in live:
                    if s.priority != s.base_priority:
                        review.append(
                            f"{s.label} wording is uncertain (hedged/hypothetical); severity was capped at P{s.priority}."
                        )
            if primary.key == "general_question":
                certainty = "Medium"
        if n_words < self.cfg["limits"]["min_words_for_confident_triage"]:
            certainty = "Low"
            review.append("Message is very short - not enough information to triage confidently.")

        # --- tone + urgency bump (never above P2 from tone alone) ----------
        strong_neg = sentiment.score <= self.cfg["sentiment"]["strong_negative_threshold"]
        if base >= 3 and urgency == "High" and sentiment.label == "Negative" and strong_neg:
            new_base = max(2, base - 1)
            if new_base < base:
                explanation.append(
                    f"Tone escalation: strongly negative sentiment ({sentiment.score:+.2f}) with high urgency "
                    f"({', '.join(indicators[:4])}) → raised P{base} to P{new_base} (tone alone never creates P1)."
                )
                base, tone_bumped = new_base, True

        explanation.append(f"Sentiment: {sentiment.label} (score {sentiment.score:+.2f}); urgency: {urgency}.")
        return Classification(
            base_priority=base, category=category, department=department, department_reason=dept_reason,
            urgency=urgency, urgency_indicators=indicators, signals=signals, explanation=explanation,
            certainty=certainty, needs_review=bool(review), review_reasons=review, tone_bumped=tone_bumped,
        )
