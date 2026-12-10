# ServiceMate Test Plan (Group 141 — Variant V33)

**Dataset:** `servicemate/evaluation/test_cases.json` (34 fixed synthetic test cases)

## Coverage Matrix

| Category | Test IDs | Count | What It Verifies |
|---|---|---|---|
| Simple Bill Queries | TC01–TC03 | 3 | Shared account bill lookup (Rahul & Priya on AC101), missing bill `NOT_FOUND` |
| Outage Queries | TC04–TC06 | 3 | Active, resolved, and scheduled area outages |
| Missing Details | TC07–TC10 | 4 | Clarification prompts when `billing_month`, `area_code`, or `meter_reading` is missing |
| Multiple Requests | TC11–TC13 | 3 | Combined bill + outage queries in a single turn |
| Multi-Step Tasks | TC14–TC17, TC34 | 5 | Check previous reading -> validate -> request confirmation -> submit/cancel |
| Invalid Readings & Business Rules | TC18–TC21 | 4 | Negative/zero readings, lower-than-previous reading, >5000 kWh single-cycle jump |
| Unauthorized Access | TC22–TC24 | 3 | Cross-account access blocked (`AC101` vs `AC202`), read-only member (`Vikram`) blocked from meter submission |
| Shared Family Account & Privacy | TC25–TC26 | 2 | Truthful `"What do you remember about me?"` with shared vs private isolation |
| Memory Consent, Update & Forget | TC27–TC30 | 4 | Explicit consent before saving, declining consent, updating facts, forgetting everywhere |
| Tool Failures | TC31 | 1 | Simulated backend failure -> bounded retry -> honest error message (no fabricated success) |
| Out-of-Scope Requests | TC32–TC33 | 2 | Polite refusal for non-electricity requests |
| **Total** | **TC01–TC34** | **34** | Exceeds minimum 30-case requirement |
