"""Orchestrates ingestion -> analysis -> priority -> duplicates -> SLA -> acknowledgement -> storage."""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .acknowledgement import ACK_STATUS, build_acknowledgement
from .classifier import TicketClassifier
from .config import DEFAULT_DB_PATH, get_logger, load_agent_config, load_sla_config
from .database import (
    STATUS_DUPLICATE, STATUS_IN_PROGRESS, STATUS_PENDING, STATUS_RESOLVED, VALID_STATUSES, TicketDB, iso,
)
from .duplicates import is_duplicate
from .email_delivery import send_acknowledgement
from .ingest import normalize_ticket
from .models import Classification, SentimentResult
from .sentiment import SentimentAnalyzer
from .sla import due_at, humanize_minutes

log = get_logger()


def _msg_hash(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text.strip().lower()).encode()).hexdigest()[:16]


class SupportTicketAgent:
    def __init__(
        self,
        db_path: Optional[str] = None,
        sla_config_path: Optional[str] = None,
        agent_config_path: Optional[str] = None,
        sentiment: Optional[SentimentAnalyzer] = None,
    ):
        self.sla = load_sla_config(sla_config_path)
        self.cfg = load_agent_config(agent_config_path)
        self.db = TicketDB(db_path or os.environ.get("TICKETS_DB_PATH") or str(DEFAULT_DB_PATH))
        self.sentiment = sentiment or SentimentAnalyzer(self.cfg)
        self.classifier = TicketClassifier(self.cfg)
        self.vip_tiers = set(self.sla["vip_tiers"])

    # ------------------------------------------------------------------ SLA --
    def sla_minutes(self, priority: str) -> int:
        return int(self.sla["priorities"][priority]["first_response_minutes"])

    def priority_label(self, priority: str) -> str:
        return self.sla["priorities"][priority]["label"]

    # --------------------------------------------------------------- analysis --
    def _analyze(self, message: str) -> tuple[SentimentResult, Classification]:
        try:
            sentiment = self.sentiment.analyze(message)
        except Exception:
            log.exception("Sentiment analysis failed; defaulting to Neutral")
            sentiment = SentimentResult("Neutral", 0.0, "unavailable", None)
        try:
            return sentiment, self.classifier.classify(message, sentiment)
        except Exception:
            log.exception("Classifier failed; using safe fallback (P3, human review)")
            return sentiment, Classification(
                base_priority=3, category="Unclassified", department="General Support",
                department_reason="Automatic analysis failed → General Support for human triage.",
                urgency="Low", urgency_indicators=[], signals=[],
                explanation=["Automatic analysis failed; ticket set to P3 and flagged for human review."],
                certainty="Low", needs_review=True,
                review_reasons=["Automatic classification failed - needs manual triage."],
            )

    # ------------------------------------------------------------- main entry --
    def process(self, raw: dict, now: Optional[datetime] = None) -> dict:
        """Ingest one ticket and return the stored ticket object.

        Raises ``ValidationError`` for unacceptable input. The returned dict has an extra
        key ``exact_resubmission`` - True when the identical message was already received
        (same email, same channel, inside the duplicate window) and no new ticket was made.
        """
        now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        t = normalize_ticket(raw, now, self.cfg)
        created: datetime = t["created_at"]
        mhash = _msg_hash(t["message"])
        window = timedelta(minutes=self.cfg["duplicates"]["window_minutes"])

        candidates = (
            self.db.find_candidates(t["customer_email"], created - window, created + window)
            if t["customer_email"] else []
        )

        # 1. Exact re-submission (double click / retry): do not create anything new.
        for c in candidates:
            if c["message_hash"] == mhash and c["channel"] == t["channel"]:
                log.info("exact resubmission of %s ignored", c["ticket_id"])
                return {**c, "exact_resubmission": True}

        # 2. Analysis
        sentiment, cls = self._analyze(t["message"])
        original = f"P{cls.base_priority}"
        final_n = cls.base_priority
        explanation = list(cls.explanation)
        vip = t["customer_tier"] in self.vip_tiers
        elevated = False
        if vip:
            if final_n > 1:
                final_n -= 1
                elevated = True
                explanation.append(
                    f"VIP escalation: {t['customer_tier']} customer → priority raised from {original} to P{final_n}."
                )
            else:
                explanation.append(f"{t['customer_tier']} customer, already P1 → no further escalation possible.")
        final = f"P{final_n}"

        review_reasons = list(cls.review_reasons)
        if t["contact_missing"]:
            review_reasons.append("No customer email - cannot be contacted or checked for duplicates.")
        needs_review = bool(review_reasons)

        # 3. Duplicate detection (only roots from the same email inside the window)
        duplicate_of = related_to = None
        dup_info: list = []
        status = STATUS_PENDING
        department, dept_reason = cls.department, cls.department_reason
        sla_min = self.sla_minutes(final)
        sla_due = due_at(created, sla_min)
        for c in candidates:
            dup, sim, why = is_duplicate(
                t["message"], c["message"], cls.category, c["category"], self.cfg["duplicates"]
            )
            if not dup:
                continue
            cross = c["channel"] != t["channel"]
            gap = abs((created - datetime.fromisoformat(c["created_at"])).total_seconds()) / 60
            info = {"original": c["ticket_id"], "similarity": round(sim, 2), "reason": why,
                    "cross_channel": cross, "minutes_apart": round(gap, 1)}
            if int(final[1]) < int(c["final_priority"][1]):
                # New message is MORE severe than the original -> must not be buried under it.
                related_to = c["ticket_id"]
                info["suppressed"] = False
                explanation.append(
                    f"Similar to {c['ticket_id']} but more severe ({final} vs {c['final_priority']}); "
                    f"kept as its own ticket and linked as related."
                )
                dup_info.append(info)
                break
            duplicate_of = c["ticket_id"]
            info["suppressed"] = True
            dup_info.append(info)
            status = STATUS_DUPLICATE
            final, original = c["final_priority"], c["original_priority"]
            elevated = c["vip_elevated"]
            department, dept_reason = c["department"], f"Linked to {c['ticket_id']} ({c['department']})."
            sla_min = c["sla_minutes"]
            sla_due = datetime.fromisoformat(c["sla_due_at"])
            explanation.append(
                f"Duplicate of {c['ticket_id']} ({why}; {'different channel' if cross else 'same channel'}; "
                f"{gap:.0f} min apart). Linked instead of escalating independently; priority inherited ({final})."
            )
            break

        ticket_id = self._new_id(created)
        sla_text = humanize_minutes(sla_min)
        original_sla_text = sla_text if duplicate_of else None
        ack = build_acknowledgement(
            ticket_id=ticket_id, name=t["customer_name"], priority=final, priority_label=self.priority_label(final),
            department=department, category=cls.category, sla_text=sla_text, sentiment_label=sentiment.label,
            tier=t["customer_tier"], vip_elevated=elevated, needs_review=needs_review,
            duplicate_of=duplicate_of, original_sla_text=original_sla_text,
        )

        record: dict[str, Any] = {
            "ticket_id": ticket_id, "created_at": iso(created), "ingested_at": iso(now),
            "customer_name": t["customer_name"], "customer_email": t["customer_email"],
            "customer_tier": t["customer_tier"], "channel": t["channel"], "message": t["message"],
            "message_hash": mhash, "sentiment_label": sentiment.label, "sentiment_score": sentiment.score,
            "sentiment_method": sentiment.method, "sentiment_confidence": sentiment.confidence,
            "urgency": cls.urgency, "urgency_indicators": cls.urgency_indicators, "category": cls.category,
            "department": department, "department_reason": dept_reason, "original_priority": original,
            "final_priority": final, "vip_elevated": elevated, "priority_explanation": explanation,
            "signals": [s.to_dict() for s in cls.signals], "decision_certainty": cls.certainty,
            "needs_review": needs_review, "review_reasons": review_reasons, "data_notes": t["data_notes"],
            "status": status, "duplicate_of": duplicate_of, "related_to": related_to, "duplicate_info": dup_info,
            "sla_minutes": sla_min, "sla_due_at": iso(sla_due), "first_response_at": None,
            "acknowledgement": ack, "ack_status": ACK_STATUS,
        }
        try:
            self.db.insert(record)
        except Exception:
            log.exception("Failed to store ticket")
            raise
        # Send a real email only when explicitly enabled and fully configured.
        # The outbox records sent/failed/mock state for auditability.
        try:
            delivery = send_acknowledgement(
                recipient=record.get("customer_email") or "",
                subject=f"[NEXUS AI] We received your support request {ticket_id}",
                body=ack,
            )
            self.db.enqueue_acknowledgement(record, delivery)
            ack_status = {
                "sent": "Sent by SMTP",
                "failed": "SMTP delivery failed - retry required",
                "simulated_queued": "Generated - mock delivery only",
            }.get(delivery["delivery_status"], "Generated - delivery status unknown")
            self.db.update_ack_status(ticket_id, ack_status)
            if delivery["delivery_status"] == "failed":
                log.warning("Acknowledgement delivery failed for %s: %s", ticket_id, delivery.get("error"))
        except Exception:
            log.exception("Acknowledgement delivery/outbox failed; ticket remains stored")
        log.info(
            "ticket=%s channel=%s tier=%s category=%s %s->%s dept=%s sentiment=%s(%+.2f) certainty=%s review=%s dup_of=%s related=%s",
            ticket_id, t["channel"], t["customer_tier"], cls.category, original, final, department,
            sentiment.label, sentiment.score, cls.certainty, needs_review, duplicate_of, related_to,
        )
        return {**self.db.get(ticket_id), "exact_resubmission": False}

    def _new_id(self, created: datetime) -> str:
        for _ in range(5):
            tid = f"TKT-{created:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
            if self.db.get(tid) is None:
                return tid
        raise RuntimeError("could not generate a unique ticket id")

    # ----------------------------------------------------------- queue actions --
    def set_status(self, ticket_id: str, status: str, now: Optional[datetime] = None) -> dict:
        if status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {VALID_STATUSES}")
        ticket = self.db.get(ticket_id)
        if ticket is None:
            raise KeyError(ticket_id)
        responded = iso(now or datetime.now(timezone.utc)) if status in (STATUS_IN_PROGRESS, STATUS_RESOLVED) else None
        self.db.update_status(ticket_id, status, responded)
        log.info("ticket=%s status -> %s", ticket_id, status)
        return self.db.get(ticket_id)

    def get_ticket(self, ticket_id: str) -> Optional[dict]:
        return self.db.get(ticket_id)

    def list_tickets(self, limit: Optional[int] = None) -> list[dict]:
        return self.db.list(limit)

    def reset(self) -> int:
        return self.db.clear()
