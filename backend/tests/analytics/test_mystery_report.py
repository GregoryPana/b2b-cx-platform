"""Mystery Shopper report payload: selected vs lifetime filters, single visit, populations, scales."""

from __future__ import annotations

import pytest
from sqlalchemy import text

import scenarios as S


@pytest.fixture()
def ns(fx):
    return S.seed_two_modules(fx)


def payload(db, report_type="lifetime", location_id=None, visit_id=None, report_date=None, date_from=None, date_to=None):
    from app.api.mystery_shopper import build_mystery_report_payload

    return build_mystery_report_payload(db, report_type, location_id, visit_id, report_date, date_from, date_to)


def by_visit(result):
    return {row["visit_id"]: row for row in result["visit_details"]}


def test_lifetime_inventory_vs_scored_population(db, ns):
    result = payload(db)
    summary = result["summary"]
    # Inventory keeps every status; the scored KPI population is Approved only.
    assert summary["total_visits"] == 7
    assert summary["approved_visits"] == 3
    assert summary["visit_status_counts"] == {"Approved": 3, "Draft": 1, "Pending": 1, "Rejected": 1, "Needs Changes": 1}
    assert summary["total_locations"] == 2
    assert summary["kpi_population"] == "approved_only"
    assert summary["inventory_population"] == "all_statuses"
    assert [r["counts_in_kpis"] for r in result["visit_details"] if r["status"] != "Approved"] == [False] * 4


def test_lifetime_headline_metrics(db, ns):
    metrics = payload(db)["mystery_metrics"]
    assert metrics["selected_nps"] == -33.33 and metrics["overall_nps"] == -33.33
    assert metrics["selected_csat"] == 7.67 and metrics["overall_csat"] == 7.67
    # Overall Experience keeps its existing definition: pooled mean of the three
    # "Overall Experience (CSAT & NPS)" questions (NPS included): (0+7+8 + 4+8+9 + 6+10+9) / 9
    assert metrics["selected_overall_experience"] == 6.78
    # Quality = non-overall questions scored on the 1-5 scale: (3+5+4 + 4+2+4) / 6
    assert metrics["selected_quality"] == 3.67


def test_scales_are_explicit_not_inferred(db, ns):
    metrics = payload(db)["mystery_metrics"]
    assert metrics["scales"] == {
        "nps": "-100..100", "csat": "0-10", "overall_experience": "0-10", "quality": "1-5",
    }
    assert metrics["selected_population"] == "approved_only"


def test_quality_uses_question_scale_not_average_heuristic(db, fx):
    """A 1-5 question averaging above 5.2 is impossible, but a 0-10 non-overall question
    averaging below 5.2 must NOT be classed as 1-5 quality (old heuristic did exactly that)."""
    v = fx.mystery_visit(fx.location("Scale"), "Approved")
    fx.mystery_scores(v, ms_store_cleanliness=4)
    db.execute(text("UPDATE questions SET score_min=0, score_max=10 WHERE question_key='ms_space_comfort'"))
    fx.mystery_answer(v, "ms_space_comfort", 3)  # 0-10 scale value of 3 (< 5.2)
    quality = payload(db)["mystery_metrics"]["selected_quality"]
    assert quality == 4.0


def test_summary_totals_use_authoritative_approved_answers(db, ns):
    summary = payload(db)["summary"]
    # answered rows (score or non-empty text) on Approved visits: m1 8 + m2 7 + m3 7 = 22 ('' waiting excluded)
    assert summary["total_responses"] == 22
    # 0-10 scale answers on Approved visits: 0+4+6 + 7+8+10 + 8+9+9 = 61 over 9 -> 6.78 ; 1-5 scale: 22 / 6 -> 3.67
    assert summary["average_score"] == 6.78
    assert summary["average_score_scale"] == "0-10"
    by_scale = {(s["score_min"], s["score_max"]): (s["average"], s["count"]) for s in summary["average_score_by_scale"]}
    assert by_scale == {(0, 10): (6.78, 9), (1, 5): (3.67, 6)}


def test_visit_details_per_visit_values(db, ns):
    rows = by_visit(payload(db))
    expected = {  # visit -> (status, answered rows, mean of 0-10 answers)
        ns.m1: ("Approved", 8, 3.33), ns.m2: ("Approved", 7, 8.33), ns.m3: ("Approved", 7, 8.67),
        ns.m4: ("Draft", 4, 10.0), ns.m5: ("Pending", 2, 10.0), ns.m6: ("Rejected", 1, 10.0),
        ns.m7: ("Needs Changes", 0, None),
    }
    assert {k: (rows[k]["status"], rows[k]["response_count"], rows[k]["avg_score"]) for k in expected} == expected


def test_location_filter_selected_vs_overall(db, ns):
    result = payload(db, "survey", location_id=ns.l1)
    metrics, summary = result["mystery_metrics"], result["summary"]
    assert summary["total_visits"] == 4  # m1, m2, m4, m7
    assert summary["approved_visits"] == 2
    assert metrics["selected_nps"] == -50.0  # [0, 7]
    assert metrics["selected_csat"] == 7.0  # [4, 6, 8, 10]
    # Lifetime overall stays explicit: all locations, all dates, Approved only
    assert metrics["overall_nps"] == -33.33 and metrics["overall_csat"] == 7.67
    assert metrics["overall_scope"] == "all_locations_all_dates_approved"


def test_date_range_filter(db, ns):
    result = payload(db, "date", date_from="2026-03-06", date_to="2026-03-12")
    assert result["summary"]["total_visits"] == 2 and result["summary"]["approved_visits"] == 2
    assert result["mystery_metrics"]["selected_nps"] == 0.0  # [7, 8]
    assert result["mystery_metrics"]["selected_csat"] == 9.0  # [8, 10, 9, 9]
    assert result["mystery_metrics"]["overall_nps"] == -33.33


def test_report_date_is_a_single_day_window(db, ns):
    result = payload(db, "date", report_date="2026-03-12")
    assert [r["visit_id"] for r in result["visit_details"]] == [ns.m3]
    assert result["mystery_metrics"]["selected_nps"] == 0.0  # single passive (8)
    assert result["mystery_metrics"]["selected_csat"] == 9.0


def test_single_visit_selected_metrics_obey_visit_id(db, ns):
    result = payload(db, "survey", location_id=ns.l1, visit_id=ns.m2)
    summary, metrics = result["summary"], result["mystery_metrics"]
    assert summary["is_single_visit"] is True
    assert summary["total_visits"] == 1 and summary["approved_visits"] == 1
    assert [r["visit_id"] for r in result["visit_details"]] == [ns.m2]
    assert metrics["selected_nps"] == 0.0  # single passive (7): 0% promoters - 0% detractors
    assert metrics["selected_csat"] == 9.0  # (8 + 10) / 2
    assert metrics["selected_overall_experience"] == 8.33  # (7 + 8 + 10) / 3
    assert metrics["overall_nps"] == -33.33  # lifetime overall unchanged
    assert result["analytics_selected"]["nps"]["total_responses"] == 1
    assert result["analytics_selected"]["visits"]["total"] == 1


def test_single_visit_details_come_from_authoritative_table(db, ns):
    db.execute(  # stale mirror value must not be shown
        text("UPDATE b2b_visit_responses SET score = 2 WHERE visit_id = CAST(:v AS uuid) AND question_id = "
             "(SELECT id FROM questions WHERE question_key='ms_recommend_outlet_nps')"),
        {"v": ns.m2},
    )
    result = payload(db, "survey", visit_id=ns.m2)
    rows = {r["question_id"]: r for r in result["survey_question_details"]}
    nps_id = db.execute(text("SELECT id FROM questions WHERE question_key='ms_recommend_outlet_nps'")).scalar()
    assert rows[nps_id]["score"] == 7
    assert len(result["survey_question_details"]) == 7
    assert result["selected_visit_info"]["visit_id"] == ns.m2


def test_single_visit_not_approved_has_inventory_but_no_scored_kpis(db, ns):
    result = payload(db, "survey", visit_id=ns.m4)
    assert result["summary"]["total_visits"] == 1
    assert result["summary"]["approved_visits"] == 0
    assert result["visit_details"][0]["status"] == "Draft"
    assert result["mystery_metrics"]["selected_nps"] is None
    assert result["mystery_metrics"]["selected_csat"] is None
    assert result["summary"]["average_score"] is None


def test_survey_report_without_visit_id_is_not_single_visit(db, ns):
    result = payload(db, "survey", location_id=ns.l2)
    assert result["summary"]["is_single_visit"] is False
    assert result["summary"]["total_visits"] == 3  # L2: m3 Approved, m5 Pending, m6 Rejected


def test_html_report_labels_populations(db, ns):
    from app.api.mystery_shopper import render_mystery_report_html

    html = render_mystery_report_html(payload(db), "tester")
    assert "all statuses" in html.lower()
    assert "approved" in html.lower()
    assert "7.67" in html  # selected CSAT


# ------------------------------------------------- module-consistency & formatting (remediation)
def test_report_ignores_rogue_b2b_question_rows_on_a_mystery_visit(db, fx, ns):
    before = payload(db, "survey", visit_id=ns.m1)
    fx.answer(ns.m1, "q12_overall_satisfaction", 1, table="mystery_shopper_answers")
    fx.answer(ns.m1, "q01_relationship_strength", 1, table="mystery_shopper_answers")
    fx.answer(ns.m1, "q20_comments", None, "rogue", table="mystery_shopper_answers")
    after = payload(db, "survey", visit_id=ns.m1)
    assert after["summary"] == before["summary"]                      # totals, per-scale rows, average_score
    assert after["visit_details"] == before["visit_details"]          # per-visit response_count / avg_score
    assert after["survey_question_details"] == before["survey_question_details"]
    assert after["analytics_selected"] == before["analytics_selected"]


def test_report_scale_rows_use_declared_bounds(db, fx):
    visit = fx.mystery_visit(fx.location("BoundsLoc"), "Approved")
    fx.mystery_scores(visit, nps=9, staff_sat=12, ms_store_cleanliness=4)
    summary = payload(db)["summary"]
    by_scale = {(s["score_min"], s["score_max"]): (s["average"], s["count"]) for s in summary["average_score_by_scale"]}
    assert by_scale == {(0, 10): (9.0, 1), (1, 5): (4.0, 1)}   # 12 on a 0-10 question is not an observation


def test_invalid_visit_id_is_a_400(db, ns):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as err:
        payload(db, "survey", visit_id="not-a-uuid")
    assert err.value.status_code == 400


def test_html_nps_uses_two_decimals_like_the_api(db, ns):
    from app.api.mystery_shopper import render_mystery_report_html

    result = payload(db)
    assert result["mystery_metrics"]["selected_nps"] == -33.33
    html = render_mystery_report_html(result, "tester")
    assert "-33.33" in html and ">-33<" not in html


@pytest.mark.parametrize("value,shown", [(-0.004, "0.00"), (-0.4, "-0.40"), (50, "50.00"), (None, "—")])
def test_html_nps_never_renders_negative_zero(db, ns, value, shown):
    from app.api.mystery_shopper import render_mystery_report_html

    result = payload(db)
    result["mystery_metrics"]["selected_nps"] = value
    html = render_mystery_report_html(result, "tester")
    assert "-0.00" not in html and ">-0<" not in html
    assert f">{shown}<" in html or shown in html


# ------------------------------------------------- report insights (lifetime + single visit)
def _html(result):
    from app.api.mystery_shopper import render_mystery_report_html

    return render_mystery_report_html(result, "tester")


def test_lifetime_insights_match_hand_computed_values(db, ns):
    insights = payload(db)["insights"]
    # 1-5 store answers: (3+4 + 5+2 + 4+4) / 6 = 3.67 ; 0-10 answers: 61 / 9 = 6.78
    assert [(c["category"], c["score_min"], c["score_max"], c["average"], c["count"]) for c in insights["category_scores"]] == [
        ("Store Environment & Comfort", 1, 5, 3.67, 6),
        ("Overall Experience (CSAT & NPS)", 0, 10, 6.78, 9),
    ]
    # Cleanliness (3+5+4)/3 = 4.0 beats comfort (4+2+4)/3 = 3.33; two questions -> one per list, no overlap
    highlights = insights["question_highlights"]
    assert [q["question_key"] for q in highlights["highest"]] == ["ms_store_cleanliness"]
    assert [q["question_key"] for q in highlights["lowest"]] == ["ms_space_comfort"]
    # Greeted within 30 seconds, Approved only: Yes, No, Yes (the Draft "Yes" is excluded)
    assert [(s["yes_count"], s["no_count"], s["total_count"]) for s in insights["service_standards"]] == [(2, 1, 3)]
    assert sorted((w["label"], w["count"], w["percent"]) for w in insights["waiting_time"]) == [
        ("5-10 min", 1, 50.0), ("Under 5 min", 1, 50.0)]
    assert insights["category_comparison"] == [] and insights["recommendation_rating"] is None


def test_lifetime_html_shows_analytics_sections(db, ns):
    html = _html(payload(db))
    for title in ("What Stands Out", "Score by Category", "Service Standards and Speed", "Performance by Location",
                  "Performance by Staff on Duty", "All Visits"):
        assert title in html
    assert "3.67 / 5" in html and "6.78 / 10" in html and "2 of 3" in html
    assert html.index("Victoria</td>") < html.index("Anse Aux Pins</td>")  # 9.0 before 7.0
    assert "How This Visit Compares" not in html and "Points to Follow Up" not in html


def test_lifetime_html_ranks_staff_by_csat_with_visit_counts(db, fx, ns):
    html = _html(payload(db))
    staff = html[html.index("Performance by Staff on Duty"):html.index("All Visits")]
    # Ben: 9.0 over 1 visit ; Ana: 7.0 over 2 visits
    assert staff.index("Ben</td>") < staff.index("9.00") < staff.index("1 visit<") < staff.index("Ana</td>")
    assert staff.index("Ana</td>") < staff.index("7.00") < staff.index("2 visits<")
    assert "15 highest scoring" not in staff
    for n in range(14):  # 16 names in total: analytics returns 15, and the report says so
        fx.mystery_scores(fx.mystery_visit(ns.l1, "Approved", staff=f"Extra {n:02d}"), staff_sat=8)
    assert "Shows the 15 highest scoring names." in _html(payload(db))
    assert "Performance by Staff on Duty" not in _html(payload(db, "survey", visit_id=ns.m2))


def test_location_scope_uses_location_name_and_hides_single_row_ranking(db, ns):
    html = _html(payload(db, "survey", location_id=ns.l1))
    assert "Anse Aux Pins · All Dates" in html
    assert "Performance by Location" not in html
    assert "Performance by Staff on Duty" not in html  # only Ana has Approved visits here


def test_empty_scope_renders_without_insight_sections(db, ns):
    html = _html(payload(db, "date", date_from="2030-01-01"))
    assert "No visits found" in html
    for title in ("What Stands Out", "Score by Category", "Service Standards and Speed", "Performance by Location",
                  "Performance by Staff on Duty"):
        assert title not in html


def test_single_visit_insights_compare_with_all_approved_visits(db, ns):
    result = payload(db, "survey", visit_id=ns.m2)
    insights = result["insights"]
    # m2: (5+2)/2 = 3.5 vs 3.67 ; (7+8+10)/3 = 8.33 vs 6.78
    assert [(c["category"], c["average"], c["overall_average"]) for c in insights["category_comparison"]] == [
        ("Store Environment & Comfort", 3.5, 3.67), ("Overall Experience (CSAT & NPS)", 8.33, 6.78)]
    assert insights["recommendation_rating"] == 7
    html = _html(result)
    assert "7 / 10" in html and "Passive (7–8)" in html
    assert "0 / 1" in html  # the one Yes/No standard was answered No
    assert "0.2 below" in html and "1.5 above" in html  # 3.5-3.7 and 8.3-6.8, as printed
    # A one-visit NPS index and "1 visit / 1 location" cards carry no information.
    assert "NPS — Would Recommend?" not in html and "Locations Covered" not in html


def test_single_visit_follow_up_lists_low_answers_actions_and_comment(db, ns):
    db.execute(
        text("UPDATE mystery_shopper_answers SET verbatim='No seats', actions=CAST(:a AS jsonb) "
             "WHERE visit_id=CAST(:v AS uuid) AND question_id=(SELECT id FROM questions WHERE question_key='ms_space_comfort')"),
        {"v": ns.m2, "a": '[{"action_required": "Add seating", "action_owner": "Facilities", "action_timeframe": "<1 month"}, {"action_required": ""}]'},
    )
    html = _html(payload(db, "survey", visit_id=ns.m2))
    follow_up = html[html.index("Points to Follow Up"):html.index("All Survey Answers")]
    assert "No seats" in follow_up and "2 / 5" in follow_up and "No ✗" in follow_up
    assert "5 / 5" not in follow_up and "8 / 10" not in follow_up
    assert "Add seating" in follow_up and "Facilities" in follow_up and "&lt;1 month" in follow_up
    assert follow_up.count("From Q") == 1  # the blank action is not a row
    clean = _html(payload(db, "survey", visit_id=ns.m3))
    assert "No low scores or missed standards" in clean and "closing comment" in clean and "Great" in clean


def test_unapproved_visit_report_explains_missing_scores(db, ns):
    result = payload(db, "survey", visit_id=ns.m4)
    assert result["insights"]["category_comparison"] == [] and result["insights"]["recommendation_rating"] is None
    html = _html(result)
    assert "not Approved, so it has no scores yet" in html and "How This Visit Compares" not in html


def test_free_text_is_escaped_in_both_reports(db, fx):
    attack = "<img src=x onerror=alert(1)>"
    visit = fx.mystery_visit(fx.location(f"Loc {attack}"), "Approved", staff=attack, purpose=attack)
    fx.mystery_scores(visit, nps=2, ms_store_cleanliness=1, ms_space_comfort=2)
    fx.mystery_answer(visit, "ms_final_comments", None, attack)
    fx.mystery_answer(visit, "ms_waiting_time", None, attack)
    db.execute(
        text("UPDATE mystery_shopper_answers SET verbatim=:t, actions=jsonb_build_array(jsonb_build_object("
             "'action_required', CAST(:t AS text), 'action_owner', CAST(:t AS text))) WHERE visit_id=CAST(:v AS uuid)"),
        {"t": attack, "v": visit},
    )
    db.execute(text("UPDATE mystery_shopper_assessments SET shopper_name=:t WHERE visit_id=CAST(:v AS uuid)"), {"t": attack, "v": visit})
    from app.api.mystery_shopper import render_mystery_report_html

    for result in (payload(db), payload(db, "survey", visit_id=visit)):
        html = render_mystery_report_html(result, attack)
        assert "<img" not in html
        assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_waiting_times_follow_questionnaire_order():
    from app.api.mystery_shopper import order_mystery_choices

    rows = [{"label": "15+ minutes", "count": 3}, {"label": "Legacy", "count": 0}, {"label": "Under 3 minutes", "count": 1}]
    assert [(r["label"], r["percent"]) for r in order_mystery_choices(rows, "ms_waiting_time")] == [
        ("Under 3 minutes", 25.0), ("15+ minutes", 75.0), ("Legacy", 0.0)]
    assert order_mystery_choices([], "ms_waiting_time") == []


@pytest.mark.parametrize("percent,level", [(100, "high"), (80, "high"), (79.99, "mid"), (50, "mid"), (49.99, "low"), (None, "neutral")])
def test_pass_rate_bands_match_the_analytics_page(percent, level):
    from app.api.mystery_shopper import mystery_pass_rate_level

    assert mystery_pass_rate_level(percent) == level
