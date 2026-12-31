# B2B and Installation report assessment (December 2026)

Workstream record per `docs/operations/WORK_TRACKING.md`. Compares both report sets with the Mystery Shopper reports accepted by the owner on 2026-12-29 (#99).

## Goal and scope

Make the B2B and Installation reports easier to understand: clear copy, clean layout, useful graphics, and the right information for each report type. Covers the preview, HTML, PDF and email versions, which share one renderer per platform.

Method: every report type rendered to PDF from synthetic data (16 B2B visits, 30 installations) and read page by page, together with the renderer code. No production data was used.

## The standard to follow (from Mystery Shopper)

1. **Lead with the answer.** Headline scores first, then what stands out. Reference tables last.
2. **One question per section**, with a plain title and one sentence saying what the reader is looking at.
3. **Show each fact once.** A bar with its exact value and count, not a chart plus a table of the same numbers.
4. **One colour key, one line.** The same words and limits everywhere in the report.
5. **Every score says what it is out of**, and how many answers it rests on.
6. **Fit the report type.** A single survey is compared with the average and lists what to follow up. It does not show portfolio statistics.
7. **Method notes at the end.** No calculation text between the headline and the findings.
8. **Pages break cleanly.** Cards, rows and headings stay whole, and table headers repeat.

## Findings: wrong or misleading information

| ID | Report | Finding | Fix |
| -- | ------ | ------- | --- |
| A1 | B2B, all types | Answers beside action points always print "/5", but the questions are scored out of 10. The sample shows "7/5" and "10/5". | Print the question's own maximum |
| A2 | B2B Date Range | Every Yes/No question shows "Overall: Yes 0.0%". The overall figure is never loaded for this report, and the gap prints as zero. | Load the all-time figures |
| A3 | B2B Date Range, Single Survey | "Overall" columns are always "--" for the same reason. The Date Range comparison table has an empty column. | Load the all-time figures |
| A4 | Installation Date Range | Titled "Lifetime Analytics Report", and the chosen dates appear nowhere. | Title and dates follow the report type |
| A5 | B2B, all types | "Yes" is always green, including "Do you have products from other providers?", where Yes is the unwanted answer. | Colour by what the answer means; neutral where neither is better |
| A6 | B2B | The footer says most questions use a 1-10 scale. They use 0-10. "Visits per Business" says it compares response volume, but it counts visits. | Correct the copy |
| A7 | B2B | Daily, business and visit averages include Draft and Pending visits, while the headline scores use Approved visits only. The report does not say so. | Approved only for scores; label the visit list |
| A8 | Both | Colour words and limits disagree within one report. B2B explains Excellent/Good/Needs Attention/Poor, then labels cards Healthy/Watch/Needs attention with different limits. Installation explains Excellent/Satisfactory/Poor, then prints Pass/Watch/Fail, and its key has no band for averages such as 2.9 or 3.5. | One key: Good, Needs attention, Priority area |

Found while building the B2B reports:

| ID | Report | Finding | Fix |
| -- | ------ | ------- | --- |
| A9 | B2B | "Are issues resolved on time?" was missing from the Yes/No section. The report chose questions by a fixed list of numbers, and that question is now number 10, not 9. | Every Yes/No question is shown |
| A10 | B2B Action Points | Choosing a status (Outstanding, In Progress, Completed) failed with a server error, because the status was also used as a visit ID. | The status only filters the actions |
| A11 | B2B | With no approved answers in the period, CSAT, Relationship Score and use of other providers were reported as 0 instead of no data. | Shown as "—" |
| A12 | B2B | Business and day averages were weighted by the number of answers, including written ones. | Plain average of the ratings |

Found while building the Installation reports:

| ID | Report | Finding | Fix |
| -- | ------ | ------- | --- |
| A13 | Installation Single | Asking for an assessment that no longer exists returned the Lifetime report. | Answers "not found" (404) |

## Findings: layout and copy

| ID | Report | Finding |
| -- | ------ | ------- |
| B1 | B2B Lifetime | 9 pages for 16 visits. Action points take about two pages before any score analysis. |
| B2 | B2B | The action table has 11 narrow columns, so the action itself wraps to one or two words a line. |
| B3 | B2B | Category scores appear three times (table, bars, question cards). Daily Analytics, Business Analytics and Visit-Level Results largely repeat each other. |
| B4 | B2B Lifetime, Date Range | "Team Members" and "Account Executive" cards are always "--". |
| B5 | B2B Single Survey | The customer's answers start on page 4 of 7. Business, date and account executive are printed twice. |
| B6 | B2B Single Survey | Answers sit in side-by-side cards with four cramped columns, which leaves large blank areas. Yes/No answers print as "Y" and "N" with no colour. |
| B7 | B2B | Internal wording: "Selected Scope KPIs", "Delta", "Prompt", "Competitive Exposure" with no explanation next to it. |
| B8 | B2B | Relationship Score has no unit. It is out of 100. |
| C1 | Installation Lifetime | Customer type and worker type averages appear as cards and again as tables. Categories appear as a table and again as bars. |
| C2 | Installation Lifetime | The monthly trend is a table, so the direction is hard to see. |
| C3 | Installation Lifetime | Nothing says what to act on. In the sample, one contractor and the safety check are in the red band and are easy to miss. |
| C4 | Installation Single | No work order number, although it is recorded. No comparison with the average. Low scores are not pulled out. Action points come last. |
| C5 | Installation | The "Range" column repeats "1-5" on every row. Long category names are cut off in the bars. |
| D1 | Both | Headings separate from their tables across pages, rows split, and table headers do not repeat. |
| D2 | Both | Three platforms, three visual styles. |

## Proposed layouts

**B2B Lifetime and Date Range** (target: about 5 pages for the same data)
1. Headline scores: NPS, CSAT, Relationship Score, use of competitors, each with one plain sentence. Visits and businesses covered.
2. What stands out: highest and lowest rated questions.
3. How customers answered: NPS and CSAT split, each as one stacked bar with counts.
4. Score by category, once, as bars. Date Range adds the all-time average.
5. Accounts to watch: businesses ranked by average, lowest first, with visits and last visit date.
6. Yes/No answers, coloured by meaning.
7. Open action points: action, business, owner, due, with the linked question underneath. Completed ones as a count.
8. All visits, including pending ones. Daily Analytics is dropped.
9. How the scores are worked out.

**B2B Single Survey** (target: 4 pages)
1. Survey at a glance: business, date, account executive, team, headline ratings.
2. How this account compares with all approved visits.
3. Points to follow up: low scores and unwanted answers with comments, then action points.
4. What the customer told us: needs, unresolved issues, competitor products, expansion plans.
5. All answers, full width, by category.

**B2B Action Points**
Summary line (open, completed, due within a month), then grouped by business with fewer columns.

**Installation Lifetime and Date Range** (target: 3 pages)
1. Headline scores: installations assessed, overall average, share scoring 4 or above.
2. What stands out: highest and lowest rated checks.
3. Score by category, once.
4. Who did the work: field team and contractor, then each contractor, with counts.
5. Customer type: B2B and B2C.
6. Monthly trend as a chart, with the number of assessments.

**Installation Single Assessment** (target: 2 pages)
1. Job at a glance: customer, location, date, work order, assessor, team, overall score.
2. Points to follow up: checks scored 1 or 2, then the action points.
3. Every check beside the average for all installations.

## Steps

| Step | Contents | Status |
| ---- | -------- | ------ |
| 1 | Shared report building blocks (`backend/app/core/report_layout.py`) taken from the Mystery Shopper report | Built with step 2; Mystery output unchanged |
| 2 | B2B reports: A1-A3, A5-A12, B1-B8 (`backend/app/api/b2b_report.py`) | Samples accepted by the owner 2026-12-30; Merged (#101); Deployed 2026-12-30: staging 52728986801, production 52730169678 |
| 3 | Installation reports: A4, A8, A13, C1-C5, D1-D2 (`backend/app/api/installation_report.py`) | Samples accepted by the owner 2026-12-30; Merged (#102); Deployed 2026-12-30: staging 52728986801, production 52730169678 |
| 4 | Dashboard labels use the report wording (`frontend/dashboard-blueprint/src/lib/utils.js`) | Requested by the owner 2026-12-31; Open |

## Decisions

Owner, 2026-12-29 (approved as proposed):

1. One set of colour words for all reports: Good, Needs attention, Priority area. Limits for the headline scores stay as they are.
2. B2B ratings use the Mystery Shopper limits: 8 and above good, 6 to 7.9 needs attention, below 6 priority.
3. Scores in B2B tables count Approved visits only.
4. Daily Analytics is dropped from the B2B report.

Agent:

- "What Stands Out" is a short list (best and worst question, most common concern, lowest rated business, open actions) instead of a top and bottom three. B2B has only six rated questions, so a top and bottom three would list all of them.
- Category and question scores are one section. Two of the three rated categories hold a single question, so separate sections would repeat the same figure.
- The all-time comparison also appears when a Lifetime report is filtered to one business.
- A figure is coloured by its printed value, so 5.96, printed as 6.0, is not marked as below 6.
- The red and amber shading of action timeframes is gone, because it clashed with the colour key. Actions are listed shortest timeframe first.
- Question wording is printed as stored, including stray punctuation such as "Services?.".
- Installation keeps its own limits out of 5: 4 and above good, 3 to 3.99 needs attention, below 3 priority. Averages between two whole scores now have a colour.
- The Installation title follows the dates, not the report type, because the dashboard also offers dates on the Lifetime report.
- The seven standard installation checks get short names, with the full wording underneath. A check with other wording shows its wording only.
- Each installation category with a single check does not repeat the check's average.
- The monthly trend shows the latest 12 months that have assessments, with bars starting at 0.
- The single assessment has no "About This Report" section. One sentence above the checks covers it and keeps the report to two pages.
- Dashboard wording (step 4, requested by the owner 2026-12-31): green is Good, amber is Needs attention, red is Priority area. Before, red was labelled Needs attention, so the same words now mean amber. Limits and colours did not change.
- Competitive Exposure keeps Low, Moderate and High exposure, because those words describe the figure and say that high is bad.
- Installation answers in the assessment detail use the same three words instead of Excellent, Satisfactory, Rework and Critical. A score of 1 keeps its darker red.
- The installation handling bands (Pass - Excellent to Critical Fail) stay on the analytics page and the inspector form. They say what to do after an inspection.
- `backend/app/core/traffic_light.py` still holds the old words. They are not shown anywhere; only its tone is used.

## Assumptions

- Verified by rendering: A1-A8, B1-B6, C1-C5, D1. Verified by test on the previous code: A13.
- Not verified: how often each case occurs in production data, and rendering in email clients.
- The page targets are estimates until the layouts are built.

## Verification

Dashboard wording (step 4):

- A new test reads the words from `report_layout.py`, so the dashboard and reports cannot drift apart unnoticed.
- Local frontend tests with LF line endings: survey 124, installation 27 and mystery 51 pass; dashboard 61 of 63. The two failing files (`InfoHint.test.mjs`, `mysteryStates.test.mjs`) stop with an esbuild load error on Windows and also failed before this change.
- Failure and lesson: a new worktree with CRLF line endings added 7 false test failures. Convert to LF, as in CI, before comparing. With LF, five of the seven known Windows failures disappear too.
- Dashboard build passes. Rendered with sample data at 1280 and 375 px and in dark mode: no console errors or sideways scrolling. "Needs attention" wrapped inside its badge in the four-column layout; badges now stay on one line.
- Not run: the full dashboard against a real backend, and backend suites (no backend change).

B2B (step 2):

- Mystery Shopper report HTML (lifetime, single visit, empty) is identical before and after moving to the shared building blocks.
- Backend suites on disposable PostgreSQL: all pass except `test_checksums_match_files`, the known CRLF failure on Windows checkouts.
- New tests: 9 payload tests and 21 layout tests fail on the previous code and pass now. Three older tests that pinned the previous layout were updated.
- PDFs rendered with synthetic data and read page by page. Pages for the same amount of data: Lifetime 9 to 6, Date Range 8 to 5, Single Survey 7 to 6, Action Points 3 to 3. Lifetime and Single Survey are longer than the targets above.
- Not run: production data, a real backend, email clients.

Installation (step 3):

- New tests: 7 payload tests and 24 layout tests. All fail on the previous code and pass now.
- Backend suites on disposable PostgreSQL: analytics 882 passed, PDF 8 passed, migrations 10 passed, the rest 172 passed and 1 failed (`test_checksums_match_files`, CRLF only).
- PDFs rendered with synthetic data (30 installations) and read page by page. Pages: Lifetime 4 to 3, Date Range 4 to 3, Single Assessment 2 to 2. A long list of contractors or long comments will add pages.
- Failure and fix: the first version ran to 4, 4 and 3 pages, with one check and the closing notes alone on a page, and listed categories alphabetically (Q5 before Q1). Wider labels, side-by-side follow-up lists and question order fixed this.
- Not run: production data, a real backend, email clients.
