"""Template-based acknowledgement generator.

Acknowledgements are *generated text only*. Nothing is emailed or texted by this
project - ``ACK_STATUS`` is stored with every ticket to make that explicit.
"""
from __future__ import annotations

from typing import Optional

ACK_STATUS = "Generated (simulated) - NOT sent to the customer"

_EMPATHY = {
    "Billing": "We understand how important it is to get billing matters resolved quickly.",
    "Technical": "We understand how disruptive technical problems can be.",
    "Account Access": "We understand how frustrating it is to be unable to reach your account.",
    "Legal / Regulatory": "We take concerns of this nature seriously.",
    "Customer Retention": "We value your feedback and want to make this right.",
}


def build_acknowledgement(
    *, ticket_id: str, name: Optional[str], priority: str, priority_label: str, department: str,
    category: str, sla_text: str, sentiment_label: str, tier: str, vip_elevated: bool,
    needs_review: bool, duplicate_of: Optional[str] = None, original_sla_text: Optional[str] = None,
) -> str:
    greeting = f"Hello {name}," if name else "Hello,"
    lines = [greeting, ""]

    if duplicate_of:
        lines.append(
            f"We have received your message. It appears to relate to the request you already sent us "
            f"(ticket {duplicate_of}), so we have linked the two rather than opening a separate case."
        )
        lines.append("There is no need to resubmit - your original ticket remains active.")
        if original_sla_text:
            lines += ["", f"Our team aims to respond within {original_sla_text}."]
    else:
        urgent = " for immediate review" if priority == "P1" else ""
        team = department.replace(" Department", "")  # "Billing Department" -> "Billing team"
        lines.append(
            f"We have received your support request. Your ticket has been classified as "
            f"{priority} - {priority_label} and forwarded to our {team} team{urgent}."
        )
        if sentiment_label == "Negative" or category == "Legal / Regulatory":
            lines.append(_EMPATHY.get(category, "We are sorry for the trouble this has caused."))
            if sentiment_label == "Negative":
                lines.append("We are sorry for the frustration this has caused.")
        if vip_elevated:
            lines.append(f"As a valued {tier} customer, your request has been given priority handling.")
        if needs_review:
            lines.append("A member of our team will personally review the details of your request.")
        lines += ["", f"Our team aims to respond within {sla_text}."]

    lines += ["", f"Your ticket ID is {ticket_id}.", "", "Thank you for contacting our support team."]
    return "\n".join(lines)
