"""Automated tests. Numbered tests map to the 10 required cases in the brief."""
import json
from datetime import timedelta

import pytest

from support_agent import SupportTicketAgent, ValidationError
from support_agent.ingest import parse_raw_email
from support_agent.sentiment import SentimentAnalyzer
from tests.conftest import T0

LEGAL = ("This is the third time I'm writing. If my money isn't returned today I will sue your company "
         "and take legal action.")
REGULATORY = ("I have filed a complaint with the RBI ombudsman about your handling of my refund and will "
              "escalate to the consumer forum.")
DOUBLE_SMALL = "I was charged twice for order #4821. Rs 2,499 was debited two times. Please refund the extra amount."
DOUBLE_BIG = "My card was debited twice for Rs 1,50,000 on the annual plan. Please refund."
ROUTINE_BILLING = "Could you please send me a copy of my invoice for November? I need it for my records."
GENERAL = "Do you offer an API for integrating with our CRM? Would love more details on pricing."
AMBIGUOUS_BILLING = "I think maybe I was charged twice, not sure - my statement looks odd. Could someone check?"


# ---- 1-5: classification ---------------------------------------------------
def test_01_legal_threat_is_p1(submit):
    t = submit(LEGAL)
    assert t["final_priority"] == "P1"
    assert t["department"] == "Legal and Compliance"
    assert t["category"] == "Legal / Regulatory"
    assert not t["needs_review"]
    assert any("Legal threat" in line for line in t["priority_explanation"])


def test_02_regulatory_complaint_is_p1(submit):
    t = submit(REGULATORY)
    assert t["final_priority"] == "P1"
    assert t["department"] == "Legal and Compliance"


def test_03a_double_billing_modest_amount_is_p2(submit):
    t = submit(DOUBLE_SMALL)
    assert t["final_priority"] == "P2"
    assert t["department"] == "Billing Department"


def test_03b_double_billing_high_value_is_p1(submit):
    t = submit(DOUBLE_BIG)
    assert t["final_priority"] == "P1"
    assert any("high-value" in line for line in t["priority_explanation"])


def test_04_routine_billing_enquiry_is_p3(submit):
    t = submit(ROUTINE_BILLING)
    assert t["final_priority"] == "P3"
    assert t["department"] == "Billing Department"


def test_05_general_product_enquiry_is_p4(submit):
    t = submit(GENERAL)
    assert t["final_priority"] == "P4"
    assert t["department"] == "General Support"
    assert t["category"] == "General Inquiry"


# ---- 6: VIP ------------------------------------------------------------------
@pytest.mark.parametrize("tier", ["Enterprise", "VIP"])
def test_06_vip_is_elevated_one_tier(submit, tier):
    t = submit(ROUTINE_BILLING, tier=tier)
    assert (t["original_priority"], t["final_priority"]) == ("P3", "P2")
    assert t["vip_elevated"] is True
    assert any("VIP escalation" in line for line in t["priority_explanation"])


def test_06_standard_and_premium_not_elevated(submit):
    for tier in ("Standard", "Premium"):
        t = submit(ROUTINE_BILLING, tier=tier)
        assert t["final_priority"] == "P3" and not t["vip_elevated"]


def test_06_vip_p1_stays_p1(submit):
    t = submit(LEGAL, tier="VIP")
    assert (t["original_priority"], t["final_priority"]) == ("P1", "P1")
    assert t["vip_elevated"] is False


def test_06_vip_p4_becomes_p3(submit):
    t = submit(GENERAL, tier="Enterprise")
    assert (t["original_priority"], t["final_priority"]) == ("P4", "P3")


# ---- 7-8: duplicates ---------------------------------------------------------
REWORDED = "Double charge on order #4821 - Rs 2,499 got deducted two times. Please refund."


def test_07_duplicate_within_one_hour_across_channels_is_linked(submit):
    first = submit(DOUBLE_SMALL, minutes=0, email="Dup@Example.com", channel="Email")
    second = submit(REWORDED, minutes=20, email="dup@example.com", channel="Web Form")
    assert second["duplicate_of"] == first["ticket_id"]
    assert second["status"] == "Duplicate (Linked)"
    assert second["final_priority"] == first["final_priority"]
    assert second["duplicate_info"][0]["cross_channel"] is True
    assert "linked" in second["acknowledgement"]


def test_07_boundary_exactly_sixty_minutes_is_duplicate(submit):
    first = submit(DOUBLE_SMALL, minutes=0, email="b@example.com", channel="Email")
    second = submit(REWORDED, minutes=60, email="b@example.com")
    assert second["duplicate_of"] == first["ticket_id"]


def test_08_similar_ticket_after_one_hour_is_not_duplicate(submit):
    submit(DOUBLE_SMALL, minutes=0, email="late@example.com", channel="Email")
    second = submit(REWORDED, minutes=90, email="late@example.com")
    assert second["duplicate_of"] is None
    assert second["status"] == "Pending"


def test_07_different_customer_same_text_is_not_duplicate(submit):
    submit(DOUBLE_SMALL, minutes=0, email="a@example.com")
    other = submit(DOUBLE_SMALL, minutes=5, email="b@example.com")
    assert other["duplicate_of"] is None


def test_07_unrelated_message_same_customer_is_not_duplicate(submit):
    submit(DOUBLE_SMALL, minutes=0, email="same@example.com")
    other = submit(GENERAL, minutes=5, email="same@example.com")
    assert other["duplicate_of"] is None


def test_exact_resubmission_does_not_create_a_second_ticket(agent, submit):
    first = submit(DOUBLE_SMALL, minutes=0, email="x@example.com")
    again = submit(DOUBLE_SMALL, minutes=2, email="x@example.com")
    assert again["exact_resubmission"] is True
    assert again["ticket_id"] == first["ticket_id"]
    assert len(agent.list_tickets()) == 1


def test_more_severe_followup_is_not_buried_under_original(submit):
    first = submit("I was charged twice for order #77. Please refund Rs 999.", minutes=0, email="s@example.com")
    second = submit("I was charged twice for order #77 of Rs 999. Refund now or I will sue and take legal action.",
                    minutes=10, email="s@example.com", channel="Email")
    assert second["duplicate_of"] is None
    assert second["related_to"] == first["ticket_id"]
    assert second["final_priority"] == "P1"


# ---- 9: missing / invalid input ----------------------------------------------
def test_09_missing_customer_info_is_accepted_but_flagged_and_never_invented(agent):
    t = agent.process({"message": "My app keeps crashing when I try to export reports."}, now=T0)
    assert t["customer_name"] is None and t["customer_email"] is None
    assert t["customer_tier"] == "Standard"
    assert t["needs_review"] is True
    assert t["acknowledgement"].startswith("Hello,\n")
    assert "None" not in t["acknowledgement"]
    assert any("email" in n.lower() for n in t["data_notes"])


@pytest.mark.parametrize(
    "raw, fragment",
    [
        ({"message": ""}, "message is required"),
        ({"message": "   "}, "message is required"),
        ({"message": "hi there friend", "customer_email": "not-an-email"}, "valid email"),
        ({"message": "hi there friend", "customer_tier": "Gold"}, "customer_tier"),
        ({"message": "hi there friend", "channel": "Fax"}, "channel"),
        ({"message": "hi there friend", "timestamp": "yesterday-ish"}, "timestamp"),
        ({"message": "hi there friend", "timestamp": "2027-12-02T10:00:00+00:00"}, "future"),
    ],
)
def test_09_invalid_input_is_rejected_with_clear_errors(agent, raw, fragment):
    with pytest.raises(ValidationError) as exc:
        agent.process(raw, now=T0)
    assert fragment in str(exc.value)
    assert agent.list_tickets() == []


# ---- 10: ambiguity / safe failure -------------------------------------------
def test_10_unclear_complaint_is_flagged_not_escalated(submit):
    t = submit("Something is wrong with my account and I am not happy. Please check.")
    assert t["final_priority"] not in ("P1", "P2")
    assert t["needs_review"] is True
    assert t["decision_certainty"] == "Low"


def test_safe_failure_hedged_double_charge_is_not_a_confirmed_financial_emergency(submit):
    t = submit(AMBIGUOUS_BILLING)
    assert t["final_priority"] == "P3", "must not be escalated to P1/P2 on uncertain wording"
    assert t["needs_review"] is True
    assert any("uncertain" in r for r in t["review_reasons"])
    assert any("not treated as confirmed" in line for line in t["priority_explanation"])
    assert "personally review" in t["acknowledgement"]


def test_safe_failure_hedged_legal_language_is_never_p1(submit):
    t = submit("Not sure but I may need to talk to a lawyer at some point.")
    assert t["final_priority"] != "P1"
    assert t["needs_review"] is True


def test_safe_failure_hypothetical_question_is_not_a_complaint(submit):
    t = submit("What happens if I get charged twice?")
    assert t["final_priority"] in ("P3", "P4")
    assert t["needs_review"] is True


# ---- context understanding (beyond keywords) ---------------------------------
def test_negated_legal_language_is_ignored(submit):
    t = submit("I am not going to sue anyone, I just need a copy of my invoice.")
    assert t["final_priority"] == "P3"
    assert t["category"] == "Billing"
    assert any(line.startswith("Ignored") for line in t["priority_explanation"])


def test_conditional_ultimatum_is_still_a_threat(submit):
    t = submit("If you don't refund me I will take legal action.")
    assert t["final_priority"] == "P1"


def test_a_customer_named_sue_is_not_a_legal_threat(submit):
    t = submit("My name is Sue and I was charged twice for order 12.")
    assert t["category"] == "Billing"


def test_gdpr_pre_sales_question_is_not_a_regulatory_complaint(submit):
    t = submit("Is your product GDPR compliant?")
    assert t["final_priority"] == "P3"


def test_outage_with_broad_scope_is_p1_but_personal_problem_is_not(submit):
    assert submit("Our whole team cannot log in, the platform is down for all our users.")["final_priority"] == "P1"
    assert submit("The export button is not working on my laptop today.")["final_priority"] == "P3"


def test_repeated_payment_failure_is_p2_single_is_p3(submit):
    assert submit("My payment failed again, it keeps declining on checkout.")["final_priority"] == "P2"
    assert submit("My payment failed at checkout just now.")["final_priority"] == "P3"


def test_tone_raises_priority_but_never_to_p1(submit):
    t = submit("URGENT!! This is unacceptable, I am furious, my invoice is wrong and I need it fixed immediately today")
    assert t["original_priority"] == "P2" and t["final_priority"] == "P2"
    assert any("Tone escalation" in line for line in t["priority_explanation"])


def test_routine_status_enquiry_is_p4(submit):
    assert submit("Where is my order #1234?")["final_priority"] == "P4"


# ---- acknowledgement, SLA, simulation honesty -----------------------------------
def test_acknowledgement_content_for_p1(submit):
    t = submit(LEGAL, name="Arjun Rao")
    ack = t["acknowledgement"]
    assert ack.startswith("Hello Arjun Rao,")
    assert "P1 - Critical" in ack and "Legal and Compliance" in ack
    assert "15 minutes" in ack and t["ticket_id"] in ack


def test_acknowledgement_defaults_to_mock_when_smtp_is_disabled(submit):
    t = submit(GENERAL)
    assert "mock" in t["ack_status"].lower()


def test_sla_values_come_from_json_config(tmp_path):
    cfg = tmp_path / "sla.json"
    cfg.write_text(json.dumps({"priorities": {"P1": {"label": "Critical", "first_response_minutes": 5}}}))
    a = SupportTicketAgent(db_path=str(tmp_path / "t.db"), sla_config_path=str(cfg))
    t = a.process({"customer_email": "a@example.com", "message": LEGAL, "timestamp": T0.isoformat()}, now=T0)
    assert t["sla_minutes"] == 5 and "5 minutes" in t["acknowledgement"]
    assert a.sla_minutes("P2") == 60  # unspecified priorities keep defaults


def test_default_sla_targets(submit):
    expected = {LEGAL: 15, DOUBLE_SMALL: 60, ROUTINE_BILLING: 240, GENERAL: 1440}
    for msg, minutes in expected.items():
        assert submit(msg)["sla_minutes"] == minutes


def test_corrupt_config_falls_back_to_defaults(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    a = SupportTicketAgent(db_path=str(tmp_path / "t.db"), sla_config_path=str(bad))
    assert a.sla_minutes("P1") == 15


# ---- robustness -------------------------------------------------------------------
def test_sentiment_fallback_works_without_vader():
    s = SentimentAnalyzer(force_fallback=True)
    r = s.analyze("This is terrible, the worst service, I am very disappointed")
    assert r.label == "Negative" and r.method == "keyword-fallback"
    assert r.confidence is None, "no fabricated confidence"


def test_agent_works_with_fallback_sentiment(tmp_path):
    a = SupportTicketAgent(db_path=str(tmp_path / "t.db"), sentiment=SentimentAnalyzer(force_fallback=True))
    t = a.process({"customer_email": "a@example.com", "message": DOUBLE_SMALL, "timestamp": T0.isoformat()}, now=T0)
    assert t["final_priority"] == "P2" and t["sentiment_method"] == "keyword-fallback"


def test_classifier_crash_degrades_to_safe_fallback(agent, submit, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(agent.classifier, "classify", boom)
    t = submit(LEGAL)
    assert t["final_priority"] == "P3"
    assert t["needs_review"] is True and t["category"] == "Unclassified"


def test_sentiment_crash_degrades_to_neutral(agent, submit, monkeypatch):
    monkeypatch.setattr(agent.sentiment, "analyze", lambda text: (_ for _ in ()).throw(RuntimeError("x")))
    t = submit(ROUTINE_BILLING)
    assert t["sentiment_label"] == "Neutral" and t["sentiment_method"] == "unavailable"
    assert t["final_priority"] == "P3"


def test_tickets_persist_across_agent_instances(tmp_path):
    path = str(tmp_path / "persist.db")
    t = SupportTicketAgent(db_path=path).process(
        {"customer_email": "p@example.com", "message": GENERAL, "timestamp": T0.isoformat()}, now=T0)
    again = SupportTicketAgent(db_path=path).get_ticket(t["ticket_id"])
    assert again is not None and again["message"] == GENERAL


def test_ticket_ids_are_unique(submit):
    ids = {submit(GENERAL, email=f"u{i}@example.com")["ticket_id"] for i in range(25)}
    assert len(ids) == 25


def test_status_workflow_records_first_response(agent, submit):
    t = submit(LEGAL)
    updated = agent.set_status(t["ticket_id"], "In Progress", now=T0 + timedelta(minutes=5))
    assert updated["first_response_at"] is not None
    with pytest.raises(ValueError):
        agent.set_status(t["ticket_id"], "Banana")


def test_sla_status_helper(agent, submit):
    from support_agent.sla import sla_status
    t = submit(LEGAL, minutes=0)
    assert sla_status(t, T0 + timedelta(minutes=5))["state"] == "on_track"
    assert sla_status(t, T0 + timedelta(minutes=13))["state"] == "at_risk"
    assert sla_status(t, T0 + timedelta(minutes=40))["state"] == "breached"
    met = agent.set_status(t["ticket_id"], "Resolved", now=T0 + timedelta(minutes=10))
    assert sla_status(met, T0 + timedelta(minutes=40))["state"] == "met"


def test_messages_with_html_or_sql_are_stored_verbatim(agent, submit):
    nasty = "<script>alert(1)</script>'; DROP TABLE tickets;-- I was charged twice for order 9"
    t = submit(nasty)
    assert t["message"] == nasty
    assert len(agent.list_tickets()) == 1


# ---- email parsing ----------------------------------------------------------------
def test_parse_raw_email_extracts_fields():
    raw = ("From: Asha Verma <asha@example.com>\nSubject: Charged twice\n"
           "Date: Wed, 02 Dec 2026 09:30:00 +0000\n\nI was billed twice.\nPlease refund.")
    p = parse_raw_email(raw)
    assert p["customer_name"] == "Asha Verma" and p["customer_email"] == "asha@example.com"
    assert p["channel"] == "Email" and p["timestamp"].year == 2026
    assert "Charged twice" in p["message"] and "billed twice" in p["message"]


def test_parse_raw_email_without_headers_uses_whole_text():
    p = parse_raw_email("just a plain message with no headers")
    assert p["customer_email"] is None and p["message"] == "just a plain message with no headers"


def test_account_hacked_by_someone_is_p1_and_routes_to_technical_support(submit):
    ticket = submit("Someone hacked my account and changed my password without permission.")
    assert ticket["final_priority"] == "P1"
    assert ticket["category"] == "Technical"
    assert ticket["department"] == "Technical Support"
    assert any(signal["key"] == "account_compromised" for signal in ticket["signals"])



def test_acknowledgement_is_recorded_in_mock_outbox(agent, submit):
    ticket = submit(GENERAL, email="outbox@example.com", channel="Web Form")
    outbox = agent.db.get_acknowledgement(ticket["ticket_id"])
    assert outbox is not None
    assert outbox["delivery_mode"] == "mock"
    assert outbox["delivery_status"] == "simulated_queued"
    assert outbox["recipient"] == "outbox@example.com"
    assert outbox["message"] == ticket["acknowledgement"]
    assert "mock" in ticket["ack_status"].lower()


def test_acknowledgement_outbox_is_separate_and_persistent(tmp_path):
    db_path = str(tmp_path / "outbox.db")
    agent1 = SupportTicketAgent(db_path=db_path)
    ticket = agent1.process({"customer_email": "persist@example.com", "message": GENERAL})
    agent2 = SupportTicketAgent(db_path=db_path)
    outbox = agent2.db.get_acknowledgement(ticket["ticket_id"])
    assert outbox and outbox["delivery_status"] == "simulated_queued"
