"""Support Ticket Priority Classifier Agent.

Backend package: no UI code lives here. The Streamlit app (app.py) and the
REST API (api.py) are thin layers over :class:`SupportTicketAgent`.
"""
from .agent import SupportTicketAgent
from .ingest import ValidationError

__all__ = ["SupportTicketAgent", "ValidationError"]
