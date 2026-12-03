# NEXUS AI — Reference-led UI/UX Design

## Product direction

NEXUS AI is presented as a premium support-operations command console inspired by the supplied AetherOps reference. It adapts the visual language to customer-support intelligence rather than copying another product.

## Visual system

- Canvas: midnight navy `#070B1A`
- Surfaces: graphite/navy `#10142A`, `#171B38`
- Active signal: electric cyan `#36E5F5`
- AI / intelligence: violet `#9368FF`
- Critical: coral `#FF647C`
- Warning: amber `#F6C66B`
- Positive: teal `#55D7B0`
- Typography: high-contrast white headings, muted blue-grey secondary text, compact uppercase section labels
- Components: restrained layered panels, clear KPI hierarchy, rounded chart frames, readable tables, and limited glow effects

## Command Centre composition

1. NEXUS brand / workspace status strip.
2. Command Centre hero describing the operational purpose.
3. Five-step pipeline routing map: Intake → Classify → Understand → Route → Respond. It is explicitly labelled as an overview, not a live execution trace.
4. Operational KPI row: total signals, P1 critical cases, open queue, breached SLAs, and risk watch.
5. Three-column signal distribution: priority landscape, customer tone, and department load.
6. Two-column attention area: human review queue and service commitments.
7. Latest activity table, including human override and data-source labels.

## Navigation

- Command Centre
- Ticket Intake
- Ticket Registry
- Decision Intelligence
- Risk Radar
- Duplicate Intelligence
- SLA Control Tower
- Human Review Centre
- Experience & Workload
- Analytics & Reports
- Workspace & Data
- Guided Demo
- System & Governance

## Interaction principles

- Keep operational status visible before detailed ticket investigation.
- Every chart and risk signal is derived from stored tickets.
- Synthetic data is labelled in an additive metadata table and can be removed by batch.
- Human decisions are appended to review/audit tables; the original AI output remains intact.
- Risk Radar is clearly described as a transparent heuristic, not a calibrated probability or validated prediction.
- Workload is ticket volume only, not staff capacity or effort forecasting.
- Acknowledgement text is always generated; optional SMTP delivery is available when explicitly configured. Without SMTP configuration, delivery is marked simulated. SMS is not implemented.
- Empty states guide users to Ticket Intake or Guided Demo.

## Scope boundaries

The current product does not claim production authentication, enterprise authorization, real helpdesk connectors, external notifications, validated predictive models, or real-time distributed monitoring.
