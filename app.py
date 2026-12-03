"""Streamlit dashboard for the Support Ticket Priority Classifier Agent.

All classification logic lives in ``support_agent``; this file is presentation only.
Run:  streamlit run app.py
"""
from __future__ import annotations

import html
import os
from datetime import datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st


# ---------------------------------------------------------------- email config ---
# Streamlit Community Cloud stores deployment credentials in st.secrets.
# The support_agent configuration reads environment variables, so copy the
# approved secret values into os.environ before importing support_agent.
_EMAIL_SECRET_KEYS = (
    "ENABLE_EMAIL_DELIVERY",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USE_TLS",
    "SMTP_USE_SSL",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "SMTP_TIMEOUT_SECONDS",
    "ENABLE_EMAIL_INGESTION",
    "IMAP_HOST",
    "IMAP_PORT",
    "IMAP_USER",
    "IMAP_PASSWORD",
    "IMAP_MAILBOX",
    "IMAP_TIMEOUT_SECONDS",
)

try:
    for _secret_key in _EMAIL_SECRET_KEYS:
        _secret_value = st.secrets.get(_secret_key)
        if _secret_value is not None:
            os.environ[_secret_key] = str(_secret_value)
except Exception:
    # Local development may not have Streamlit secrets configured.
    # In that case, existing environment variables / .env remain in use.
    pass

from support_agent import SupportTicketAgent, ValidationError
from support_agent.config import display_tz
from support_agent.database import STATUS_DUPLICATE, STATUS_IN_PROGRESS, STATUS_PENDING, STATUS_RESOLVED
from support_agent.demo import DEMO_TICKETS, run_demo
from support_agent.ingest import VALID_TIERS, parse_raw_email
from support_agent.email_inbox import imap_configured, sync_inbox
from support_agent.sla import parse_iso, sla_status
from support_agent.nexus import NexusStore, risk_assessment, frustration_index, generate_synthetic

NEXUS_RELEASE = "2.5.6"
MODULE_COUNT = 13
st.set_page_config(page_title="NEXUS AI | Support Intelligence", page_icon="◈", layout="wide")

PRIORITY_COLORS = {"P1": "#D92D20", "P2": "#F79009", "P3": "#EAB308", "P4": "#12B76A"}
SENTIMENT_COLORS = {"Negative": "#D92D20", "Neutral": "#98A2B3", "Positive": "#12B76A"}
SLA_COLORS = {"breached": "#D92D20", "at_risk": "#F79009", "on_track": "#12B76A", "met": "#12B76A",
              "met_late": "#F79009", "linked": "#98A2B3", "n/a": "#98A2B3"}
STRETCH = {"width": "stretch"}  # Streamlit >= 1.50

st.markdown(
    """
<style>
:root {
 --nx-bg:#070918; --nx-panel:#10142A; --nx-panel2:#171B38; --nx-line:rgba(157,151,255,.18);
 --nx-muted:#9298B9; --nx-text:#F2F3FF; --nx-cyan:#36E5F5; --nx-violet:#9368FF;
 --nx-purple:#6D45F5; --nx-pink:#D66BFF; --nx-danger:#FF647C; --nx-amber:#FFC46B;
}
html,body,[data-testid="stAppViewContainer"],[data-testid="stHeader"] {
 background:var(--nx-bg)!important;color:var(--nx-text)!important;
}
[data-testid="stAppViewContainer"] {
 background:
 radial-gradient(ellipse at 82% 7%,rgba(104,68,255,.18),transparent 31%),
 radial-gradient(ellipse at 5% 42%,rgba(39,193,239,.10),transparent 29%),
 linear-gradient(135deg,#070918 0%,#090D20 52%,#0B0B20 100%)!important;
}
/* Keep the first dashboard row below Streamlit's fixed toolbar/header.
   The previous compact top padding could place the console topline behind it. */
.block-container{padding-top:3.75rem!important;padding-bottom:3rem;max-width:1560px}
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"]{padding-top:3.75rem!important}
[data-testid="stSidebar"]{
 background:linear-gradient(180deg,#0B1024 0%,#090D1D 100%)!important;
 border-right:1px solid rgba(144,126,255,.20);
}
[data-testid="stSidebar"]>div:first-child{padding-top:1.75rem!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#A9B0D0}
[data-testid="stSidebar"] [data-testid="stRadio"] label{
 padding:9px 12px;border-radius:11px;color:#AEB5D5;font-size:.9rem;
 border:1px solid transparent;transition:all .2s ease;
}
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover{
 background:rgba(126,95,255,.12);color:#fff;border-color:rgba(154,123,255,.2)
}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked){
 background:linear-gradient(100deg,rgba(104,77,255,.27),rgba(40,207,239,.07));
 border:1px solid rgba(143,111,255,.40);color:#fff;
 box-shadow:inset 3px 0 0 #8D6BFF,0 5px 22px rgba(65,49,180,.12)
}
h1,h2,h3,h4{color:#F5F4FF!important;letter-spacing:-.035em}
p,li,label,span{color:inherit}
[data-testid="stMetric"]{
 background:linear-gradient(145deg,rgba(27,33,67,.96),rgba(15,21,43,.98))!important;
 border:1px solid rgba(147,119,255,.22)!important;border-radius:17px!important;
 padding:17px 18px!important;box-shadow:0 12px 32px rgba(0,0,0,.2),inset 0 1px rgba(255,255,255,.035)
}
[data-testid="stMetricLabel"] p{color:#A4A9CB!important;font-size:.68rem;font-weight:750;text-transform:uppercase;letter-spacing:.13em}
[data-testid="stMetricValue"]{color:#F7F6FF!important;font-weight:780}
[data-testid="stMetricDelta"]{font-size:.76rem}
.stButton>button,.stFormSubmitButton>button{
 border-radius:11px!important;border:1px solid rgba(126,103,255,.52)!important;
 background:linear-gradient(115deg,#6744E8,#4933B8 55%,#245C9A)!important;
 color:#fff!important;font-weight:700!important;min-height:2.65rem;
 box-shadow:0 7px 22px rgba(89,61,222,.22);transition:all .18s ease
}
.stButton>button:hover,.stFormSubmitButton>button:hover{filter:brightness(1.15);transform:translateY(-2px);box-shadow:0 10px 28px rgba(101,74,245,.32)}
.stTextInput input,.stTextArea textarea,.stSelectbox [data-baseweb="select"],.stMultiSelect [data-baseweb="select"],[data-testid="stDateInput"] input{
 background:#0C1228!important;color:#F2F3FF!important;border-color:rgba(143,126,255,.24)!important;border-radius:10px!important
}
[data-baseweb="tab-list"]{gap:7px;border-bottom:1px solid var(--nx-line)}
[data-baseweb="tab"]{background:#111630;border-radius:10px 10px 0 0;color:#B6B9D4}
[data-baseweb="tab"][aria-selected="true"]{color:#7DEEFF!important;border-bottom:2px solid #8E6AFF}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid var(--nx-line);border-radius:13px;overflow:hidden}
[data-testid="stExpander"]{background:#10162E;border:1px solid var(--nx-line);border-radius:13px}
[data-testid="stAlert"]{border-radius:12px}
hr{border-color:var(--nx-line)!important}
.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:.72rem;font-weight:750;color:#fff;margin:3px 5px 3px 0;letter-spacing:.02em}
.badge.light{color:#D4D7F2;background:#202548;border:1px solid rgba(153,139,255,.20)}
.hero{
 position:relative;overflow:hidden;
 background:linear-gradient(112deg,rgba(18,27,61,.98),rgba(22,22,58,.95) 55%,rgba(48,29,94,.92));
 border:1px solid rgba(147,117,255,.34);border-radius:22px;padding:25px 28px 23px;margin:0 0 20px;
 box-shadow:0 20px 60px rgba(0,0,0,.26),inset 0 1px rgba(255,255,255,.06)
}
.hero:before{content:"";position:absolute;right:8%;top:-150px;width:280px;height:280px;border:1px solid rgba(69,223,255,.22);border-radius:50%;box-shadow:0 0 0 28px rgba(69,223,255,.025),0 0 0 58px rgba(142,103,255,.035),0 0 80px rgba(123,83,255,.16)}
.hero:after{content:"";position:absolute;right:16%;bottom:-100px;width:190px;height:190px;border-radius:50%;background:rgba(119,76,255,.16);filter:blur(50px)}
.hero .eyebrow{color:#67E9F6;font-size:.67rem;letter-spacing:.2em;font-weight:850;text-transform:uppercase;margin-bottom:8px}
.hero h1{color:#FAF9FF;margin:0;font-size:2rem;font-weight:820;letter-spacing:-.05em}
.hero p{color:#B8C1E0;margin:7px 0 0;font-size:.94rem;max-width:760px}
.hero .hero-meta{margin-top:15px;color:#A4AED0;font-size:.69rem;letter-spacing:.09em;text-transform:uppercase}
.section-kicker{color:#70E7F3;font-size:.67rem;font-weight:850;letter-spacing:.17em;text-transform:uppercase;margin:20px 0 7px}
.panel{background:linear-gradient(150deg,rgba(25,31,65,.96),rgba(14,21,44,.98));border:1px solid rgba(145,124,255,.20);border-radius:16px;padding:17px 19px;margin-bottom:12px;box-shadow:0 10px 28px rgba(0,0,0,.12)}
.panel-title{color:#F0F0FF;font-weight:760;font-size:1rem;margin-bottom:4px}
.panel-sub{color:#A1A9CA;font-size:.78rem}
.empty-state{background:linear-gradient(120deg,rgba(23,35,76,.96),rgba(38,27,78,.92));border:1px dashed rgba(112,213,255,.38);border-radius:19px;padding:29px;margin:14px 0;box-shadow:0 16px 45px rgba(34,22,104,.16)}
.empty-state .signal{color:#6DEAF5;font-size:.68rem;font-weight:850;letter-spacing:.2em;text-transform:uppercase}
.empty-state h2{margin:8px 0 4px;font-size:1.5rem}
.empty-state p{color:#C0C8E4;margin:0}
.card{border:1px solid rgba(147,119,255,.22);border-radius:15px;padding:16px 18px;margin-bottom:12px;background:linear-gradient(145deg,#1A2045,#11182F);color:#F0F1FF}
.ack{white-space:pre-wrap;background:#0C1228;border:1px dashed #625A9A;border-radius:10px;padding:12px 16px;font-size:.92rem;color:#E0E4FF}
[data-testid="stCaptionContainer"]{color:#9FA8CB!important}
[data-testid="stAltairChart"]{background:linear-gradient(145deg,#131A38,#0E152C);border:1px solid rgba(147,119,255,.2);border-radius:15px;padding:8px}
.workflow-shell{border:1px solid rgba(144,117,255,.25);border-radius:18px;padding:16px 16px 12px;background:radial-gradient(ellipse at 50% 50%,rgba(99,67,222,.16),transparent 65%),linear-gradient(145deg,#141A3A,#0D142B);box-shadow:0 14px 40px rgba(0,0,0,.18);margin-bottom:12px}
.workflow-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.workflow-title{font-size:.94rem;font-weight:780;color:#F1F0FF}
.workflow-sub{font-size:.7rem;color:#9DA7CA;margin-top:3px}
.workflow-live{font-size:.68rem;color:#76EBCB;border:1px solid rgba(91,232,191,.25);padding:5px 9px;border-radius:20px;background:rgba(43,190,151,.08)}
.workflow-track{display:grid;grid-template-columns:repeat(5,1fr);gap:9px;align-items:center}
.workflow-node{position:relative;text-align:center;padding:13px 5px 11px;border:1px solid rgba(147,122,255,.30);border-radius:13px;background:linear-gradient(160deg,rgba(48,43,105,.82),rgba(17,28,57,.92));box-shadow:0 0 20px rgba(112,81,255,.10)}
.workflow-node .node-icon{font-size:1.15rem;color:#A9A0FF;text-shadow:0 0 16px rgba(149,110,255,.8)}
.workflow-node b{display:block;color:#F3F2FF;font-size:.72rem;margin-top:5px}
.workflow-node small{color:#9DA8CA;font-size:.61rem}
.workflow-node.active{border-color:rgba(65,224,246,.55);box-shadow:0 0 22px rgba(51,211,239,.16),inset 0 0 18px rgba(51,211,239,.06)}
.workflow-node.active .node-icon{color:#63EAF5;text-shadow:0 0 18px rgba(63,224,245,.8)}
.workflow-caption{color:#98A5C9;font-size:.68rem;margin-top:10px}
@media(max-width:800px){.workflow-track{grid-template-columns:repeat(2,1fr)}.hero h1{font-size:1.55rem}.block-container{padding-left:1rem;padding-right:1rem}}

/* NEXUS command-console refinements */
[data-testid="stAppViewContainer"]{background-color:#070B1A!important}
[data-testid="stSidebar"]{min-width:245px!important}
[data-testid="stSidebar"] [data-testid="stRadio"] label{font-weight:650;letter-spacing:.01em}
[data-testid="stMetric"]{min-height:112px;display:flex;flex-direction:column;justify-content:center}
[data-testid="stMetricValue"]{font-size:1.8rem!important;letter-spacing:-.04em}
[data-testid="stMetricDelta"] svg{display:none}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:rgba(108,131,190,.2)!important}
.console-topline{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:4px 2px 14px;color:#91A1C7;font-size:.72rem;letter-spacing:.13em;text-transform:uppercase}
.console-status{display:inline-flex;align-items:center;gap:7px;color:#72E6C2;background:rgba(48,205,157,.08);border:1px solid rgba(89,227,184,.22);padding:6px 10px;border-radius:999px;letter-spacing:.06em}
.console-dot{width:7px;height:7px;border-radius:50%;background:#50DDB5;box-shadow:0 0 12px #50DDB5;display:inline-block}
.metric-note{color:#98A8CB;font-size:.7rem;margin-top:-6px}
.risk-pill{display:inline-block;padding:5px 10px;border-radius:999px;font-size:.72rem;font-weight:800;border:1px solid rgba(255,255,255,.12)}
.risk-low{color:#69E0B5;background:rgba(49,190,143,.12)}
.risk-mid{color:#F6C66B;background:rgba(246,198,107,.12)}
.risk-high{color:#FF8C7D;background:rgba(255,104,93,.13)}
.route-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:10px 0}
.route-step{border:1px solid rgba(111,141,210,.22);background:linear-gradient(155deg,#182442,#10182D);border-radius:12px;padding:13px 9px;text-align:center}
.route-step strong{display:block;color:#F1F5FF;font-size:.75rem;margin-top:5px}
.route-step span{font-size:.65rem;color:#9DAECC}
.route-step i{font-style:normal;color:#48D9E8;font-size:1.1rem}
.mini-label{font-size:.65rem;letter-spacing:.16em;text-transform:uppercase;color:#56D8E8;font-weight:850}
@media(max-width:800px){.route-grid{grid-template-columns:repeat(2,1fr)}[data-testid="stMetricValue"]{font-size:1.4rem!important}}

/* Navigation release marker and scroll-safe module rail */
.nx-release{display:inline-flex;align-items:center;gap:6px;padding:5px 9px;border-radius:999px;
 background:rgba(61,218,190,.08);border:1px solid rgba(93,226,193,.22);color:#73E8C7;
 font-size:.62rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;margin-top:9px}
.nx-navhint{color:#7484A9;font-size:.61rem;letter-spacing:.14em;text-transform:uppercase;font-weight:800;margin:4px 0 8px}
[data-testid="stSidebar"] [data-testid="stRadio"]{max-height:58vh;overflow-y:auto;padding-right:5px}
[data-testid="stSidebar"] [data-testid="stRadio"]>div{gap:3px}
[data-testid="stSidebar"] [data-testid="stRadio"] label{min-height:35px}
footer{visibility:hidden}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_resource
def get_agent() -> SupportTicketAgent:
    return SupportTicketAgent(db_path=os.environ.get("TICKETS_DB_PATH"))


agent = get_agent()
TZ = display_tz(agent.cfg)
store = NexusStore(agent.db.path)


# ----------------------------------------------------------------- helpers ---
def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def badge(text: str, color: str | None = None, light: bool = False) -> str:
    if light or color is None:
        return f'<span class="badge light">{esc(text)}</span>'
    return f'<span class="badge" style="background:{color}">{esc(text)}</span>'


def fmt_dt(value: str | None) -> str:
    dt = parse_iso(value)
    return dt.astimezone(TZ).strftime("%d %b %Y, %H:%M") if dt else "-"


def tickets_df(tickets: list[dict]) -> pd.DataFrame:
    now = datetime.now(timezone.utc)
    rows = []
    metadata = store.metadata()
    reviews = store.latest_reviews()
    overrides = {}
    for review in reviews:
        if review.get("action") == "override" and review.get("ticket_id") not in overrides:
            overrides[review["ticket_id"]] = review
    for t in tickets:
        sla = sla_status(t, now)
        override = overrides.get(t["ticket_id"])
        meta = metadata.get(t["ticket_id"], {})
        rows.append({
            "Ticket ID": t["ticket_id"], "Received": fmt_dt(t["created_at"]),
            "Customer": t["customer_name"] or "(not provided)", "Email": t["customer_email"] or "(not provided)",
            "Tier": t["customer_tier"], "Channel": t["channel"],
            "Priority": t["final_priority"], "Original": t["original_priority"],
            "VIP ↑": "▲" if t["vip_elevated"] else "", "Category": t["category"], "Department": t["department"],
            "Sentiment": t["sentiment_label"], "Status": t["status"], "SLA": sla["label"], "SLA state": sla["state"],
            "Duplicate": f"↳ {t['duplicate_of']}" if t["duplicate_of"] else (f"related {t['related_to']}" if t["related_to"] else ""),
            "Review": "⚑" if t["needs_review"] else "",
            "Human override": (f"{override.get('override_priority') or t['final_priority']} · {override.get('override_department') or t['department']}" if override else "—"),
            "Data source": "Synthetic demo" if meta.get("is_synthetic") else "Existing / unlabelled",
            "Message": t["message"],
        })
    return pd.DataFrame(rows)


def render_ticket(t: dict, show_ack: bool = True) -> None:
    sla = sla_status(t)
    parts = [
        badge(f"{t['final_priority']}", PRIORITY_COLORS[t["final_priority"]]),
        badge(t["category"], light=True), badge(t["department"], light=True),
        badge(f"{t['sentiment_label']} ({t['sentiment_score']:+.2f})", SENTIMENT_COLORS.get(t["sentiment_label"])),
        badge(f"Urgency: {t['urgency']}", light=True),
    ]
    if t["vip_elevated"]:
        parts.append(badge(f"VIP ▲ {t['original_priority']}→{t['final_priority']}", "#7A5AF8"))
    if t["duplicate_of"]:
        parts.append(badge("DUPLICATE", "#667085"))
    if t["needs_review"]:
        parts.append(badge("⚑ HUMAN REVIEW", "#B54708"))
    st.markdown(
        f'<div class="card"><b>{esc(t["ticket_id"])}</b> &nbsp;·&nbsp; {esc(t["customer_name"] or "(name not provided)")} '
        f'&lt;{esc(t["customer_email"] or "no email")}&gt; &nbsp;·&nbsp; {esc(t["customer_tier"])} &nbsp;·&nbsp; '
        f'{esc(t["channel"])} &nbsp;·&nbsp; {esc(fmt_dt(t["created_at"]))}<br><br>{"".join(parts)}</div>',
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Original → Final", f"{t['original_priority']} → {t['final_priority']}")
    c2.metric("First-response SLA", f"{t['sla_minutes']} min" if t["sla_minutes"] else "-")
    c3.metric("SLA status", sla["label"])
    c4.metric("Decision certainty", t["decision_certainty"] or "-")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Why this priority**")
        for line in t["priority_explanation"]:
            st.markdown(f"- {line}")
        st.markdown(f"**Department:** {t['department']} - {t['department_reason']}")
        if t["review_reasons"]:
            st.warning("**Flagged for human review**\n\n" + "\n".join(f"- {r}" for r in t["review_reasons"]))
        if t["data_notes"]:
            st.caption("Data notes: " + "; ".join(t["data_notes"]))
    with right:
        st.markdown("**Sentiment**")
        st.caption(
            f"Engine: {t['sentiment_method']}. Score is a lexicon intensity in [-1, +1]. "
            "Confidence: not available - this model does not provide a calibrated one, so none is shown."
        )
        if t["duplicate_info"]:
            st.markdown("**Duplicate detection**")
            for d in t["duplicate_info"]:
                action = "linked as duplicate" if d.get("suppressed") else "similar but more severe → kept separate"
                st.caption(
                    f"Original {d['original']} · similarity {d['similarity']} · "
                    f"{'cross-channel' if d['cross_channel'] else 'same channel'} · {d['minutes_apart']} min apart · {action}"
                )
        else:
            st.caption("Duplicate check: no similar ticket from this email in the last hour.")
        if t["signals"]:
            with st.expander("Detected signals"):
                for s in t["signals"]:
                    q = f" [{', '.join(s['qualifiers'])}]" if s["qualifiers"] else ""
                    st.markdown(f"- **{s['label']}** · “{s['evidence']}” · P{s['priority']}{q}")
    st.markdown("**Customer message**")
    st.text(t["message"])
    if show_ack:
        # The agent updates ack_status in SQLite after attempting SMTP delivery.
        # Read that persisted status instead of showing a hardcoded simulated badge.
        ack_status = str(t.get("ack_status") or "").strip()
        normalized_status = ack_status.lower()

        if normalized_status in {"sent by smtp", "sent", "delivered"}:
            delivery_badge = badge("SENT BY SMTP", "#12B76A")
        elif "failed" in normalized_status or "error" in normalized_status:
            delivery_badge = badge("EMAIL FAILED", "#D92D20")
        elif "mock" in normalized_status or "simulated" in normalized_status:
            delivery_badge = badge("SIMULATED - not sent", "#667085")
        else:
            delivery_badge = badge("DELIVERY STATUS UNKNOWN", "#667085")

        st.markdown(
            f"**Automated acknowledgement** &nbsp; {delivery_badge}",
            unsafe_allow_html=True,
        )
        st.markdown(f'<div class="ack">{esc(t["acknowledgement"])}</div>', unsafe_allow_html=True)


def submit(raw: dict) -> None:
    try:
        ticket = agent.process(raw)
    except ValidationError as exc:
        st.error("Ticket rejected:\n\n" + "\n".join(f"- {e}" for e in exc.errors))
        return
    except Exception as exc:  # never crash the UI
        st.error(f"Unexpected error while processing the ticket: {exc}")
        return
    if ticket.get("exact_resubmission"):
        st.info(f"This exact message was already received as **{ticket['ticket_id']}** within the last hour - no new ticket was created.")
    elif ticket["duplicate_of"]:
        st.success(f"Ticket {ticket['ticket_id']} created and linked to {ticket['duplicate_of']} as a duplicate.")
    else:
        st.success(f"Ticket {ticket['ticket_id']} created and routed.")
    render_ticket(ticket)


# ------------------------------------------------------------------- pages ---
def page_dashboard() -> None:
    tickets = agent.list_tickets()
    reviews = store.latest_reviews()
    latest_override = {}
    for r in reviews:
        if r.get("ticket_id") and r["ticket_id"] not in latest_override and r.get("action") == "override":
            latest_override[r["ticket_id"]] = r
    # Keep the original AI decision intact; apply the latest human override only in the presentation layer.
    for t in tickets:
        r = latest_override.get(t["ticket_id"])
        if r:
            if r.get("override_priority"): t["final_priority"] = r["override_priority"]
            if r.get("override_department"): t["department"] = r["override_department"]
    df = tickets_df(tickets)
    st.markdown('<div class="console-topline"><span>NEXUS AI / OPERATIONS INTELLIGENCE</span><span class="console-status"><i class="console-dot"></i> LOCAL WORKSPACE ACTIVE</span></div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hero"><div class="eyebrow">SUPPORT OPERATIONS · DECISION INTELLIGENCE</div>'
        '<h1>Command Centre</h1>'
        '<p>One operational view of customer demand, service risk and AI-assisted decisions. '
        'Move from signal to action with every decision traceable to its source ticket.</p>'
        '<div class="hero-meta">EXPLAINABLE TRIAGE &nbsp; · &nbsp; SLA AWARENESS &nbsp; · &nbsp; HUMAN CONTROL</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="workflow-shell"><div class="workflow-head"><div><div class="workflow-title">AI workflow routing map</div><div class="workflow-sub">How a customer signal moves through the existing NEXUS pipeline</div></div><div class="workflow-live">● PIPELINE MAP</div></div><div class="route-grid">'
        '<div class="route-step"><i>⌁</i><strong>Intake</strong><span>Capture signal</span></div>'
        '<div class="route-step"><i>◈</i><strong>Classify</strong><span>Priority & category</span></div>'
        '<div class="route-step"><i>◎</i><strong>Understand</strong><span>Tone & duplicates</span></div>'
        '<div class="route-step"><i>⇢</i><strong>Route</strong><span>Department & SLA</span></div>'
        '<div class="route-step"><i>✓</i><strong>Respond</strong><span>Review & acknowledgement</span></div>'
        '</div><div class="workflow-caption">Pipeline overview only; it is not a live execution trace.</div></div>', unsafe_allow_html=True)
    if df.empty:
        st.markdown('<div class="empty-state"><div class="signal">Awaiting first signal</div><h2>Your operations console is ready.</h2><p>No tickets are stored yet. Run the guided demo or create a ticket to activate the intelligence views.</p></div>', unsafe_allow_html=True)
        a,b,c=st.columns([1,1,1.4])
        with a:
            st.markdown('<div class="panel"><div class="panel-title">01 · Guided demo</div><div class="panel-sub">Run six fictional customer cases through the actual classifier.</div></div>',unsafe_allow_html=True)
            st.button("Explore guided demo",key="empty_demo",on_click=lambda:st.session_state.update({"nav_choice":"◌ Guided Demo"}))
        with b:
            st.markdown('<div class="panel"><div class="panel-title">02 · New ticket</div><div class="panel-sub">Analyse a customer message and inspect its routing decision.</div></div>',unsafe_allow_html=True)
            st.button("Open ticket intake",key="empty_submit",on_click=lambda:st.session_state.update({"nav_choice":"✦ Ticket Intake"}))
        with c:
            st.markdown('<div class="panel"><div class="panel-title">Intelligence modules</div><div class="panel-sub">Decision explanations · risk scoring · duplicate links · SLA watch · human review · workload trends.</div></div>',unsafe_allow_html=True)
        return

    real = df[df["Status"] != STATUS_DUPLICATE]
    open_count = int(real["Status"].isin([STATUS_PENDING, STATUS_IN_PROGRESS]).sum())
    breached_count = int((real["SLA state"] == "breached").sum())
    risk_rows = [(t, risk_assessment(t, tickets)) for t in tickets if not t.get("duplicate_of")]
    critical_risk = sum(1 for _,r in risk_rows if r["band"] in ("Critical","Elevated"))
    review_count = sum(1 for t in tickets if t.get("needs_review") and t.get("status") != STATUS_RESOLVED)
    duplicate_count = sum(1 for t in tickets if t.get("duplicate_of"))
    synthetic_count = sum(1 for m in store.metadata().values() if m.get("is_synthetic"))

    st.markdown('<div class="section-kicker">Operational pulse</div>', unsafe_allow_html=True)
    k=st.columns(5)
    k[0].metric("Total signals",len(df),help="Includes linked duplicate records")
    k[1].metric("Critical cases · P1",int((real["Priority"]=="P1").sum()))
    k[2].metric("Open queue",open_count)
    k[3].metric("SLA breached",breached_count)
    k[4].metric("Risk watch",critical_risk)
    st.markdown(f'<div class="metric-note">{len(real)} unique tickets · {duplicate_count} linked duplicates · {review_count} AI review flags · {synthetic_count} labelled synthetic records</div>',unsafe_allow_html=True)

    st.markdown('<div class="section-kicker">Signal distribution</div>',unsafe_allow_html=True)
    c1,c2,c3=st.columns([1,1,1])
    with c1:
        st.markdown('<div class="panel-title">Priority landscape</div><div class="panel-sub">Unique tickets by assigned priority</div>',unsafe_allow_html=True)
        pdata=real["Priority"].value_counts().reindex(["P1","P2","P3","P4"],fill_value=0).rename_axis("Priority").reset_index(name="Tickets")
        chart=alt.Chart(pdata).mark_bar(cornerRadiusTopLeft=6,cornerRadiusTopRight=6,size=34).encode(x=alt.X("Priority:N",sort=["P1","P2","P3","P4"],axis=alt.Axis(labelAngle=0,title=None,labelColor="#AAB9CC",domainColor="#34445B")),y=alt.Y("Tickets:Q",axis=alt.Axis(tickMinStep=1,title=None,labelColor="#AAB9CC",gridColor="#26364B")),color=alt.Color("Priority:N",scale=alt.Scale(domain=["P1","P2","P3","P4"],range=["#FF647C","#FFB86B","#E6C76B","#55D7B0"]),legend=None),tooltip=["Priority","Tickets"])
        st.altair_chart(chart.properties(height=220,background="#101827").configure_view(strokeOpacity=0),**STRETCH)
    with c2:
        st.markdown('<div class="panel-title">Customer tone</div><div class="panel-sub">Sentiment distribution across unique tickets</div>',unsafe_allow_html=True)
        sdata=real["Sentiment"].value_counts().rename_axis("Sentiment").reset_index(name="Tickets")
        chart=alt.Chart(sdata).mark_arc(innerRadius=58,outerRadius=88,stroke="#101827",strokeWidth=3).encode(theta=alt.Theta("Tickets:Q"),color=alt.Color("Sentiment:N",scale=alt.Scale(domain=["Negative","Neutral","Positive"],range=["#FF718B","#8796B9","#55D7B0"]),legend=alt.Legend(labelColor="#C5D2E3",titleColor="#C5D2E3")),tooltip=["Sentiment","Tickets"])
        st.altair_chart(chart.properties(height=220,background="#101827").configure_view(strokeOpacity=0),**STRETCH)
    with c3:
        st.markdown('<div class="panel-title">Department load</div><div class="panel-sub">Incoming demand by destination team</div>',unsafe_allow_html=True)
        ddata=real["Department"].value_counts().rename_axis("Department").reset_index(name="Tickets")
        chart=alt.Chart(ddata).mark_bar(color="#8E6AFF",cornerRadiusTopRight=6,cornerRadiusBottomRight=6,size=18).encode(y=alt.Y("Department:N",sort="-x",title=None,axis=alt.Axis(labelColor="#C5D2E3",domainColor="#34445B")),x=alt.X("Tickets:Q",axis=alt.Axis(tickMinStep=1,title=None,labelColor="#AAB9CC",gridColor="#26364B")),tooltip=["Department","Tickets"])
        st.altair_chart(chart.properties(height=220,background="#101827").configure_view(strokeOpacity=0),**STRETCH)

    left,right=st.columns([1.05,1])
    with left:
        st.markdown('<div class="section-kicker">Human attention queue</div>',unsafe_allow_html=True)
        review_df=df[(df["Review"]=="⚑")&(df["Status"]!=STATUS_RESOLVED)]
        if review_df.empty:
            st.markdown('<div class="panel"><div class="panel-title">No pending review flags</div><div class="panel-sub">Uncertain or sensitive cases will appear here for reviewer attention.</div></div>',unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="panel"><div class="panel-title">{len(review_df)} cases need inspection</div><div class="panel-sub">Review flags are advisory; inspect evidence before taking action.</div></div>',unsafe_allow_html=True)
            st.dataframe(review_df[["Ticket ID","Priority","Category","Customer","Message"]].head(6),hide_index=True,**STRETCH)
    with right:
        st.markdown('<div class="section-kicker">Service commitments</div>',unsafe_allow_html=True)
        service=real[real["Status"].isin([STATUS_PENDING,STATUS_IN_PROGRESS])][["Ticket ID","Priority","Department","Status","SLA","SLA state","Customer"]]
        if service.empty:
            st.markdown('<div class="panel"><div class="panel-title">Queue clear</div><div class="panel-sub">No pending or in-progress tickets are currently open.</div></div>',unsafe_allow_html=True)
        else:
            order={"breached":0,"at_risk":1,"on_track":2}
            service=service.sort_values("SLA state",key=lambda x:x.map(order))
            st.dataframe(service.head(7).style.map(lambda v:f"color:{SLA_COLORS.get(v,'#C5D2E3')};font-weight:700",subset=["SLA state"]),hide_index=True,**STRETCH)

    st.markdown('<div class="section-kicker">Latest activity</div>',unsafe_allow_html=True)
    st.dataframe(df[["Ticket ID","Received","Customer","Tier","Channel","Priority","Category","Department","Sentiment","Status","SLA","Review","Human override","Data source"]].head(12),hide_index=True,**STRETCH)


def page_submit() -> None:
    st.markdown("## Ticket Intake")
    st.caption("Tickets are analysed and routed instantly. When SMTP is configured, customer acknowledgement emails are sent and delivery outcomes are recorded in the outbox.")
    tab_form, tab_email, tab_api = st.tabs(["🌐 Web form", "✉️ Email intake", "🔌 REST API"])

    with tab_form:
        custom_ts = st.checkbox("Set a custom ticket timestamp (useful for testing the 1-hour duplicate window)")
        with st.form("web_form"):
            c1, c2 = st.columns(2)
            name = c1.text_input("Customer name")
            email = c2.text_input("Customer email")
            c3, c4 = st.columns(2)
            tier = c3.selectbox("Customer tier", VALID_TIERS)
            channel = c4.selectbox("Channel", ["Web Form", "Email"])
            ts_value = None
            if custom_ts:
                d, t = st.columns(2)
                date = d.date_input("Date (IST)", value=datetime.now(TZ).date())
                time_ = t.time_input("Time (IST)", value=datetime.now(TZ).time().replace(second=0, microsecond=0))
                ts_value = datetime.combine(date, time_, tzinfo=TZ)
            message = st.text_area("Customer message", height=140, placeholder="Describe the problem…")
            go = st.form_submit_button("Analyse & route ticket", type="primary")
        if go:
            submit({"customer_name": name, "customer_email": email, "customer_tier": tier, "channel": channel,
                    "message": message, "timestamp": ts_value})

    with tab_email:
        st.markdown("### Gmail inbox sync")
        st.caption("Fetch unseen messages from the configured Gmail/IMAP inbox and send them through the same NEXUS classification, duplicate-check and acknowledgement pipeline.")
        if imap_configured():
            sync_col, info_col = st.columns([1, 2])
            with sync_col:
                max_messages = st.number_input("Maximum emails per sync", min_value=1, max_value=100, value=20, step=1, key="imap_max_messages")
                run_sync = st.button("↻ Sync Gmail Inbox", type="primary", key="sync_gmail_inbox")
            with info_col:
                st.success("IMAP is enabled and configured. Only unseen emails are fetched.")
                st.caption("Successfully processed messages are marked as read. Failed messages remain unread for a later retry. Previously processed Message-IDs are skipped.")
            if run_sync:
                try:
                    with st.spinner("Connecting to the support inbox and processing unseen emails…"):
                        sync_result = sync_inbox(agent, max_messages=int(max_messages))
                    st.markdown("#### Inbox sync results")
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Fetched", sync_result.get("fetched", 0))
                    m2.metric("New tickets", sync_result.get("ingested", 0))
                    m3.metric("Skipped", sync_result.get("skipped", 0))
                    m4.metric("Failed", sync_result.get("failed", 0))
                    synced_tickets = sync_result.get("tickets", [])
                    if synced_tickets:
                        st.markdown("**Tickets created from inbox emails**")
                        for item in synced_tickets:
                            ticket_id = item.get("ticket_id")
                            st.write(f"- `{ticket_id}`" + (" · exact resubmission detected" if item.get("exact_resubmission") else ""))
                    if sync_result.get("failed", 0):
                        st.warning("Some emails could not be processed. They remain unread so you can retry after fixing the issue.")
                        for error in sync_result.get("errors", []):
                            st.caption(f"Sync error: {error}")
                    elif sync_result.get("ingested", 0) or sync_result.get("skipped", 0):
                        st.success("Inbox sync completed.")
                    else:
                        st.info("No unseen emails were found in the configured inbox.")
                except Exception as exc:
                    st.error(f"Gmail inbox sync failed: {type(exc).__name__}: {str(exc)[:180]}")
        else:
            st.warning("Gmail inbox sync is not configured. Add ENABLE_EMAIL_INGESTION=true and the IMAP_HOST, IMAP_PORT, IMAP_USER, IMAP_PASSWORD secrets in Streamlit Cloud → Settings → Secrets. Do not paste passwords into this page or chat.")

        st.divider()
        st.markdown("### Manual email intake")
        st.caption("Use this only when you want to paste an email manually. It does not fetch messages from Gmail.")
        sample = (
            "From: Asha Verma <asha.verma@example.com>\n"
            "Subject: Charged twice for my annual plan\n"
            f"Date: {datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}\n\n"
            "Hello,\n\nI was billed twice for my annual plan on the same day (order #90210). "
            "Please look into this and refund the duplicate charge.\n\nRegards,\nAsha"
        )
        raw_email = st.text_area("Paste a raw email (headers + body)", value=sample, height=240, key="raw_email")
        tier_e = st.selectbox("Customer tier (normally a CRM lookup)", VALID_TIERS, key="tier_email")
        if st.button("Ingest email", type="primary"):
            parsed = parse_raw_email(raw_email)
            st.caption(f"Parsed → name: {parsed['customer_name']} · email: {parsed['customer_email']} · "
                       f"date: {parsed['timestamp'] or 'none (ingestion time used)'}")
            submit({**parsed, "customer_tier": tier_e})

    with tab_api:
        st.markdown("The same agent is exposed over REST (optional, run locally):")
        st.code("pip install -r requirements-dev.txt\nuvicorn api:app --port 8000", language="bash")
        st.code(
            'curl -X POST http://localhost:8000/tickets -H "Content-Type: application/json" -d \'{\n'
            '  "customer_name": "Asha Verma", "customer_email": "asha@example.com",\n'
            '  "customer_tier": "Enterprise", "channel": "Email",\n'
            '  "message": "I was charged twice for order #123."\n}\'',
            language="bash",
        )
        st.caption("Endpoints: POST /tickets · POST /ingest/email · POST /ingest/email/inbox/sync (optional IMAP) · GET /acknowledgements · GET /health · interactive docs at /docs")


def page_explorer() -> None:
    st.markdown("## Ticket Registry")
    tickets = agent.list_tickets()
    if not tickets:
        st.info("No tickets yet.")
        return
    df = tickets_df(tickets)
    f1, f2, f3, f4 = st.columns(4)
    q = f1.text_input("Search (ID, name, email, message)")
    prios = f2.multiselect("Priority", ["P1", "P2", "P3", "P4"])
    depts = f3.multiselect("Department", sorted(df["Department"].unique()))
    statuses = f4.multiselect("Status", sorted(df["Status"].unique()))
    g1, g2, g3, g4 = st.columns(4)
    sents = g1.multiselect("Sentiment", ["Negative", "Neutral", "Positive"])
    vip_only = g2.checkbox("VIP / Enterprise only")
    review_only = g3.checkbox("Needs human review")
    dup_only = g4.checkbox("Duplicates only")

    m = pd.Series(True, index=df.index)
    if q:
        ql = q.lower()
        m &= df[["Ticket ID", "Customer", "Email", "Message"]].apply(lambda c: c.str.lower().str.contains(ql, regex=False)).any(axis=1)
    if prios: m &= df["Priority"].isin(prios)
    if depts: m &= df["Department"].isin(depts)
    if statuses: m &= df["Status"].isin(statuses)
    if sents: m &= df["Sentiment"].isin(sents)
    if vip_only: m &= df["Tier"].isin(agent.vip_tiers)
    if review_only: m &= df["Review"] == "⚑"
    if dup_only: m &= df["Duplicate"] != ""
    view = df[m]
    st.caption(f"{len(view)} of {len(df)} tickets")
    st.dataframe(
        view[["Ticket ID", "Received", "Customer", "Tier", "Channel", "Priority", "Original", "VIP ↑", "Category",
              "Department", "Sentiment", "Status", "SLA", "Duplicate", "Review"]],
        hide_index=True, **STRETCH,
    )
    if view.empty:
        return
    st.markdown("### Ticket details")
    chosen = st.selectbox("Select a ticket", view["Ticket ID"].tolist())
    ticket = agent.get_ticket(chosen)
    if ticket:
        render_ticket(ticket)
        prior_override = next((r for r in store.latest_reviews() if r.get("ticket_id") == chosen and r.get("action") == "override"), None)
        if prior_override:
            st.info(f"Human override recorded by {prior_override['reviewer']}: priority {prior_override.get('override_priority') or 'unchanged'} · department {prior_override.get('override_department') or 'unchanged'}. Original AI record remains preserved.")
        st.markdown("**Queue actions** · local helpdesk simulation")
        a1, a2, a3, _ = st.columns([1, 1, 1, 3])
        for col, label, status in ((a1, "Mark pending", STATUS_PENDING), (a2, "Start / first response", STATUS_IN_PROGRESS),
                                    (a3, "Resolve", STATUS_RESOLVED)):
            if col.button(label, key=f"{label}-{chosen}", disabled=ticket["status"] == status or bool(ticket["duplicate_of"])):
                agent.set_status(chosen, status)
                st.rerun()
        if ticket["duplicate_of"]:
            st.caption(f"Linked duplicate - work happens on {ticket['duplicate_of']}.")


def page_demo() -> None:
    st.markdown("## Guided Demo")
    st.caption("Six fictional tickets (example.com addresses). Each is submitted exactly as a customer would, then analysed live.")
    for item in DEMO_TICKETS:
        with st.expander(f"{item['title']}  →  expected: {item['expect']}"):
            st.write(f"**Customer:** {item['ticket']['customer_name']} · {item['ticket']['customer_tier']} · {item['ticket']['channel']}")
            st.text(item["ticket"]["message"])
    c1, c2 = st.columns([1, 3])
    if c1.button("▶ Run full demo", type="primary"):
        with st.spinner("Submitting six fictional tickets through the actual pipeline…"):
            results = run_demo(agent)
            batch = "guided-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            for result in results:
                store.tag_synthetic(result["ticket_id"], batch)
            store.log("system", "guided_demo_created", None, {"batch_id": batch, "count": len(results)})
        st.session_state["demo_results"] = [r["ticket_id"] for r in results]
        st.session_state["demo_batch"] = batch
    with c2:
        st.markdown('<div class="panel"><div class="panel-title">Data safety</div><div class="panel-sub">Guided demo records are labelled as synthetic. Remove only a tagged batch from Workspace & Data; the original ticket store is never globally reset from this screen.</div></div>', unsafe_allow_html=True)
    ids = st.session_state.get("demo_results")
    if ids:
        st.success("Demo complete - open the **Dashboard** to see the queue update.")
        for item, tid in zip(DEMO_TICKETS, ids):
            t = agent.get_ticket(tid)
            if t:
                st.markdown(f"#### {item['title']}")
                st.caption(f"Expected: {item['expect']}")
                render_ticket(t)


def page_about() -> None:
    st.markdown("## System & Safety")
    st.markdown(
        f"""
**Pipeline:** ingest → validate → sentiment (`{agent.sentiment.method}`) → context-aware signal detection →
priority (P1-P4) → VIP escalation → duplicate check → SLA → acknowledgement → SQLite.

**Safety behaviour**
- *Context, not keywords:* negated ("I won't sue"), hedged ("maybe I was charged twice") and hypothetical
  ("what happens if…?") wording is never treated as a confirmed emergency. Severity is capped and the ticket is flagged ⚑ for a human.
- *Tone alone never creates a P1.*
- *Acknowledgement delivery:* acknowledgement text is always generated. SMTP sends it only when explicitly enabled and configured; otherwise it is marked simulated.
- *Inbound email:* optional Gmail/IMAP synchronisation is initiated on demand through the API; it is not a background listener.
- *No invented data:* a missing name/email stays missing and is flagged.
- *Fallback:* if the sentiment model or classifier fails, the ticket is still stored as P3 and flagged for human triage.

**Limitations:** English only; rule-based signal detection can miss unusual phrasing; the SQLite file on free
hosting is ephemeral; the queue is a mock helpdesk and does not connect to Zendesk/Freshdesk.
"""
    )
    st.caption(f"SLA targets are read from config/sla_config.json: "
               + ", ".join(f"{k} {v['first_response_minutes']} min" for k, v in agent.sla["priorities"].items()))


def _ticket_map() -> dict[str, dict]:
    return {t["ticket_id"]: t for t in agent.list_tickets()}


def _risk_frame(tickets: list[dict]) -> pd.DataFrame:
    rows=[]
    for t in tickets:
        if t.get("duplicate_of"):
            continue
        r=risk_assessment(t,tickets)
        rows.append({"Ticket ID":t["ticket_id"],"Customer":t.get("customer_name") or "Unknown", "Priority":t.get("final_priority"),
                     "Department":t.get("department"),"Risk score":r["score"],"Risk band":r["band"],"Sentiment":t.get("sentiment_label"),
                     "SLA":sla_status(t)["label"],"Review": "Required" if t.get("needs_review") else "No"})
    return pd.DataFrame(rows)


def page_decision() -> None:
    st.markdown("## Decision Intelligence")
    st.caption("Inspect the evidence behind each AI-assisted classification. The original model decision remains visible alongside any human review record.")
    tickets=agent.list_tickets()
    if not tickets:
        st.info("No tickets available. Submit a ticket or run the guided demo to explore decision explanations.")
        return
    selected=st.selectbox("Select a ticket",[t["ticket_id"] for t in tickets],key="decision_ticket")
    t=agent.get_ticket(selected)
    render_ticket(t,show_ack=False)
    c1,c2=st.columns(2)
    with c1:
        st.markdown('<div class="panel"><div class="panel-title">Priority rationale</div><div class="panel-sub">Classifier explanation and detected evidence</div></div>',unsafe_allow_html=True)
        for item in t.get("priority_explanation",[]): st.markdown(f"- {item}")
        if t.get("signals"):
            for sig in t["signals"]:
                st.markdown(f"**{sig.get('label','Signal')}** · {sig.get('evidence','')} · suggested P{sig.get('priority','-')}")
        else: st.caption("No explicit urgency signals were recorded.")
    with c2:
        st.markdown('<div class="panel"><div class="panel-title">Routing rationale</div><div class="panel-sub">Department selection and model certainty</div></div>',unsafe_allow_html=True)
        st.metric("Assigned department",t.get("department") or "Unassigned")
        st.write(t.get("department_reason") or "No department explanation recorded.")
        st.metric("Decision certainty",t.get("decision_certainty") or "Not supplied")
        st.caption("Certainty is the classifier's qualitative label, not a calibrated probability.")
    with st.expander("Raw decision signals and data quality"):
        st.json({"urgency":t.get("urgency"),"urgency_indicators":t.get("urgency_indicators"),"review_reasons":t.get("review_reasons"),"data_notes":t.get("data_notes"),"sentiment_method":t.get("sentiment_method")})
    reviews=[r for r in store.latest_reviews() if r.get("ticket_id")==selected]
    if reviews:
        st.markdown("### Human review history")
        st.dataframe(pd.DataFrame(reviews),hide_index=True,**STRETCH)


def page_risk() -> None:
    st.markdown("## Risk Radar")
    st.caption("A transparent operational heuristic from 0–100. This is not a probability, forecast, or statistically validated prediction.")
    tickets=agent.list_tickets(); frame=_risk_frame(tickets)
    if frame.empty:
        st.info("Risk radar activates when tickets are available."); return
    critical=int(frame["Risk band"].isin(["Critical","Elevated"]).sum())
    c=st.columns(4); c[0].metric("Cases assessed",len(frame)); c[1].metric("Critical / elevated",critical); c[2].metric("Average risk",round(frame["Risk score"].mean(),1)); c[3].metric("Review required",int((frame["Review"]=="Required").sum()))
    chart=alt.Chart(frame.sort_values("Risk score",ascending=False).head(15)).mark_bar(cornerRadiusTopRight=5,cornerRadiusBottomRight=5).encode(
        y=alt.Y("Ticket ID:N",sort="-x",title=None,axis=alt.Axis(labelColor="#C5D2E3")),x=alt.X("Risk score:Q",scale=alt.Scale(domain=[0,100]),title="Heuristic risk index",axis=alt.Axis(labelColor="#AAB9CC",gridColor="#26364B")),
        color=alt.Color("Risk band:N",scale=alt.Scale(domain=["Low","Moderate","Elevated","Critical"],range=["#55D7B0","#8EA2C9","#F6C66B","#FF718B"]),legend=None),tooltip=list(frame.columns)).properties(height=max(260,min(520,len(frame.head(15))*28)),background="#101827").configure_view(strokeOpacity=0)
    st.altair_chart(chart,**STRETCH)
    st.dataframe(frame.sort_values("Risk score",ascending=False),hide_index=True,**STRETCH)
    chosen=st.selectbox("Explain a risk score",frame["Ticket ID"].tolist(),key="risk_explain")
    ticket=agent.get_ticket(chosen); result=risk_assessment(ticket,tickets)
    st.markdown("### Contributing factors")
    for f in result["factors"]:
        a,b=st.columns([1,4]); a.metric(f["name"],f"+{f['points']}"); b.write(f["explanation"])
    st.caption(result["method"])


def page_duplicates() -> None:
    st.markdown("## Duplicate Intelligence")
    st.caption("Inspect linked duplicate relationships and similarity evidence produced by the existing duplicate detector.")
    tickets=agent.list_tickets(); duplicates=[t for t in tickets if t.get("duplicate_of")]
    c=st.columns(3); c[0].metric("Linked duplicates",len(duplicates)); c[1].metric("Unique originals",len(tickets)-len(duplicates)); c[2].metric("Tickets with similarity evidence",sum(bool(t.get("duplicate_info")) for t in tickets))
    if not duplicates:
        st.info("No duplicate tickets are currently linked.")
    for t in duplicates:
        with st.expander(f"{t['ticket_id']}  →  original {t['duplicate_of']}"):
            original=agent.get_ticket(t["duplicate_of"])
            left,right=st.columns(2)
            with left:
                st.markdown("**Incoming duplicate**"); st.write(t.get("message","")); st.caption(f"{t.get('customer_name') or 'Unknown'} · {fmt_dt(t.get('created_at'))}")
            with right:
                st.markdown("**Original ticket**"); st.write(original.get("message","") if original else "Original record not found."); st.caption(f"{original.get('ticket_id')} · {fmt_dt(original.get('created_at'))}" if original else "")
            for d in t.get("duplicate_info",[]): st.caption(f"Similarity {d.get('similarity')} · {d.get('minutes_apart')} minutes apart · {'cross-channel' if d.get('cross_channel') else 'same channel'}")
    related=[t for t in tickets if t.get("related_to") and not t.get("duplicate_of")]
    if related:
        st.markdown("### Similar but separately retained"); st.dataframe(pd.DataFrame([{"Ticket":t["ticket_id"],"Related to":t["related_to"],"Priority":t["final_priority"],"Reason":"Kept separate by severity / detector rules"} for t in related]),hide_index=True,**STRETCH)


def page_sla() -> None:
    st.markdown("## SLA Control Tower")
    st.caption("First-response SLA status calculated from the configured priority targets and ticket timestamps.")
    tickets=agent.list_tickets(); rows=[]
    for t in tickets:
        if t.get("duplicate_of"): continue
        x=sla_status(t)
        rows.append({"Ticket ID":t["ticket_id"],"Priority":t["final_priority"],"Department":t["department"],"Customer":t.get("customer_name") or "Unknown","Status":t["status"],"SLA state":x["state"],"SLA status":x["label"],"Due at":fmt_dt(t.get("sla_due_at")),"First response":fmt_dt(t.get("first_response_at"))})
    if not rows:
        st.info("No SLA records yet."); return
    frame=pd.DataFrame(rows); c=st.columns(4)
    c[0].metric("Tracked cases",len(frame)); c[1].metric("Breached",int((frame["SLA state"]=="breached").sum())); c[2].metric("At risk",int((frame["SLA state"]=="at_risk").sum())); c[3].metric("On track / met",int(frame["SLA state"].isin(["on_track","met"]).sum()))
    st.dataframe(frame.sort_values("SLA state",key=lambda x:x.map({"breached":0,"at_risk":1,"on_track":2,"met":3,"met_late":4,"n/a":5})),hide_index=True,**STRETCH)
    st.markdown("### Configured first-response targets")
    targets=agent.sla.get("priorities",{})
    cols=st.columns(4)
    for i,p in enumerate(["P1","P2","P3","P4"]):
        cols[i].metric(p,f"{targets.get(p,{}).get('first_response_minutes','—')} min")


def page_review() -> None:
    st.markdown("## Human Review Centre")
    st.caption("Record a reviewer decision without overwriting the original AI output. Overrides are stored in additive audit tables.")
    tickets=agent.list_tickets(); flagged=[t for t in tickets if t.get("needs_review")]
    st.metric("Tickets flagged by AI",len(flagged))
    if not tickets:
        st.info("No tickets are available for review."); return
    options=[t["ticket_id"] for t in flagged] or [t["ticket_id"] for t in tickets]
    chosen=st.selectbox("Ticket to review",options,key="review_ticket")
    t=agent.get_ticket(chosen); render_ticket(t,show_ack=False)
    reviewer=st.text_input("Reviewer identifier",value="support.reviewer")
    action=st.radio("Review action",["Confirm AI decision","Override priority / department","Acknowledge flag (retain AI flag)"],horizontal=True)
    priority=t.get("final_priority","P3"); department=t.get("department","")
    if action=="Override priority / department":
        a,b=st.columns(2); priority=a.selectbox("Human priority",["P1","P2","P3","P4"],index=["P1","P2","P3","P4"].index(t.get("final_priority","P3"))); department=b.text_input("Human department",value=t.get("department", "General Support"))
    reason=st.text_area("Reason (required)",placeholder="Explain the evidence supporting this review decision.")
    if st.button("Save review decision",type="primary",disabled=not reason.strip() or not reviewer.strip()):
        act={"Confirm AI decision":"confirmed","Override priority / department":"override","Acknowledge flag (retain AI flag)":"acknowledged"}[action]
        store.review(chosen,reviewer.strip(),act,reason.strip(),priority if act=="override" else None,department if act=="override" else None)
        st.success("Review decision recorded in the audit trail. Original ticket classification is preserved."); st.rerun()
    history=[r for r in store.latest_reviews() if r.get("ticket_id")==chosen]
    if history:
        st.markdown("### Audit history"); st.dataframe(pd.DataFrame(history),hide_index=True,**STRETCH)


def page_experience() -> None:
    st.markdown("## Experience & Workload Intelligence")
    st.caption("Operational indicators for repeat contacts, customer frustration signals and department distribution.")
    tickets=agent.list_tickets(); real=[t for t in tickets if not t.get("duplicate_of")]
    if not real:
        st.info("No customer experience signals yet."); return
    frustration=[]
    for t in real:
        f=frustration_index(t,tickets); frustration.append({"Ticket ID":t["ticket_id"],"Customer":t.get("customer_name") or "Unknown","Email":t.get("customer_email") or "—","Frustration index":f["score"],"Band":f["band"],"Repeat contacts":f["repeat_contacts"],"Unresolved contacts":f["unresolved_contacts"],"Department":t.get("department")})
    ff=pd.DataFrame(frustration); depts=pd.DataFrame([{"Department":k,"Tickets":v} for k,v in pd.Series([t.get("department") for t in real]).value_counts().items()])
    a,b=st.columns(2)
    with a:
        st.markdown("### Customer frustration" ); st.metric("High frustration cases",int((ff["Band"]=="High").sum())); st.metric("Watch list",int((ff["Band"]=="Watch").sum()))
        st.dataframe(ff.sort_values("Frustration index",ascending=False).head(12),hide_index=True,**STRETCH)
    with b:
        st.markdown("### Department workload")
        chart=alt.Chart(depts).mark_bar(cornerRadiusTopRight=6,color="#8E6AFF").encode(y=alt.Y("Department:N",sort="-x",title=None,axis=alt.Axis(labelColor="#C5D2E3")),x=alt.X("Tickets:Q",title="Unique tickets",axis=alt.Axis(labelColor="#AAB9CC",gridColor="#26364B")),tooltip=list(depts.columns)).properties(height=300,background="#101827").configure_view(strokeOpacity=0)
        st.altair_chart(chart,**STRETCH)
        st.caption("Workload is a ticket-count view; it does not account for staffing, effort or skill capacity.")


def page_analytics() -> None:
    st.markdown("## Analytics & Reports")
    st.caption("Historical trends are calculated from stored ticket timestamps. Synthetic records are labelled separately in Workspace & Data.")
    tickets=agent.list_tickets(); df=tickets_df(tickets)
    if df.empty:
        st.info("Analytics will appear after tickets are ingested."); return
    raw=pd.DataFrame(tickets); raw["Created"] = pd.to_datetime(raw["created_at"],utc=True,errors="coerce"); raw["Day"]=raw["Created"].dt.strftime("%d %b")
    daily=raw.groupby("Day",as_index=False).size().rename(columns={"size":"Tickets"})
    chart=alt.Chart(daily).mark_line(point=True,strokeWidth=3,color="#42D6E8").encode(x=alt.X("Day:N",title=None,axis=alt.Axis(labelColor="#AAB9CC",labelAngle=-35)),y=alt.Y("Tickets:Q",title="Tickets received",axis=alt.Axis(labelColor="#AAB9CC",gridColor="#26364B")),tooltip=list(daily.columns)).properties(height=250,background="#101827").configure_view(strokeOpacity=0)
    st.markdown("### Intake trend"); st.altair_chart(chart,**STRETCH)
    a,b,c=st.columns(3)
    a.metric("Average daily intake",round(len(raw)/max(1,raw["Day"].nunique()),1)); b.metric("Negative sentiment",int((raw["sentiment_label"]=="Negative").sum())); c.metric("Linked duplicates",sum(bool(t.get("duplicate_of")) for t in tickets))
    left,right=st.columns(2)
    with left:
        st.markdown("### Priority mix"); st.dataframe(raw["final_priority"].value_counts().rename_axis("Priority").reset_index(name="Tickets"),hide_index=True,**STRETCH)
    with right:
        st.markdown("### Department performance snapshot"); st.dataframe(raw.groupby("department").agg(Tickets=("ticket_id","count"),Negative=("sentiment_label",lambda x:int((x=="Negative").sum()))).reset_index(),hide_index=True,**STRETCH)
    csv=df.to_csv(index=False).encode("utf-8")
    st.download_button("Export ticket analytics CSV",csv,file_name="nexus_ai_ticket_analytics.csv",mime="text/csv")


def page_workspace() -> None:
    st.markdown("## Workspace & Data")
    st.caption("Manage clearly labelled synthetic demonstration batches. Real customer tickets are not included in batch removal.")
    metadata=store.metadata(); batches={}
    for item in metadata.values():
        if item.get("is_synthetic") and item.get("batch_id"):
            batches[item["batch_id"]]=batches.get(item["batch_id"],0)+1
    synthetic_total=sum(batches.values()); real_total=max(0,len(agent.list_tickets())-synthetic_total)
    a,b,c=st.columns(3); a.metric("All stored tickets",len(agent.list_tickets())); b.metric("Synthetic demo tickets",synthetic_total); c.metric("Unlabelled / real-source tickets",real_total)
    st.markdown("### Generate a demonstration workspace")
    count=st.select_slider("Synthetic ticket count",options=[30,60,90,120],value=120)
    days=st.select_slider("Historical window (days)",options=[7,14,30],value=30)
    st.warning("Synthetic records use reserved example addresses and are visibly tagged in the database sidecar. They are not real customer data or real organizational metrics.")
    if st.button("Generate synthetic workspace",type="primary",disabled=bool(batches)):
        with st.spinner(f"Processing {count} synthetic tickets through the actual NEXUS pipeline…"):
            batch,ids=generate_synthetic(agent,store,count=count,days=days)
        st.success(f"Created {len(ids)} synthetic tickets in batch {batch}."); st.rerun()
    if batches:
        st.markdown("### Existing synthetic batches")
        for batch,n in batches.items():
            x,y=st.columns([4,1]); x.write(f"**Batch {batch}** · {n} synthetic tickets")
            if y.button("Remove batch",key=f"remove_{batch}"):
                deleted=store.remove_batch(agent,batch); st.success(f"Removed {deleted} synthetic tickets. Unlabelled tickets were not touched."); st.rerun()
    st.caption("The generator is disabled while a tagged batch exists, to avoid accidentally creating multiple overlapping demo datasets. Remove the current batch to regenerate.")


def page_governance() -> None:
    st.markdown("## System & Governance")
    page_about()
    st.markdown("### NEXUS sidecar storage")
    st.write("The existing `tickets` table is preserved. Human reviews, synthetic-data labels and audit events are stored in additive `nexus_*` tables.")
    c=st.columns(3); c[0].metric("Review records",len(store.latest_reviews())); c[1].metric("Audit events",len(store.audit(10000))); c[2].metric("Synthetic labels",sum(bool(x.get("is_synthetic")) for x in store.metadata().values()))
    audit=store.audit(100)
    if audit:
        st.markdown("### Recent audit activity"); st.dataframe(pd.DataFrame(audit),hide_index=True,**STRETCH)
    else: st.caption("No audit events recorded yet.")


# -------------------------------------------------------------------- nav ---
PAGES = {
    "◈ Command Centre": page_dashboard,
    "✦ Ticket Intake": page_submit,
    "▤ Ticket Registry": page_explorer,
    "◎ Decision Intelligence": page_decision,
    "◉ Risk Radar": page_risk,
    "⧉ Duplicate Intelligence": page_duplicates,
    "◷ SLA Control Tower": page_sla,
    "⚑ Human Review Centre": page_review,
    "⌘ Experience & Workload": page_experience,
    "▥ Analytics & Reports": page_analytics,
    "▦ Workspace & Data": page_workspace,
    "◌ Guided Demo": page_demo,
    "⚙ System & Governance": page_governance,
}
with st.sidebar:
    st.markdown(
        '<div style="padding:8px 4px 14px 4px;">'
        '<div style="font-size:1.3rem;font-weight:850;letter-spacing:.14em;color:#F4FAFF;">NEXUS <span style="color:#48D9E8;">AI</span></div>'
        '<div style="font-size:.62rem;letter-spacing:.18em;color:#8296AF;margin-top:5px;">INTELLIGENT SUPPORT OPERATIONS</div>'
        f'<div class="nx-release">● Enterprise build · v{NEXUS_RELEASE}</div>'
        '<div style="height:1px;background:rgba(148,163,184,.16);margin-top:16px;"></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="nx-navhint">Workspace · 13 modules</div>', unsafe_allow_html=True)
    choice = st.radio("Navigate", list(PAGES), key="nav_choice", label_visibility="collapsed")
    st.divider()
    st.caption("INTELLIGENCE ENGINE")
    st.caption(f"`{agent.sentiment.method}`")
    st.caption(f"{len(agent.list_tickets())} tickets stored")
    st.caption("LOCAL OPERATIONS · NO EMAIL SENT")
PAGES[choice]()


