"""Free text must print literally in every HTML report, whichever field it arrives in."""

from __future__ import annotations

import copy

import pytest

from app.api.installation_surveys import render_installation_report_html
from app.api.mystery_shopper import render_mystery_report_html
from app.api.visits_dashboard import render_report_html

PROBE = "<probe-tag a='1'>"
# Values the renderers branch on; everything else is treated as free text.
CONTROL_KEYS = {"report_type", "action_status", "question_key", "input_type", "period"}

ACTION = {
    "visit_date": "2026-03-01", "business_name": "Alpha", "action_required": "Call back", "action_owner": "Sam",
    "action_timeframe": "<1 month", "action_support_needed": "IT", "action_comments": "Soon", "action_status": "Outstanding",
    "question_number": 5, "question_text": "Question text", "question_score": None, "question_answer": "Maybe",
    "question_verbatim": "Comment",
}
B2B = {
    "filters": {"survey_type": "B2B", "date_from": "2026-03-01", "date_to": "2026-03-31", "business_id": 1},
    "summary": {"total_visits": 1, "total_businesses": 1, "status_counts": {"Approved": 1}},
    "yes_no_comparison": [{"question_number": 4, "question_text": "Yes or no?", "filtered_yes_percent": 100.0}],
    "category_comparison": [{"category": "Service", "selected_average_score": 7.0, "questions": [
        {"question_number": 1, "question_text": "How good?", "average_score": 7.0, "score_max": 10}]}],
    "action_points": [ACTION, {**ACTION, "action_status": "Completed"}],
    "selected_visit_info": {"business_name": "Alpha", "visit_date": "2026-03-01", "account_executive_name": "Ana",
                            "representative_name": "Rep", "edited_by_name": "Ed", "edited_at": "2026-03-02",
                            "team_member_names": ["Tom"]},
    "survey_question_details": [
        {"question_number": 1, "category": "Service", "question_text": "How good?", "score": 7, "score_max": 10, "verbatim": "Fine"},
        {"question_number": 2, "category": "Service", "question_text": "Why?", "score": None, "answer_text": "Because", "verbatim": None}],
    "daily_breakdown": [{"visit_date": "2026-03-01", "visit_count": 1, "avg_score": 7.0}],
    "business_breakdown": [{"business_name": "Alpha", "visit_count": 1, "avg_score": 7.0, "latest_visit_date": "2026-03-01"}],
    "visit_details": [{"visit_date": "2026-03-01", "business_name": "Alpha", "status": "Approved", "avg_score": 7.0}],
    "pending_visits": [{"business_name": "Beta", "visit_date": "2026-03-04", "status": "Pending"}],
}
INSTALLATION = {
    "summary": {"total_surveys": 1, "overall_average_score": 4.0},
    "customer_type_averages": [{"customer_type": "B2B", "average_score": 4.0, "survey_count": 1}],
    "worker_type_averages": [{"worker_type": "Contractor", "average_score": 4.0, "survey_count": 1}],
    "contractor_breakdown": [{"contractor_name": "Acme", "average_score": 4.0, "survey_count": 1}],
    "category_averages": [{"category": "Safety", "average_score": 4.0}],
    "question_averages": [{"question_number": 1, "question_text": "Safe?", "average_score": 4.0}],
    "monthly_trend": [{"period": "2026-03-01", "average_score": 4.0, "survey_count": 1}],
    "scoring_range": "1-5",
}
INSTALLATION_DETAIL = {
    "customer_name": "Jane", "location": "Mahe", "date_work_done": "2026-03-01", "overall_score": 4.0,
    "inspector_name": "Ivy", "customer_type": "B2C", "job_done_by": "Contractor", "contractor_name": "Acme",
    "field_team_members": ["Tom"], "action_points": ["Seal the wall"],
    "responses": [{"question_number": 1, "question_text": "Safe?", "category": "Safety", "score": 4}],
}
MYSTERY_VISIT = {
    "filters": {"report_type": "survey"},
    "selected_visit_info": {"location_name": "Victoria", "visit_date": "2026-03-01", "staff_on_duty": "Ana",
                            "purpose_of_visit": "Bill", "shopper_name": "Sam", "status": "Approved"},
    "survey_question_details": [
        {"question_number": 2001, "question_text": "Clean?", "category": "Store", "score": 1, "score_max": 5, "verbatim": "Dusty",
         "actions": [{"action_required": "Clean", "action_owner": "Sam", "action_timeframe": "<1 month"}]}],
}


def _with(payload, report_type, **summary):
    result = copy.deepcopy(payload)
    result.setdefault("filters", {})["report_type"] = report_type
    result.setdefault("summary", {}).update(summary)
    return result


def _probe(value, key=None):
    if isinstance(value, dict):
        return {k: _probe(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_probe(v, key) for v in value]
    return f"{value}{PROBE}" if isinstance(value, str) and key not in CONTROL_KEYS else value


CASES = {
    "b2b-lifetime": (render_report_html, _with(B2B, "lifetime")),
    "b2b-date": (render_report_html, _with(B2B, "date")),
    "b2b-survey": (render_report_html, _with(B2B, "survey", is_single_visit=True)),
    "b2b-action-points": (render_report_html, _with(B2B, "action_points")),
    "installation-lifetime": (render_installation_report_html, INSTALLATION),
    "installation-survey": (render_installation_report_html, {**INSTALLATION, "survey_detail": INSTALLATION_DETAIL}),
    "mystery-survey": (render_mystery_report_html, MYSTERY_VISIT),
}


@pytest.mark.parametrize("name", CASES)
def test_markup_in_any_text_field_prints_literally(name):
    render, payload = CASES[name]
    html = render(_probe(payload), f"Admin{PROBE}")
    assert "<probe-tag" not in html
    assert "&lt;probe-tag" in html
    assert "&amp;lt;" not in html  # escaped once, not twice


@pytest.mark.parametrize("name", CASES)
def test_rendering_does_not_change_the_payload(name):
    render, payload = CASES[name]
    before = copy.deepcopy(payload)
    render(payload, "Admin")
    assert payload == before  # the export endpoint also returns this payload as JSON


def test_timeframes_keep_their_text_and_order():
    payload = _with(B2B, "action_points")
    payload["action_points"] = [{**ACTION, "action_timeframe": t} for t in (">6 months", "<3 months", "<1 month")]
    html = render_report_html(payload, "Admin")
    positions = [html.index(f">{t}<") for t in ("&lt;1 month", "&lt;3 months", "&gt;6 months")]
    assert positions == sorted(positions)


def test_ordinary_punctuation_is_readable():
    payload = _with(B2B, "action_points")
    payload["action_points"][0]["question_verbatim"] = "R&D said \"it's fine\""
    html = render_report_html(payload, "Admin")
    assert "R&amp;D said &quot;it&#x27;s fine&quot;" in html
