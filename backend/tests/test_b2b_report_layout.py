"""What the B2B reports say and how they colour it, from hand-made payloads."""

from __future__ import annotations

import re

import pytest

from app.api.visits_dashboard import render_report_html
from app.core.report_layout import BADGE_COLORS, BAR_COLORS, badge

RATING = {"question_number": 13, "question_key": "q12_overall_satisfaction", "question_text": "Overall satisfaction",
          "average_score": 7.0, "overall_average_score": 8.0, "response_count": 3, "score_max": 10}
OTHER_PROVIDERS = {"question_number": 16, "question_key": "q16_other_provider_products", "question_text": "Other providers?",
                   "yes_count": 3, "total_count": 4, "filtered_yes_percent": 75.0, "filtered_no_percent": 25.0,
                   "overall_yes_percent": 50.0}
ACTION = {"business_name": "Alpha", "visit_date": "2026-03-01", "action_required": "Call back", "action_status": "Outstanding",
          "action_timeframe": "<1 month", "question_number": 13, "question_text": "Overall satisfaction",
          "question_score": 7, "question_score_max": 10}


def render(report_type, filters=None, **payload):
    return render_report_html({"filters": {"report_type": report_type, **(filters or {})}, **payload}, "Admin")


def words(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html.split("</style>")[1]).split())


def many_visits(**extra):
    return {
        "summary": {"total_visits": 3, "total_businesses": 2, "status_counts": {"Approved": 2, "Draft": 1}},
        "analytics_comparison": {"csat": {"selected": 79.96, "overall": 60.0}, "nps": {"selected": None, "overall": 10.0}},
        "category_comparison": [{"category": "Category 2: Service", "selected_average_score": 7.0, "questions": [RATING]}],
        "yes_no_comparison": [OTHER_PROVIDERS],
        "action_points": [ACTION, {**ACTION, "action_required": "Old work", "action_status": "Completed"}],
        "business_breakdown": [
            {"business_name": "Alpha", "visit_count": 2, "approved_visit_count": 1, "avg_score": 8.2, "latest_visit_date": "2026-03-01"},
            {"business_name": "Beta", "visit_count": 1, "approved_visit_count": 1, "avg_score": 5.96, "latest_visit_date": "2026-03-02"},
            {"business_name": "Gamma", "visit_count": 1, "approved_visit_count": 0, "avg_score": None}],
        "visit_details": [
            {"visit_date": "2026-03-01", "business_name": "Alpha", "status": "Approved", "avg_score": 8.2},
            {"visit_date": "2026-03-05", "business_name": "Alpha", "status": "Draft", "avg_score": 1.3}],
        **extra,
    }


def single_visit(**extra):
    return {
        "summary": {"is_single_visit": True},
        "selected_visit_info": {"business_name": "Alpha", "visit_date": "2026-03-01", "status": "Approved"},
        "single_visit_scores": {"nps_raw_score": 9, "csat_raw_score": 5},
        "survey_question_details": [
            {**RATING, "score": 5, "input_type": "score", "category": "Category 2: Service", "verbatim": "Slow repairs"},
            {**OTHER_PROVIDERS, "score": None, "answer_text": "Y", "input_type": "yes_no", "category": "Category 4: Competitors"},
            {"question_number": 12, "question_key": "q11_recent_unresolved_issue", "question_text": "Unresolved issue?",
             "answer_text": "Fibre drops", "input_type": "text", "category": "Category 2: Service"},
            {"question_number": 25, "question_key": "q24_comments", "question_text": "Anything else?",
             "answer_text": "None", "input_type": "text", "category": "Category 6: Advocacy"}],
        **extra,
    }


@pytest.mark.parametrize("report_type, extra", [
    ("lifetime", many_visits()), ("date", many_visits()), ("action_points", many_visits()),
    ("survey", single_visit(action_points=[ACTION]))])
def test_answers_beside_actions_use_the_question_scale(report_type, extra):
    text = words(render(report_type, **extra))
    assert "Answer: 7 / 10" in text and "/5" not in text


@pytest.mark.parametrize("report_type, filters, title, scope", [
    ("lifetime", {}, "Lifetime Overview", "All Businesses &middot; All Dates"),
    ("lifetime", {"business_id": 1}, "Lifetime Overview", "Alpha &middot; All Dates"),
    ("date", {"date_from": "2026-03-01", "date_to": "2026-03-31"}, "Date Range Summary", "All Businesses &middot; 2026-03-01 to 2026-03-31"),
    ("action_points", {}, "Action Points", "All Businesses &middot; All Dates")])
def test_title_and_scope_follow_the_report(report_type, filters, title, scope):
    html = render(report_type, filters, **many_visits())
    assert f"B2B Customer Report &mdash; {title}" in html and scope in html


def test_part_reports_show_the_all_time_figures_and_the_full_report_does_not_repeat_itself():
    text = words(render("date", {"date_from": "2026-03-01"}, **many_visits()))
    assert "All time: 60%." in text and "All time 8.0" in text and "All time 50%" in text
    assert "All time" not in words(render("lifetime", **many_visits()))


def test_missing_all_time_figures_are_left_blank_not_zero():
    payload = many_visits(yes_no_comparison=[{**OTHER_PROVIDERS, "overall_yes_percent": None}])
    assert "All time 0%" not in words(render("date", {"date_from": "2026-03-01"}, **payload))


def test_yes_is_coloured_by_what_it_means():
    def bar_color(**item):
        html = render("lifetime", yes_no_comparison=[{**OTHER_PROVIDERS, **item}])
        return re.search(r"width:[\d.]+%;background:#(\w+)", html).group(1)

    assert bar_color() == BAR_COLORS["low"]  # 75% buy elsewhere
    assert bar_color(question_key="q06_regular_updates") == BAR_COLORS["mid"]
    assert bar_color(question_key="q06_regular_updates", filtered_yes_percent=90.0) == BAR_COLORS["high"]
    assert bar_color(question_key="q18_competitor_service_with_cws") == BAR_COLORS["neutral"]
    assert badge("Yes", "low") in render("survey", **single_visit())


def test_colours_match_the_printed_figure():
    html = render("lifetime", **many_visits())
    assert badge("6.0 / 10", "mid") in html  # 5.96 prints as 6.0, so it is not "below 6"
    assert "0 of 2 businesses average below 6." in html
    assert ">80%<" in html  # CSAT of 79.96


def test_only_approved_visits_show_a_score():
    text = words(render("lifetime", **many_visits()))
    assert "2026-03-05 Alpha Draft —" in text and "1.3" not in text
    assert "No approved ratings yet: Gamma." in text
    assert "NPS — Would Recommend? —" in text


def test_lifetime_lists_open_actions_and_counts_completed_ones():
    text = words(render("lifetime", **many_visits()))
    assert "Call back" in text and "Old work" not in text
    assert "1 completed action point not listed here." in text
    assert "Old work Completed" in words(render("action_points", **many_visits()))


def test_single_visit_puts_concerns_first_and_answers_last():
    text = words(render("survey", **single_visit(action_points=[ACTION])))
    order = ["Visit at a Glance", "How This Account Compares", "Points to Follow Up", "What the Customer Told Us", "All Survey Answers"]
    positions = [text.index(title) for title in order]
    assert positions == sorted(positions)
    assert "▼ 3.0 below" in text  # 5 against an average of 8.0
    follow_up = text[positions[2]:positions[3]]
    assert "5 / 10 Slow repairs" in follow_up and "Other providers? Yes" in follow_up
    told_us = text[positions[3]:positions[4]]
    assert "Latest unresolved issue Fibre drops" in told_us and "Final comment" not in told_us


def test_unapproved_single_visit_says_it_is_not_counted():
    visit = {"business_name": "Alpha", "visit_date": "2026-03-01", "status": "Pending"}
    assert "This visit is Pending, so it does not count" in render("survey", **single_visit(selected_visit_info=visit))


@pytest.mark.parametrize("report_type", ["lifetime", "date", "survey", "action_points"])
def test_empty_reports_render(report_type):
    text = words(render(report_type))
    assert "B2B Customer Report" in text and "None" not in text.replace("None recorded", "")


def test_one_set_of_colour_words():
    text = words(render("lifetime", **many_visits()))
    assert all(label in text for label in ("Good (8 or above", "Needs attention (6 to 7.9)", "Priority area (below 6)"))
    assert not any(old in text for old in ("Healthy", "Excellent", "Poor", "Daily Analytics", "Selected Scope"))
    assert set(BADGE_COLORS) == set(BAR_COLORS)
