"""HTML layout of the B2B reports (lifetime, date range, single visit, action points).

`build_report_payload` in visits_dashboard gathers the data; this module only presents it. The PDF, the
download and the email all use this HTML.
"""

from __future__ import annotations

import html as html_lib
import re
from datetime import datetime
from typing import Any

from ..core import report_layout as layout
from ..core.report_html import escape_report_text
from ..core.traffic_light import get_b2b_metric_grade

REPORT_TITLES = {
    "lifetime": "Lifetime Overview",
    "survey": "Single Visit Detail",
    "date": "Date Range Summary",
    "action_points": "Action Points",
}
# Ratings out of 10: good at or above, needs attention at or above; anything lower is a priority area.
RATING_BANDS = (8.0, 6.0)
# Share of customers giving the wanted answer, same bands as the Mystery Shopper service standards.
WANTED_ANSWER_BANDS = (80.0, 50.0)
# Which answer to a Yes/No question is the wanted one. Questions not listed have no better answer.
WANTED_ANSWERS = {
    "q04_ae_business_understanding": "yes",
    "q06_regular_updates": "yes",
    "q09_issues_resolved_on_time": "yes",
    "q16_other_provider_products": "no",
}
STATEMENT_ACCURACY_LEVELS = {"always": "high", "sometimes": "mid", "monthly": "mid", "never": "low"}
# What the customer said in their own words, in reading order.
CUSTOMER_COMMENTS = (
    ("Latest unresolved issue", ("q11_recent_unresolved_issue",)),
    ("Not satisfied with", ("q08_top_3_unsatisfied_instances",)),
    ("Buys from other providers", ("q17_competitor_products_services",)),
    ("Would like us to review", ("q19_product_review_needed", "q18_product_review_needed")),
    ("New requirements, next 6 to 12 months", ("q19_new_requirements",)),
    ("Products needed for expansion", ("q20_expansion_services_required",)),
    ("Expansion plans", ("q21_expansion_types",)),
    ("Wants to see more of", ("q22_more_from_us",)),
    ("Final comment", ("q24_comments",)),
)
NOTHING_TO_REPORT = {"", "-", "--", "—", "n/a", "na", "nil", "no", "none"}
TIMEFRAME_ORDER = {"<1 month": 1, "<3 months": 2, "<6 months": 3, ">6 months": 4}
BUSINESS_LIMIT = 15

EXTRA_CSS = """
body { padding-bottom: 0; }
.bars.long { break-inside: auto; }
.bars .group td { padding-top: 14px; font-weight: 700; border-bottom: 1px solid #e2e8f0; }
.bars .group:first-child td { padding-top: 0; }
.bars .group { break-after: avoid; }
.wide-notes .bar-note { width: 170px; }
.bar-extra { width: 110px; text-align: right; color: #64748b; font-size: 11px !important; white-space: nowrap; }
.stack { display: flex; height: 14px; border-radius: 4px; overflow: hidden; background: #e2e8f0; margin-bottom: 10px; }
.stack-key { display: grid; grid-template-columns: 1fr auto auto; gap: 4px 14px; font-size: 13px; }
.stack-key .num { text-align: right; font-weight: 700; }
.stack-key .cnt { text-align: right; color: #64748b; font-size: 11px; align-self: center; }
.small { font-size: 11px; color: #64748b; margin-top: 3px; line-height: 1.45; }
.quotes { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.quote { background: #f8fafc; border-radius: 6px; padding: 10px 14px; break-inside: avoid; }
.quote-label { font-size: 11px; font-weight: 700; color: #64748b; margin-bottom: 3px; }
.quote-text { font-size: 13px; line-height: 1.5; white-space: pre-line; overflow-wrap: anywhere; }
@media (max-width: 760px) { .quotes { grid-template-columns: 1fr; } }
"""

METHOD_NOTES = (
    "Scores use Approved visits only. Ratings are given by the customer on a scale of 0 to 10. "
    "<strong>NPS</strong> is the share of customers who rate us 9 or 10 for &ldquo;would you recommend us&rdquo;, minus the share "
    "who rate us 6 or below. It runs from &minus;100 to +100. "
    "<strong>CSAT</strong> is the share of customers who rate their overall satisfaction 8 or above. "
    "<strong>Relationship Score</strong> adds up the relationship ratings from each business&rsquo;s latest visit, as a share of the "
    "highest possible total. "
    "<strong>Other providers</strong> counts businesses that said, at their latest visit, that they also buy from another provider."
)


# ── Levels ─────────────────────────────────────────────────────────────────
def _band(value: Any, bands: tuple[float, float], decimals: int = 1) -> str:
    """Level of a figure as printed, so that 5.96, printed as 6.0, is not coloured as below 6."""
    if value is None:
        return "neutral"
    good_at, attention_at = bands
    printed = float(layout.format_number(value, decimals))
    return "high" if printed >= good_at else ("mid" if printed >= attention_at else "low")


def _rating_level(rating: Any, rating_max: Any = 10) -> str:
    if rating is None:
        return "neutral"
    return _band(float(rating) / float(rating_max or 10) * 10, RATING_BANDS)


def _headline_level(metric: str, value: Any) -> str:
    value = None if value is None else layout.format_number(value)
    return {"good": "high", "warning": "mid", "bad": "low"}.get(get_b2b_metric_grade(metric, value)["tone"], "neutral")


def _yes_no(value: Any) -> str | None:
    return {"y": "yes", "yes": "yes", "n": "no", "no": "no"}.get(str(value or "").strip().lower())


def _answer_level(item: dict) -> str:
    if item.get("score") is not None:
        return _rating_level(item["score"], item.get("score_max"))
    key, answer = item.get("question_key"), item.get("answer_text")
    if key == "q14_statement_accuracy":
        return STATEMENT_ACCURACY_LEVELS.get(str(answer or "").strip().lower(), "neutral")
    wanted, given = WANTED_ANSWERS.get(str(key)), _yes_no(answer)
    if not wanted or not given:
        return "neutral"
    return "high" if given == wanted else "low"


# ── Text ───────────────────────────────────────────────────────────────────
def _whole(value: Any) -> str:
    """At most one decimal: 7 for 7 or 7.0, 7.5 for 7.5."""
    return layout.format_number(value).removesuffix(".0")


def _answer_text(score: Any, score_max: Any, answer: Any) -> str:
    if score is not None:
        return f"{_whole(score)} / {_whole(score_max or 10)}"
    given = _yes_no(answer)
    return given.capitalize() if given else str(answer or "").strip()


def _category_name(category: Any) -> str:
    """Category names are stored as "Category 2: Service & Operational Performance"."""
    return re.sub(r"^Category \d+:\s*", "", str(category or "Uncategorized"))


def _question(item: dict) -> str:
    number, wording = item.get("question_number"), item.get("question_text") or ""
    prefix = f'<span style="color:#64748b;font-weight:600">Q{int(number)}</span> ' if number else ""
    return f"{prefix}{wording}" or "—"


def _timeframe_order(item: dict) -> int:
    return TIMEFRAME_ORDER.get(html_lib.unescape(item.get("action_timeframe") or "").strip(), 9)


def _is_open(item: dict) -> bool:
    return item.get("action_status") != "Completed"


# ── Building blocks ────────────────────────────────────────────────────────
def _empty(text: str) -> str:
    return f"<p class='empty'>{text}</p>"


def _table(headings: list[tuple[str, str]], rows: str) -> str:
    """`headings` are (label, attributes)."""
    return (
        "<table class='data'><thead><tr>" + "".join(f"<th {attributes}>{label}</th>" for label, attributes in headings)
        + f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def _action_table(items: list[dict], place: str | None = "Business") -> str:
    """`place` says where each action comes from: "Business" with its visit date, only the "Visit" date, or None."""
    rows = []
    for item in items:
        status = item.get("action_status") or "Outstanding"
        action = item.get("action_required") or "—"
        if status != "Outstanding":
            action += " " + layout.badge(status, "high" if status == "Completed" else "neutral")
        details = []
        if item.get("question_number") or item.get("question_text"):
            answer = _answer_text(item.get("question_score"), item.get("question_score_max"), item.get("question_answer"))
            details.append(f"From {_question(item)}" + (f" Answer: <strong>{answer}</strong>" if answer else ""))
        if item.get("question_verbatim"):
            details.append(f"Customer comment: {item['question_verbatim']}")
        if item.get("action_comments"):
            details.append(f"Note: {item['action_comments']}")
        visit_date = item.get("visit_date") or "—"
        origin = {
            "Business": f"<td>{item.get('business_name') or '—'}<div class='small'>Visit {visit_date}</div></td>",
            "Visit": f"<td style='white-space:nowrap'>{visit_date}</td>",
        }.get(place, "")
        rows.append(
            f"<tr><td>{action}" + "".join(f"<div class='small'>{line}</div>" for line in details) + "</td>"
            + origin + f"<td>{item.get('action_owner') or '—'}</td>"
            f"<td style='white-space:nowrap'>{item.get('action_timeframe') or '—'}</td>"
            f"<td>{item.get('action_support_needed') or '—'}</td></tr>"
        )
    headings = [("Action", "style='width:46%'"), (place, ""), ("Lead Owner", ""), ("Timeframe", ""), ("Support Needed", "")]
    return _table([heading for heading in headings if heading[0]], "".join(rows))


def _split_panel(title: str, segments: list[tuple[str, int, str]], noun: str) -> str:
    """One bar split into groups, with each group's share and count beneath. `segments` are (label, count, colour)."""
    total = sum(count for _, count, _ in segments)
    if not total:
        return ""
    bar = "".join(
        f"<div style='width:{count / total * 100:.2f}%;background:#{color}'></div>" for _, count, color in segments if count
    )
    key = "".join(
        f"<div><span class='legend-dot' style='background:#{color}'></span>{label}</div>"
        f"<div class='num'>{count / total * 100:.0f}%</div><div class='cnt'>{layout.plural(count, noun)}</div>"
        for label, count, color in segments
    )
    return f"<div class='panel'><div class='sub-title'>{title}</div><div class='stack'>{bar}</div><div class='stack-key'>{key}</div></div>"


def _legend() -> str:
    return layout.legend((
        ("high", "Good (8 or above out of 10)"),
        ("mid", "Needs attention (6 to 7.9)"),
        ("low", "Priority area (below 6)"),
    ))


def _percent(value: Any) -> str:
    return "—" if value is None else f"{layout.format_number(value, 0)}%"


# ── Reports covering many visits ───────────────────────────────────────────
def _headline_cards(payload: dict, compare: bool) -> str:
    summary, comparison = payload.get("summary") or {}, payload.get("analytics_comparison") or {}
    approved = int((summary.get("status_counts") or {}).get("Approved") or 0)

    def card(metric: str, label: str, unit: str, explanation: str) -> str:
        scores = comparison.get(metric) or {}

        def show(value: Any) -> str:
            return "—" if value is None else _whole(value) + unit

        if compare and scores.get("overall") is not None:
            explanation += f" <strong>All time: {show(scores['overall'])}.</strong>"
        return layout.kpi_card(label, show(scores.get("selected")), _headline_level(metric, scores.get("selected")), explanation)

    return layout.kpi_grid([
        layout.kpi_card("Total Visits", str(summary.get("total_visits") or 0), "neutral",
                        f"All statuses. {approved} Approved and counted in the scores."),
        layout.kpi_card("Businesses", str(summary.get("total_businesses") or 0), "neutral", "Different businesses visited."),
        card("nps", "NPS — Would Recommend?", "",
             "From −100 to +100. 50 or above is good; below 0 is a priority."),
        card("csat", "CSAT — Satisfied Customers", "%",
             "Rated us 8 or above out of 10. 80% or above is good; below 60% is a priority."),
        card("relationship_score", "Relationship Score", "",
             "Out of 100, from each business's latest visit. 80 or above is good; below 60 is a priority."),
        card("competitor_exposure", "Use Other Providers", "%",
             "Businesses also buying elsewhere, at their latest visit. 20% or less is good; above 40% is a priority."),
    ]) + _legend()


def _rated_questions(payload: dict) -> list[dict]:
    questions = [q for row in payload.get("category_comparison") or [] for q in row.get("questions") or []]
    return [q for q in questions if q.get("average_score") is not None]


def _scored_businesses(payload: dict) -> list[dict]:
    return sorted(
        (row for row in payload.get("business_breakdown") or [] if row.get("avg_score") is not None),
        key=lambda row: (row["avg_score"], row.get("business_name") or ""),
    )


def _wanted_share(item: dict) -> float | None:
    """Percentage of answers that were the wanted one, or None when neither answer is better."""
    wanted = WANTED_ANSWERS.get(str(item.get("question_key")))
    return item.get(f"filtered_{wanted}_percent") if wanted else None


def _stand_outs(payload: dict) -> str:
    rows: list[tuple[str, str, str]] = []

    def rating(value: Any, maximum: Any) -> str:
        return layout.badge(f"{layout.format_number(value)} / {_whole(maximum or 10)}", _rating_level(value, maximum))

    questions = sorted(_rated_questions(payload), key=lambda q: -float(q["average_score"]) / float(q.get("score_max") or 10))
    if len(questions) > 1:
        best, worst = questions[0], questions[-1]
        rows.append(("Highest rated question", _question(best), rating(best["average_score"], best.get("score_max"))))
        rows.append(("Lowest rated question", _question(worst), rating(worst["average_score"], worst.get("score_max"))))

    judged = [(share, item) for item in payload.get("yes_no_comparison") or [] if (share := _wanted_share(item)) is not None]
    if judged:
        share, item = min(judged, key=lambda pair: pair[0])
        given = "yes" if WANTED_ANSWERS[item["question_key"]] == "no" else "no"
        if share < 100:
            rows.append(("Most common concern", _question(item),
                         layout.badge(f"{_percent(100 - share)} {given.capitalize()}", _band(share, WANTED_ANSWER_BANDS, 0))))

    businesses = _scored_businesses(payload)
    if len(businesses) > 1:
        lowest = businesses[0]
        below = sum(1 for row in businesses if _rating_level(row["avg_score"]) == "low")
        note = f"{below} of {len(businesses)} businesses average below 6."
        rows.append(("Lowest rated business", f"{lowest.get('business_name') or '—'}. {note}",
                     rating(lowest["avg_score"], 10)))

    actions = [item for item in payload.get("action_points") or [] if _is_open(item)]
    if actions:
        soon = sum(1 for item in actions if _timeframe_order(item) == 1)
        note = f"{soon} with a timeframe of under 1 month." if soon else "None has a timeframe of under 1 month."
        rows.append(("Open action points", note, layout.badge(str(len(actions)), "neutral")))
    if not rows:
        return ""
    return layout.section(
        "What Stands Out", "The points to read first. The detail behind each one follows.",
        "<table class='data'><tbody>" + "".join(
            f"<tr><td style='width:24%;font-weight:600'>{topic}</td><td>{finding}</td><td class='num'>{value}</td></tr>"
            for topic, finding, value in rows
        ) + "</tbody></table>",
    )


def _how_customers_answered(payload: dict) -> str:
    analytics = payload.get("analytics_selected") or {}
    nps = analytics.get("nps") or {}
    satisfaction = (analytics.get("customer_satisfaction") or {}).get("score_distribution") or {}
    panels = [panel for panel in (
        _split_panel("Would they recommend us? (NPS)", [
            ("Promoters, rated 9–10", int(nps.get("promoters") or 0), "10b981"),
            ("Passives, rated 7–8", int(nps.get("passives") or 0), "f59e0b"),
            ("Detractors, rated 0–6", int(nps.get("detractors") or 0), "ef4444"),
        ], "answer"),
        _split_panel("How satisfied are they overall? (CSAT)", [
            ("Very satisfied, rated 9–10", int(satisfaction.get("very_satisfied") or 0), "10b981"),
            ("Satisfied, rated 8", int(satisfaction.get("satisfied") or 0), "6ee7b7"),
            ("Neutral, rated 5–7", int(satisfaction.get("neutral") or 0), "fbbf24"),
            ("Dissatisfied, rated 3–4", int(satisfaction.get("dissatisfied") or 0), "f97316"),
            ("Very dissatisfied, rated 0–2", int(satisfaction.get("very_dissatisfied") or 0), "dc2626"),
        ], "answer"),
    ) if panel]
    if not panels:
        return ""
    return layout.section(
        "How Customers Answered", "How the answers behind the NPS and CSAT scores are spread.",
        f"<div class='{'two-col' if len(panels) == 2 else ''}'>" + "".join(panels) + "</div>",
    )


def _all_time_cell(value: Any, compare: bool, show) -> str:
    if not compare:
        return ""
    return f"<td class='bar-extra'>{'All time ' + show(value) if value is not None else ''}</td>"


def _question_scores(payload: dict, compare: bool) -> str:
    categories = sorted(
        payload.get("category_comparison") or [],
        key=lambda row: min((int(q.get("question_number") or 0) for q in row.get("questions") or []), default=999),
    )
    rows = ""
    for category in categories:
        questions = category.get("questions") or []
        # A category with one question has the same average as that question, so it is not repeated.
        average = "" if len(questions) == 1 else layout.format_number(category.get("selected_average_score"))
        rows += (
            f"<tr class='group'><td colspan='2'>{_category_name(category.get('category'))}</td>"
            f"<td class='bar-value'>{average}</td><td class='bar-note'>{'average' if average else ''}</td>"
            + _all_time_cell(category.get("overall_average_score") if average else None, compare, layout.format_number) + "</tr>"
        )
        for question in questions:
            average, maximum = question.get("average_score"), question.get("score_max") or 10
            rows += layout.bar_row(
                _question(question), float(average or 0) / float(maximum) * 100, _rating_level(average, maximum),
                layout.format_number(average), layout.plural(int(question.get("response_count") or 0), "rating"),
                _all_time_cell(question.get("overall_average_score"), compare, layout.format_number),
            )
    if not rows:
        return ""
    return layout.section(
        "Score by Category and Question",
        "Average rating out of 10 for each question customers score."
        + (" The last column is the average of all approved visits, all time." if compare else ""),
        f"<table class='bars long'><tbody>{rows}</tbody></table>",
    )


def _yes_no_answers(payload: dict, compare: bool) -> str:
    rows = ""
    for item in payload.get("yes_no_comparison") or []:
        yes, count, total = item.get("filtered_yes_percent"), item.get("yes_count"), item.get("total_count")
        rows += layout.bar_row(
            # A sliver of bar keeps the colour visible when nobody answered Yes.
            _question(item), max(float(yes or 0), 2), _band(_wanted_share(item), WANTED_ANSWER_BANDS, 0), f"{_percent(yes)} Yes",
            f"{count} of {total}" if total else "", _all_time_cell(item.get("overall_yes_percent"), compare, _percent),
        )
    if not rows:
        return ""
    return layout.section(
        "Yes/No Answers",
        "Share of customers answering Yes. Green means most customers gave the answer we want, which for other providers is No. "
        "Grey means neither answer is better.",
        f"<table class='bars long'><tbody>{rows}</tbody></table>",
    )


def _business_scores(payload: dict) -> str:
    businesses = payload.get("business_breakdown") or []
    if len(businesses) < 2:
        return ""
    scored = _scored_businesses(payload)
    rows = "".join(
        layout.bar_row(
            row.get("business_name") or "—", float(row["avg_score"]) * 10, _rating_level(row["avg_score"]),
            layout.format_number(row["avg_score"]),
            f"{layout.plural(int(row.get('approved_visit_count', row.get('visit_count')) or 0), 'visit')}"
            f" &middot; latest {row.get('latest_visit_date') or '—'}",
        )
        for row in scored[:BUSINESS_LIMIT]
    )
    body = f"<table class='bars long wide-notes'><tbody>{rows}</tbody></table>" if rows else ""
    if len(scored) > BUSINESS_LIMIT:
        body += f"<p class='empty'>Shows the {BUSINESS_LIMIT} lowest of {len(scored)} businesses. All Visits lists every one.</p>"
    waiting = [row.get("business_name") or "—" for row in businesses if row.get("avg_score") is None]
    if waiting:
        body += f"<p class='empty'>No approved ratings yet: {', '.join(waiting)}.</p>"
    return layout.section(
        "Accounts to Watch",
        "Average rating out of 10 for each business, lowest first. A score from one visit is only an early indication.", body,
    )


def _open_actions(payload: dict) -> str:
    actions = payload.get("action_points") or []
    open_items = sorted((item for item in actions if _is_open(item)), key=_timeframe_order)
    completed = len(actions) - len(open_items)
    body = _action_table(open_items) if open_items else _empty("No open action points.")
    if completed:
        body += _empty(f"{layout.plural(completed, 'completed action point')} not listed here. The Action Points report shows them.")
    return layout.section("Open Action Points", "Follow-up work recorded at visits, shortest timeframe first.", body)


def _all_visits(payload: dict) -> str:
    levels = {"Approved": "high", "Pending": "mid", "Needs Changes": "mid", "Rejected": "low"}
    rows = ""
    for row in payload.get("visit_details") or []:
        status, average = row.get("status") or "Draft", row.get("avg_score")
        counted = status == "Approved" and average is not None
        rows += (
            f"<tr><td style='white-space:nowrap'>{row.get('visit_date') or '—'}</td><td>{row.get('business_name') or '—'}</td>"
            f"<td>{layout.badge(status, levels.get(status, 'neutral'))}</td><td class='num'>"
            + (layout.badge(layout.format_number(average), _rating_level(average)) if counted else "—") + "</td></tr>"
        )
    return layout.section(
        "All Visits", "Every visit in this report. Only Approved visits have a score and count towards the results above.",
        _table([("Date", ""), ("Business", ""), ("Status", ""), ("Average Rating", "class='num'")], rows)
        if rows else _empty("No visits found for this report."),
    )


# ── Single visit ───────────────────────────────────────────────────────────
def _visit_at_a_glance(payload: dict) -> str:
    visit = payload.get("selected_visit_info") or {}
    scores, comparison = payload.get("single_visit_scores") or {}, payload.get("analytics_comparison") or {}
    answers = payload.get("survey_question_details") or []
    status = visit.get("status")

    def all_visits(key: str) -> str:
        average = next((a.get("overall_average_score") for a in answers if a.get("question_key") == key), None)
        return f" All-visit average {layout.format_number(average)}." if average is not None else ""

    def rating_card(label: str, score: Any, explanation: str) -> str:
        return layout.kpi_card(label, f"{score} / 10" if score is not None else "—", _rating_level(score), explanation)

    nps, csat = scores.get("nps_raw_score"), scores.get("csat_raw_score")
    group = "No rating recorded." if nps is None else (
        "Promoter (9–10)." if nps >= 9 else ("Passive (7–8)." if nps >= 7 else "Detractor (0–6)."))
    nps_key = next((a.get("question_key") for a in answers if str(a.get("question_key") or "").endswith("nps")), "")
    relationship = comparison.get("relationship_score") or {}
    provider = next((a for a in answers if a.get("question_key") == "q16_other_provider_products"), {})
    actions = payload.get("action_points") or []
    open_count = sum(1 for item in actions if _is_open(item))
    cards = [
        rating_card("Would Recommend?", nps, group + all_visits(nps_key)),
        rating_card("Overall Satisfaction", csat, "Out of 10." + all_visits("q12_overall_satisfaction")),
        layout.kpi_card(
            "Relationship Score", "—" if relationship.get("selected") is None else _whole(relationship["selected"]),
            _headline_level("relationship_score", relationship.get("selected")),
            "Out of 100, from the relationship ratings."
            + (f" All-business score {_whole(relationship['overall'])}." if relationship.get("overall") is not None else "")),
        layout.kpi_card("Uses Other Providers", (_yes_no(provider.get("answer_text")) or "—").capitalize(), _answer_level(provider),
                        "Whether they also buy from another provider."),
        layout.kpi_card("Action Points", str(len(actions)), "neutral",
                        f"{open_count} still open." if actions else "None recorded for this visit."),
    ]
    edited = visit.get("edited_by_name")
    if edited and visit.get("edited_at"):
        edited += f" on {visit['edited_at'][:10]}"
    facts = layout.fact_grid([
        ("Business", visit.get("business_name")),
        ("Visit Date", visit.get("visit_date")),
        ("Account Executive", visit.get("account_executive_name")),
        ("Survey Team", ", ".join(visit.get("team_member_names") or [])),
        ("Representative", visit.get("representative_name")),
        ("Status", status),
        ("Edited Before Review", edited),
    ])
    pending = "" if status in (None, "Approved") else f" This visit is {status}, so it does not count towards the averages yet."
    return layout.section("Visit at a Glance", f"The main facts and headline answers from this visit.{pending}",
                          facts + layout.kpi_grid(cards) + _legend())


def _visit_comparison(payload: dict) -> str:
    rows = "".join(
        f"<tr><td>{_question(item)}</td>"
        f"<td class='num'>{layout.badge(_answer_text(item['score'], item.get('score_max'), None), _answer_level(item))}</td>"
        f"<td class='num'>{layout.format_number(item.get('overall_average_score'))}</td>"
        f"<td class='num'>{layout.difference(item['score'], item.get('overall_average_score'))}</td></tr>"
        for item in payload.get("survey_question_details") or []
        if item.get("score") is not None and item.get("overall_average_score") is not None
    )
    if not rows:
        return ""
    return layout.section(
        "How This Account Compares", "This customer's ratings beside the average of all approved visits to every business.",
        _table([("Question", "style='width:52%'"), ("This Visit", "class='num'"), ("All Visits", "class='num'"),
                ("Difference", "class='num'")], rows),
    )


def _visit_follow_up(payload: dict) -> str:
    answers = payload.get("survey_question_details") or []
    concerns = [item for item in answers if _answer_level(item) == "low"]
    if concerns:
        body = _table(
            [("Question", "style='width:48%'"), ("Answer", "class='num'"), ("Comment", "style='width:36%'")],
            "".join(
                f"<tr><td>{_question(item)}</td><td class='num'>{_answer_badge(item)}</td>"
                f"<td style='color:#475569'>{item.get('verbatim') or '—'}</td></tr>" for item in concerns
            ),
        )
    else:
        body = _empty("No low ratings or answers of concern on this visit." if answers else "No answers were recorded for this visit.")
    actions = sorted(payload.get("action_points") or [], key=lambda item: (not _is_open(item), _timeframe_order(item)))
    if actions:
        body += "<div class='sub-title'>Action points</div>" + _action_table(actions, None)
    return layout.section("Points to Follow Up", "Ratings below 6 out of 10, answers that signal a risk, and the action points recorded.", body)


def _customer_comments(payload: dict) -> str:
    by_key = {item.get("question_key"): item for item in payload.get("survey_question_details") or []}
    quotes = ""
    for label, keys in CUSTOMER_COMMENTS:
        said = next((str(by_key[key].get("answer_text") or "").strip() for key in keys if key in by_key), "")
        if said.lower().rstrip(".") not in NOTHING_TO_REPORT:
            quotes += f"<div class='quote'><div class='quote-label'>{label}</div><div class='quote-text'>{said}</div></div>"
    if not quotes:
        return ""
    return layout.section("What the Customer Told Us", "Concerns, competitors and plans, in the words recorded at the visit.",
                          f"<div class='quotes'>{quotes}</div>")


def _answer_badge(item: dict) -> str:
    answer = _answer_text(item.get("score"), item.get("score_max"), item.get("answer_text"))
    return layout.badge(answer, _answer_level(item)) if answer else "—"


def _all_answers(payload: dict) -> str:
    categories: dict[str, list[dict]] = {}
    for item in payload.get("survey_question_details") or []:
        categories.setdefault(_category_name(item.get("category")), []).append(item)
    blocks = ""
    for category, items in categories.items():
        rows = ""
        for item in items:
            comment = item.get("verbatim") or ""
            if item.get("score") is None and item.get("input_type") == "text":
                # Written answers get the full width instead of the narrow answer column.
                note = f"<div class='small'>Comment: {comment}</div>" if comment else ""
                rows += f"<tr><td>{_question(item)}</td><td colspan='2'>{item.get('answer_text') or '—'}{note}</td></tr>"
            else:
                rows += (f"<tr><td>{_question(item)}</td><td class='num'>{_answer_badge(item)}</td>"
                         f"<td style='color:#475569'>{comment or '—'}</td></tr>")
        blocks += (
            f"<div class='cat-block'><div class='cat-head'><div style='font-size:14px;font-weight:700'>{category}</div></div>"
            + _table([("Question", "style='width:46%'"), ("Answer", "class='num' style='width:16%'"), ("Comment", "")], rows) + "</div>"
        )
    return layout.section("All Survey Answers", "Every question from the visit, with the comments recorded.",
                          blocks or _empty("No answers were recorded for this visit."))


# ── Action points report ───────────────────────────────────────────────────
def _action_report(payload: dict) -> list[str]:
    actions = payload.get("action_points") or []
    open_items = [item for item in actions if _is_open(item)]
    completed = [item for item in actions if not _is_open(item)]
    in_progress = sum(1 for item in open_items if item.get("action_status") == "In Progress")
    only = (payload.get("filters") or {}).get("action_status")
    cards = [
        layout.kpi_card("Open", str(len(open_items)), "neutral",
                        f"{in_progress} in progress, {len(open_items) - in_progress} not started."),
        layout.kpi_card("Timeframe Under 1 Month", str(sum(1 for item in open_items if _timeframe_order(item) == 1)), "neutral",
                        "Open actions with the shortest timeframe."),
        layout.kpi_card("Businesses Waiting", str(len({item.get("business_name") for item in open_items})), "neutral",
                        "Businesses with at least one open action."),
        layout.kpi_card("Completed", str(len(completed)), "neutral", f"Out of {layout.plural(len(actions), 'action point')} in this report."),
    ]

    def by_business(items: list[dict]) -> str:
        groups: dict[str, list[dict]] = {}
        for item in sorted(items, key=lambda i: ((i.get("business_name") or "").lower(), _timeframe_order(i), i.get("visit_date") or "")):
            groups.setdefault(item.get("business_name") or "—", []).append(item)
        return "".join(
            f"<div class='cat-block'><div class='cat-head'><span style='font-size:14px;font-weight:700'>{business}</span>"
            f"<span class='small'> &nbsp;{layout.plural(len(group), 'action point')}</span></div>{_action_table(group, 'Visit')}</div>"
            for business, group in groups.items()
        )

    sections = [layout.section(
        "Summary", f"Only action points marked {only}." if only else "Follow-up work recorded at visits.",
        layout.kpi_grid(cards))]
    if open_items or not only:
        sections.append(layout.section(
            "Open Action Points", "Grouped by business, shortest timeframe first.",
            by_business(open_items) or _empty("No open action points.")))
    if completed or (only == "Completed"):
        sections.append(layout.section("Completed Action Points", "Grouped by business.",
                                       by_business(completed) or _empty("No completed action points.")))
    return sections


def _scope(payload: dict, report_type: str) -> str:
    filters, visit = payload.get("filters") or {}, payload.get("selected_visit_info") or {}
    if report_type == "survey":
        return f"{visit.get('business_name') or 'Business'} &middot; Visit on {visit.get('visit_date') or 'unknown date'}"
    business = "All Businesses"
    if filters.get("business_id"):
        named = (payload.get("business_breakdown") or []) + (payload.get("action_points") or [])
        business = next((row["business_name"] for row in named if row.get("business_name")), "Selected Business")
    start, end = filters.get("date_from"), filters.get("date_to")
    if start and end:
        dates = str(start) if start == end else f"{start} to {end}"
    elif start or end:
        dates = f"From {start}" if start else f"Up to {end}"
    else:
        dates = "All Dates"
    return f"{business} &middot; {dates}"


def render_report_html(payload: dict, generated_by: str) -> str:
    payload = escape_report_text(payload)  # everything below works with text that is already escaped
    filters = payload.get("filters") or {}
    report_type = str(filters.get("report_type") or "lifetime")
    if report_type == "action_points":
        sections = _action_report(payload)
    else:
        if report_type == "survey":
            sections = [_visit_at_a_glance(payload), _visit_comparison(payload), _visit_follow_up(payload),
                        _customer_comments(payload), _all_answers(payload)]
        else:
            # An all-time comparison only means something when the report covers part of the visits.
            compare = any(filters.get(key) for key in ("business_id", "date_from", "date_to"))
            sections = [
                layout.section("Performance Summary", "Headline scores from Approved visits only.", _headline_cards(payload, compare)),
                _stand_outs(payload), _how_customers_answered(payload), _question_scores(payload, compare),
                _yes_no_answers(payload, compare), _business_scores(payload), _open_actions(payload), _all_visits(payload),
            ]
        sections.append(layout.section("About This Report", "How the scores are worked out.", f"<div class='notes'>{METHOD_NOTES}</div>"))
    return layout.page(
        title="CW Seychelles — B2B Report",
        heading=f"B2B Customer Report &mdash; {REPORT_TITLES.get(report_type, 'Report')}",
        scope=_scope(payload, report_type),
        generated_by=html_lib.escape(str(generated_by)),
        generated_date=datetime.utcnow().strftime("%d %B %Y at %H:%M UTC"),
        sections=sections,
        footer="B2B Customer Experience Programme",
        extra_css=EXTRA_CSS,
    )
