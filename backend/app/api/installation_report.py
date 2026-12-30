"""HTML layout of the Installation reports (lifetime, date range, single assessment).

`export_installation_report` in installation_surveys gathers the data; this module only presents it. The PDF,
the download and the email all use this HTML.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from ..core import report_layout as layout
from ..core.report_html import escape_report_text

# Scores out of 5: good at or above, needs attention at or above; anything lower is a priority area.
SCORE_BANDS = (4.0, 3.0)
LOW_CHECK_SCORE = 2
TREND_MONTHS = 12
# Short names for the standard checks, found by how the wording starts. Any other check shows its wording only.
CHECK_NAMES = {
    "Is the drop cable within": "Drop cable length",
    "Is there enough cable slack at FDP": "Cable slack at the FDP",
    "Is the trunking and internal cable": "Trunking and internal cable",
    "Assessor verifies optimal signal": "Signal and service test",
    "Visual inspection confirms cables are neatly routed": "Cable routing and tidiness",
    "Visual inspection confirms exterior equipment": "Grounding and weatherproofing",
    "Assessor confirms no leftover dust": "Cleanliness and damage",
}

EXTRA_CSS = """
.bars td { padding: 7px 0; }
.long .bar-label { width: 52%; }
.wide-notes .bar-label { width: 40%; }
.wide-notes .bar-note { width: 92px; }
.trend { display: flex; align-items: flex-end; gap: 12px; break-inside: avoid; }
.trend-month { flex: 1; max-width: 90px; text-align: center; }
.trend-value { font-size: 13px; font-weight: 700; margin-bottom: 4px; }
.trend-plot { height: 90px; display: flex; align-items: flex-end; justify-content: center; border-bottom: 1px solid #cbd5e1; }
.trend-bar { width: 24px; border-radius: 4px 4px 0 0; }
.trend-label { font-size: 12px; margin-top: 6px; }
/* Keeps the seven standard checks of one assessment on a single page */
.compact .data td { padding: 5px 12px; }
.actions { margin: 0; padding-left: 20px; font-size: 13px; line-height: 1.6; }
.actions li { overflow-wrap: anywhere; }
"""

METHOD_NOTES = (
    "An assessor scores each check from 1 to 5 after an installation. The overall score of an installation is the average of "
    "its checks, and the averages in this report are averages of those scores. Every assessment counts, whoever did the work."
)


def _level(score: Any) -> str:
    """Level of a score as printed, so that 3.996, printed as 4.00, is not coloured as below 4."""
    if score is None:
        return "neutral"
    printed = float(layout.format_number(score, 2))
    return "high" if printed >= SCORE_BANDS[0] else ("mid" if printed >= SCORE_BANDS[1] else "low")


def _score(value: Any) -> str:
    return layout.format_number(value, 2)


def _score_badge(value: Any) -> str:
    return "—" if value is None else layout.badge(f"{_score(value)} / 5", _level(value))


def _check_score_badge(value: Any) -> str:
    return "—" if value is None else layout.badge(f"{value} / 5", _level(value))


def _assessments(count: Any) -> str:
    return layout.plural(int(count or 0), "assessment")


def _check_name(item: dict) -> str | None:
    wording = str(item.get("question_text") or "")
    return next((name for start, name in CHECK_NAMES.items() if wording.startswith(start)), None)


def _check(item: dict, *, wording: bool = True) -> str:
    """The number and short name of a check, with its full wording underneath unless `wording` is off."""
    number = f'<span style="color:#64748b;font-weight:600">Q{item.get("question_number")}</span> '
    name, text = _check_name(item), item.get("question_text") or "—"
    if not name:
        return number + text
    return f"{number}<strong>{name}</strong>" + (f"<div class='small'>{text}</div>" if wording else "")


def _legend() -> str:
    return layout.legend((
        ("high", "Good (4 or above out of 5)"),
        ("mid", "Needs attention (3 to 3.99)"),
        ("low", "Priority area (below 3)"),
    ))


# ── Reports covering many assessments ──────────────────────────────────────
def _summary(payload: dict, compare: bool) -> str:
    summary, all_time = payload.get("summary") or {}, payload.get("all_time") or {}
    total, average = int(summary.get("total_surveys") or 0), summary.get("overall_average_score")
    good, low = summary.get("good_surveys"), summary.get("low_surveys")

    def share(count: Any) -> str:
        return "—" if count is None or not total else f"{count / total * 100:.0f}%"

    explanation = "Out of 5. 4 or above is good; below 3 is a priority."
    if compare and all_time.get("overall_average_score") is not None:
        explanation += f" <strong>All time: {_score(all_time['overall_average_score'])}.</strong>"
    cards = [
        layout.kpi_card("Installations Assessed", str(total), "neutral", "Completed assessments in this report."),
        layout.kpi_card("Overall Average", _score(average), _level(average), explanation),
        layout.kpi_card("Good Installations", share(good), "neutral",
                        f"{good or 0} of {total} scored 4 or above overall." if total else "Scored 4 or above overall."),
        layout.kpi_card("Priority Installations", share(low), "neutral",
                        f"{low or 0} of {total} scored below 3 overall." if total else "Scored below 3 overall."),
    ]
    return layout.section("Performance Summary", "Headline results from every assessment in this report.",
                          layout.kpi_grid(cards) + _legend())


def _scored(items: list[dict] | None) -> list[dict]:
    return [item for item in items or [] if item.get("average_score") is not None]


def _stand_outs(payload: dict) -> str:
    rows: list[tuple[str, str, Any]] = []
    checks = sorted(_scored(payload.get("question_averages")), key=lambda item: -item["average_score"])
    if len(checks) > 1:
        rows.append(("Highest rated check", _check(checks[0], wording=False), checks[0]["average_score"]))
        rows.append(("Lowest rated check", _check(checks[-1], wording=False), checks[-1]["average_score"]))
    contractors = sorted(_scored(payload.get("contractor_breakdown")), key=lambda item: item["average_score"])
    if len(contractors) > 1:
        lowest = contractors[0]
        rows.append(("Lowest rated contractor", f"{lowest.get('contractor_name') or '—'}, from {_assessments(lowest.get('survey_count'))}",
                     lowest["average_score"]))
    months = _scored(payload.get("monthly_trend"))
    if len(months) > 1:
        latest, previous = months[-1], months[-2]
        rows.append(("Latest month",
                     f"{_month(latest)}: {layout.difference(latest['average_score'], previous['average_score'], 2)} {_month(previous)}, "
                     f"from {_assessments(latest.get('survey_count'))}", latest["average_score"]))
    if not rows:
        return ""
    return layout.section(
        "What Stands Out", "The points to read first. The detail behind each one follows.",
        "<table class='data'><tbody>" + "".join(
            f"<tr><td style='width:24%;font-weight:600'>{topic}</td><td>{finding}</td><td class='num'>{_score_badge(value)}</td></tr>"
            for topic, finding, value in rows
        ) + "</tbody></table>",
    )


def _bar(label: str, item: dict, note: str, extra: str = "") -> str:
    average = item.get("average_score")
    return layout.bar_row(label, float(average or 0) / 5 * 100, _level(average), _score(average), note, extra)


def _category_scores(payload: dict, compare: bool) -> str:
    all_time = (payload.get("all_time") or {}) if compare else {}

    def before(kind: str, key: Any) -> str:
        if not compare:
            return ""
        value = (all_time.get(kind) or {}).get(str(key))
        return f"<td class='bar-extra'>{'All time ' + _score(value) if value is not None else ''}</td>"

    checks: dict[str, list[dict]] = {}
    for check in _scored(payload.get("question_averages")):
        checks.setdefault(str(check.get("category") or "Uncategorized"), []).append(check)
    rows = ""
    # In the order the assessor works through the checks
    first_check = {name: inside[0].get("question_number") or 0 for name, inside in checks.items()}
    for category in sorted(payload.get("category_averages") or [],
                           key=lambda item: first_check.get(str(item.get("category") or "Uncategorized"), float("inf"))):
        name = str(category.get("category") or "Uncategorized")
        inside = checks.pop(name, [])
        if len(inside) == 1:
            # A category with one check has the same average as that check, so it is not repeated.
            rows += f"<tr class='group'><td colspan='{5 if compare else 4}'>{name}</td></tr>"
        else:
            rows += (f"<tr class='group'><td colspan='2'>{name}</td><td class='bar-value'>{_score(category.get('average_score'))}</td>"
                     f"<td class='bar-note'>average</td>{before('categories', name)}</tr>")
        rows += _check_bars(inside, before)
    rows += _check_bars([check for rest in checks.values() for check in rest], before)
    if not rows:
        return ""
    return layout.section(
        "Score by Category and Check",
        "Average score out of 5 for each check the assessor makes."
        + (" The last column is the average of all assessments, all time." if compare else ""),
        f"<table class='bars long'><tbody>{rows}</tbody></table>",
    )


def _check_bars(checks: list[dict], before) -> str:
    return "".join(_bar(_check(check), check, _assessments(check.get("response_count")), before("questions", check.get("question_number")))
                   for check in checks)


def _who_and_for_whom(payload: dict) -> str:
    def panel(title: str, items: list[dict], key: str) -> str:
        items = _scored(items)
        if not items:
            return ""
        ranked = sorted(items, key=lambda item: (-item["average_score"], str(item.get(key) or "")))
        rows = "".join(_bar(item.get(key) or "Not recorded", item, _assessments(item.get("survey_count"))) for item in ranked)
        return f"<div class='sub-title'>{title}</div><table class='bars'><tbody>{rows}</tbody></table>"

    contractors = panel("Contractors", payload.get("contractor_breakdown"), "contractor_name")
    left = panel("Field team and contractors", payload.get("worker_type_averages"), "worker_type")
    right = panel("Customer type", payload.get("customer_type_averages"), "customer_type")
    panels = [f"<div class='panel'>{body}</div>" for body in (left + right, contractors) if body]
    if not panels:
        return ""
    return layout.section(
        "Who Did the Work and for Whom",
        "Average score out of 5, highest first. An average from one or two assessments is only an early indication.",
        f"<div class='{'two-col wide-notes' if len(panels) == 2 else ''}'>" + "".join(panels) + "</div>",
    )


def _month(item: dict) -> str:
    try:
        return date.fromisoformat(str(item.get("period"))[:10]).strftime("%b %Y")
    except ValueError:
        return str(item.get("period") or "—")


def _trend(payload: dict) -> str:
    months = _scored(payload.get("monthly_trend"))
    if len(months) < 2:
        return ""
    shown = months[-TREND_MONTHS:]
    columns = "".join(
        f"<div class='trend-month'><div class='trend-value'>{_score(item['average_score'])}</div>"
        f"<div class='trend-plot'><div class='trend-bar' style='height:{float(item['average_score']) / 5 * 100:.0f}%;"
        f"background:#{layout.BAR_COLORS[_level(item['average_score'])]}'></div></div>"
        f"<div class='trend-label'>{_month(item)}</div><div class='small'>{int(item.get('survey_count') or 0)} assessed</div></div>"
        for item in shown
    )
    return layout.section(
        "Monthly Trend",
        "Average overall score out of 5 by month of work. Months without an assessment are not shown."
        + (f" Shows the latest {TREND_MONTHS} months." if len(months) > TREND_MONTHS else ""),
        f"<div class='trend'>{columns}</div>",
    )


# ── Single assessment ──────────────────────────────────────────────────────
def _job_at_a_glance(payload: dict) -> str:
    job, all_time = payload["survey_detail"], payload.get("all_time") or {}
    scores = [int(item["score"]) for item in job.get("responses") or [] if item.get("score") is not None]
    good, low = sum(1 for score in scores if score >= 4), sum(1 for score in scores if score <= LOW_CHECK_SCORE)
    actions = job.get("action_points") or []
    overall = job.get("overall_score")
    average = all_time.get("overall_average_score")
    facts = layout.fact_grid([
        ("Customer", job.get("customer_name")),
        ("Customer Type", job.get("customer_type")),
        ("Location", job.get("location")),
        ("Date Work Done", job.get("date_work_done")),
        ("Work Order", job.get("work_order")),
        ("Work Done By", job.get("job_done_by")),
        ("Contractor", job.get("contractor_name")),
        ("Field Team Members", ", ".join(job.get("field_team_members") or [])),
        ("Assessor", job.get("inspector_name")),
    ])
    cards = [
        layout.kpi_card("Overall Score", "—" if overall is None else f"{_score(overall)} / 5", _level(overall),
                        "Average of all checks." + (f" All-installation average {_score(average)}." if average is not None else "")),
        layout.kpi_card("Good Checks", f"{good} / {len(scores)}" if scores else "—", "neutral", "Checks scored 4 or 5."),
        layout.kpi_card("Low Checks", str(low) if scores else "—", "low" if low else "neutral", "Checks scored 1 or 2."),
        layout.kpi_card("Action Points", str(len(actions)), "neutral", "Recorded by the assessor."),
    ]
    return layout.section("Job at a Glance", "The main facts and results of this assessment.", facts + layout.kpi_grid(cards) + _legend())


def _follow_up(payload: dict) -> str:
    job = payload["survey_detail"]
    checks = [item for item in job.get("responses") or [] if item.get("score") is not None]
    low = sorted((item for item in checks if item["score"] <= LOW_CHECK_SCORE), key=lambda item: item["score"])
    if low:
        left = "<table class='data'><tbody>" + "".join(
            f"<tr><td>{_check(item, wording=False)}</td><td class='num'>{_check_score_badge(item['score'])}</td></tr>" for item in low
        ) + "</tbody></table>"
    else:
        left = layout.empty("No check scored 1 or 2." if checks else "No checks were recorded for this assessment.")
    actions = job.get("action_points") or []
    right = ("<ul class='actions'>" + "".join(f"<li>{item}</li>" for item in actions) + "</ul>" if actions
             else layout.empty("No action points were recorded."))
    return layout.section(
        "Points to Follow Up", "What to put right first. The full wording of each check is in the next section.",
        f"<div class='two-col'><div class='panel'><div class='sub-title'>Checks scored 1 or 2</div>{left}</div>"
        f"<div class='panel'><div class='sub-title'>Action points recorded by the assessor</div>{right}</div></div>",
    )


def _all_checks(payload: dict) -> str:
    averages = (payload.get("all_time") or {}).get("questions") or {}
    groups: dict[str, list[dict]] = {}
    for item in payload["survey_detail"].get("responses") or []:
        groups.setdefault(item.get("category") or "Uncategorized", []).append(item)
    rows = ""
    for category, items in groups.items():
        rows += f"<tr><td colspan='4' style='font-weight:700;background:#f1f5f9;break-after:avoid'>{category}</td></tr>"
        for item in items:
            average = averages.get(str(item.get("question_number")))
            rows += (f"<tr><td>{_check(item)}</td><td class='num'>{_check_score_badge(item.get('score'))}</td>"
                     f"<td class='num'>{_score(average)}</td><td class='num'>{layout.difference(item.get('score'), average, 2)}</td></tr>")
    return layout.section(
        "Every Check", "The assessor scores each check from 1 to 5. The average of all installations assessed so far is beside it.",
        "<div class='compact'>" + layout.table([("Check", "style='width:66%'"), ("This Job", "class='num'"), ("All Installations", "class='num'"),
                                                ("Difference", "class='num'")], rows) + "</div>"
        if rows else layout.empty("No checks were recorded for this assessment."),
    )


def render_installation_report_html(payload: dict, generated_by: str) -> str:
    payload = escape_report_text(payload)  # everything below works with text that is already escaped
    filters, job = payload.get("filters") or {}, payload.get("survey_detail")
    start, end = filters.get("date_from"), filters.get("date_to")
    if job:
        title = "Single Assessment"
        scope = f"{job.get('customer_name') or 'Customer'} &middot; {job.get('location') or 'Unknown location'} &middot; " \
                f"Work done {job.get('date_work_done') or 'on an unknown date'}"
        sections = [_job_at_a_glance(payload), _follow_up(payload), _all_checks(payload)]
    else:
        # The dashboard also offers dates on the lifetime report, so the title follows the dates and not the type.
        dated = bool(start or end)
        title = "Date Range Summary" if dated else "Lifetime Overview"
        dates = (f"{start} to {end}" if start != end else str(start)) if start and end else (
            f"From {start}" if start else (f"Up to {end}" if end else "All Dates"))
        scope = f"All Installations &middot; {dates}"
        sections = [_summary(payload, dated), _stand_outs(payload), _category_scores(payload, dated), _who_and_for_whom(payload),
                    _trend(payload)]
        if not int((payload.get("summary") or {}).get("total_surveys") or 0):
            sections = [_summary(payload, dated), layout.section("No Assessments", "Nothing was assessed in this period.", "")]
        sections.append(layout.section("About This Report", "How the scores are worked out.", f"<div class='notes'>{METHOD_NOTES}</div>"))
    return layout.page(
        title="CW Seychelles — Installation Report",
        heading=f"Installation Quality Report &mdash; {title}",
        scope=scope,
        generated_by=escape_report_text(str(generated_by)),
        generated_date=datetime.utcnow().strftime("%d %B %Y at %H:%M UTC"),
        sections=sections,
        footer="Installation Quality Programme",
        extra_css=layout.DETAIL_CSS + EXTRA_CSS,
    )
