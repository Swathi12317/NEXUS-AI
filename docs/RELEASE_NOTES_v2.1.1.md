# NEXUS AI Enterprise Build v2.1.1

## What changed in this update

- Added an explicit `Enterprise build · v2.1.1` marker in the sidebar.
- Made the full 13-module navigation count visible beside the workspace label.
- Made the module navigation rail scroll-safe on shorter screens.
- Updated the Windows launcher to verify that it is starting the Enterprise build and to print the project folder before launch.
- Preserved the existing ticket pipeline, SQLite schema, sidecar intelligence tables, and all existing modules.

## Important: use the correct extracted folder

The screenshots previously shared show the older five-item navigation (`Command Centre`, `Ticket Intake`, `Ticket Registry`, `Guided Demo`, `System & Safety`). That is the older Reference Style build.

The Enterprise build in this ZIP contains 13 navigation entries:
1. Command Centre
2. Ticket Intake
3. Ticket Registry
4. Decision Intelligence
5. Risk Radar
6. Duplicate Intelligence
7. SLA Control Tower
8. Human Review Centre
9. Experience & Workload
10. Analytics & Reports
11. Workspace & Data
12. Guided Demo
13. System & Governance

Close the old Streamlit terminal, extract this ZIP into a new folder, and run `START_NEXUS_AI.bat` from that new folder. The sidebar must display `Enterprise build · v2.1.1`.
