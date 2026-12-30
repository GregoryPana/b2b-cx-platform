"""What the Installation reports say and how they colour it, from hand-made payloads."""

from __future__ import annotations

import copy
import re

import pytest

from app.api.installation_surveys import render_installation_report_html
from app.core.report_layout import BADGE_COLORS, BAR_COLORS

ROUTING = "Visual inspection confirms cables are neatly routed, clipped evenly."
DROP = "Is the drop cable within installation length standard."
SLACK = "Is there enough cable slack at FDP."
MANY = {
    "filters": {"report_type": "lifetime"},
    "summary": {"total_surveys": 4, "overall_average_score": 3.4, "good_surveys": 1, "low_surveys": 2},
    "all_time": {"overall_average_score": 3.9, "categories": {"Technical": 3.7, "Aesthetic": 4.4}, "questions": {"1": 3.6, "2": 3.8, "5": 4.4}},
    "customer_type_averages": [{"customer_type": "B2B", "average_score": 3.4, "survey_count": 4}],
    "worker_type_averages": [{"worker_type": "Contractor", "average_score": 3.4, "survey_count": 4}],
    "contractor_breakdown": [{"contractor_name": "Acme", "average_score": 4.1, "survey_count": 3},
                             {"contractor_name": "Beta", "average_score": 2.2, "survey_count": 1}],
    "category_averages": [{"category": "Aesthetic", "average_score": 4.25}, {"category": "Technical", "average_score": 2.75}],
    "question_averages": [
        {"question_number": 1, "question_text": DROP, "category": "Technical", "average_score": 2.5, "response_count": 4},
        {"question_number": 2, "question_text": SLACK, "category": "Technical", "average_score": 3.0, "response_count": 4},
        {"question_number": 5, "question_text": ROUTING, "category": "Aesthetic", "average_score": 4.25, "response_count": 4}],
    "monthly_trend": [{"period": "2026-03-01", "average_score": 3.1, "survey_count": 3},
                      {"period": "2026-04-01", "average_score": 3.6, "survey_count": 1}],
}
JOB = {
    "customer_name": "Jane", "customer_type": "B2C", "location": "Mahe", "date_work_done": "2026-03-01", "work_order": "WO-7",
    "job_done_by": "Contractor", "contractor_name": "Acme", "inspector_name": "Ivy", "overall_score": 3.0,
    "field_team_members": ["Tom"], "action_points": ["Seal the wall"],
    "responses": [{"question_number": 1, "question_text": DROP, "category": "Technical", "score": 2},
                  {"question_number": 2, "question_text": SLACK, "category": "Technical", "score": 1},
                  {"question_number": 5, "question_text": ROUTING, "category": "Aesthetic", "score": 5}],
}


def render(**changes):
    return render_installation_report_html({**copy.deepcopy(MANY), **changes}, "Admin")


def single(**changes):
    return render(survey_detail={**JOB, **changes})


def words(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html.split("</style>")[-1]).split())


def part(html, title, end="<div class='section-title'>"):
    return html.split(f"<div class='section-title'>{title}</div>")[1].split(end)[0]


@pytest.mark.parametrize(("filters", "title", "dates"), [
    ({}, "Lifetime Overview", "All Dates"),
    ({"date_from": "2026-03-01", "date_to": "2026-03-31"}, "Date Range Summary", "2026-03-01 to 2026-03-31"),
    ({"date_from": "2026-03-01"}, "Date Range Summary", "From 2026-03-01"),
    ({"date_to": "2026-03-31"}, "Date Range Summary", "Up to 2026-03-31"),
])
def test_the_title_follows_the_dates(filters, title, dates):
    # The dashboard sends dates with the lifetime type too
    text = words(render(filters={"report_type": "lifetime", **filters}))
    assert title in text and dates in text


def test_shares_are_of_the_assessments_in_the_report():
    text = words(render())
    assert "25% 1 of 4 scored 4 or above overall." in text
    assert "50% 2 of 4 scored below 3 overall." in text


def test_what_stands_out():
    text = words(part(render(), "What Stands Out"))
    assert "Highest rated check Q5 Cable routing and tidiness 4.25 / 5" in text
    assert "Lowest rated check Q1 Drop cable length 2.50 / 5" in text
    assert "Lowest rated contractor Beta, from 1 assessment 2.20 / 5" in text
    assert "Apr 2026: ▲ 0.50 above Mar 2026, from 1 assessment 3.60 / 5" in text


def test_checks_are_listed_in_the_order_they_are_made():
    scores = words(part(render(), "Score by Category and Check"))
    assert scores.index("Technical") < scores.index("Q1") < scores.index("Q2") < scores.index("Aesthetic") < scores.index("Q5")


def test_a_category_with_one_check_does_not_repeat_its_average():
    scores = words(part(render(), "Score by Category and Check"))
    assert "Technical 2.75 average" in scores
    assert scores.count("4.25") == 1


def test_only_a_dated_report_is_compared_with_all_time():
    assert "All time" not in words(render())
    dated = words(render(filters={"date_from": "2026-03-01"}))
    assert "All time: 3.90." in dated and "All time 3.60" in dated and "All time 3.70" in dated


@pytest.mark.parametrize(("score", "level"), [(4.0, "high"), (3.996, "high"), (3.99, "mid"), (3.0, "mid"), (2.996, "mid"), (2.99, "low")])
def test_colours_follow_the_printed_score(score, level):
    checks = [{**MANY["question_averages"][0], "average_score": score}]
    assert f"#{BAR_COLORS[level]}" in part(render(question_averages=checks), "Score by Category and Check")


def test_the_trend_shows_the_latest_twelve_months():
    months = [{"period": f"{2025 + n // 12}-{n % 12 + 1:02d}-01", "average_score": 3.0, "survey_count": 1} for n in range(14)]
    trend = words(part(render(monthly_trend=months), "Monthly Trend"))
    assert "Shows the latest 12 months." in trend
    assert "Feb 2025" not in trend and "Mar 2025" in trend and "Feb 2026" in trend


def test_one_month_is_not_a_trend():
    html = render(monthly_trend=MANY["monthly_trend"][:1])
    assert "Monthly Trend" not in html and "Latest month" not in html


def test_an_empty_period_says_so():
    text = words(render(summary={"total_surveys": 0, "overall_average_score": None, "good_surveys": 0, "low_surveys": 0}))
    assert "Nothing was assessed in this period." in text
    assert "0%" not in text and "Score by Category" not in text


def test_single_assessment_facts_and_results():
    text = words(single())
    assert "Work Order WO-7" in text
    assert "3.00 / 5 Average of all checks. All-installation average 3.90." in text
    assert "Good Checks 1 / 3" in text and "Low Checks 2" in text


def test_the_lowest_checks_and_the_action_points_come_first():
    follow_up = words(part(single(), "Points to Follow Up"))
    assert follow_up.index("Q2 Cable slack at the FDP 1 / 5") < follow_up.index("Q1 Drop cable length 2 / 5") < follow_up.index("Seal the wall")
    assert "Q5" not in follow_up


def test_every_check_is_compared_with_all_installations():
    checks = part(single(), "Every Check", "<div class='ftr'>")
    assert "2 / 5 3.60 ▼ 1.60 below" in words(checks) and "5 / 5 4.40 ▲ 0.60 above" in words(checks)
    assert DROP in checks  # the full wording stays in the report
    assert f"#{BADGE_COLORS['low'][0]}" in checks and f"#{BADGE_COLORS['high'][0]}" in checks


def test_nothing_to_follow_up_is_said_plainly():
    text = words(single(action_points=[], responses=JOB["responses"][2:]))
    assert "No check scored 1 or 2." in text and "No action points were recorded." in text


def test_an_assessment_without_checks():
    text = words(single(responses=[], overall_score=None))
    assert "No checks were recorded for this assessment." in text and "No check scored 1 or 2." not in text


def test_a_check_without_a_short_name_shows_its_wording():
    text = words(single(responses=[{"question_number": 9, "question_text": "Is the label fixed?", "category": None, "score": 2}]))
    assert "Q9 Is the label fixed? 2 / 5" in text and "Uncategorized" in text
