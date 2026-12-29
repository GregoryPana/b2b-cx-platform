# Mystery Shopper report insights (December 2026)

Workstream record per `docs/operations/WORK_TRACKING.md`.

## Goal and scope

Make the Lifetime and Single Visit reports more useful without overloading them: bring in the parts of the analytics page that help a reader decide what to do. The Date Range report shares the Lifetime layout (a Lifetime report with dates is the same data), so it changes too.

Out of scope: B2B and Installation reports, the analytics page, the report builder screen, schema changes.

## Steps

| Step | Contents | Status |
| ---- | -------- | ------ |
| 1 | Report payload `insights`, new layouts, escaping, tests | Open (PR from `feature/mystery-report-insights`) |

## What changed

**Lifetime (and Date Range)**, in order: headline scores; What Stands Out (three highest and three lowest 1-5 questions); Score by Category; Service Standards and Speed (Yes/No pass rates, waiting time, completion time); Performance by Location and Performance by Staff on Duty (each only with two or more entries); All Visits; a short note on how scores are worked out.

**Single visit**, in order: visit facts (now with waiting and completion time) and headline scores; comparison with all approved visits by category; Points to Follow Up (red-band answers, reviewer action points, closing comment); every answer; the same note.

**Behaviour/data changes to review**

- Single visit cards: "Total visits", "Locations covered" and a one-answer NPS are replaced by the recommendation rating (x / 10) and Yes/No standards met.
- Staff on duty are ranked by average CSAT in the Lifetime and Date Range reports, which can be emailed.
- Reviewer action points now appear in the single visit report, which can be emailed.
- The export JSON gains `insights`, and each answer gains `question_key` and `actions`. Nothing was removed or renamed.
- The large colour guide is now a one-line legend, and the introduction moved to the end.

## Failures and fixes

| Problem | Fix |
| ------- | --- |
| Some characters in free text (for example angle brackets in a shopper comment) did not print correctly | All payload text is now printed literally; regression test covers both layouts |
| "All Visits" said the average covers all scored questions; it covers only the 0-10 ones | Copy corrected |
| Status colours expected "Submitted"/"Pending Review", which are not real statuses | Mapped to Pending and Needs Changes |
| PDF split cards and headings across pages and did not repeat table headers | Print rules in the report CSS |

## Assumptions

- Verified: numbers come from the same queries as the analytics page, Approved visits only.
- Verified: pass-rate bands (80/50) match the analytics page chart.
- Not verified: real production data, real email clients.

## Decisions

- Owner, 2026-12-29: reviewed and accepted the sample PDFs; reviewer action points may appear in the single visit report; rank staff by score in the Lifetime report. (The agent had first left the ranking out because the report can be emailed and scores may rest on few visits; visit counts and a caution line are shown instead.)
- Agent: purpose of visit, 14-day visit trend and the full per-question chart left on the analytics page, to keep the report short.
- Agent: scales are never mixed; highlights use 1-5 questions only.

## Verification

- Analytics suite on disposable PostgreSQL: 867 passed (851 before, 16 new).
- Rest of the backend suite: 129 passed, 1 failed (`test_enrollment_video_assets.py::test_checksums_match_files`), caused by CRLF line endings in the Windows checkout: the committed file matches its checksum. Unrelated to this change.
- Frontend tests: 55 passed, 6 failed, the known Windows line-ending baseline; no frontend files changed.
- HTML and PDF rendered with synthetic data (26 visits, 4 locations) and read page by page; empty scope checked.
- Not run: the dashboard against a real backend, email sending.

## Open items and risks

- All Visits still grows by one row per visit.
- Staff on duty is typed by the shopper, so different spellings of a name are ranked separately. The analytics query returns the 15 highest scoring names; the report says so when the list is full, but lower scoring names are then missing.
