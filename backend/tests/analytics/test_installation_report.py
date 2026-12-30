"""Figures the Installation report export hands to its layout."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.api.installation_surveys import export_installation_report


def survey_id(number):
    return f"00000000-0000-0000-0000-{number:012d}"


@pytest.fixture()
def seeded(db):
    db.execute(text("""CREATE TABLE installation_surveys (
        id UUID PRIMARY KEY, inspector_name TEXT, work_order TEXT, customer_name TEXT, customer_type TEXT, location TEXT,
        date_work_done DATE, job_done_by TEXT, contractor_name TEXT, field_team_members JSONB, action_points JSONB,
        overall_score NUMERIC(10,2), created_at TIMESTAMPTZ DEFAULT NOW())"""))
    db.execute(text("""CREATE TABLE installation_survey_responses (
        id SERIAL PRIMARY KEY, survey_id UUID, question_number INTEGER, question_key TEXT, question_text TEXT, score INTEGER)"""))
    db.execute(text("""CREATE TABLE installation_questions (
        question_number INTEGER, question_key TEXT, category TEXT, question_text TEXT, active BOOLEAN)"""))
    db.execute(text("""INSERT INTO installation_questions VALUES
        (1,'inst_q1','Technical','Q1',true),(2,'inst_q2','Safety','Q2',true)"""))
    for number, day, scores in [(1, "2026-03-05", (5, 3)), (2, "2026-03-20", (2, 2)), (3, "2026-04-02", (3, 3)), (4, "2026-04-09", (4, 5))]:
        db.execute(text("""INSERT INTO installation_surveys
            VALUES (CAST(:id AS uuid),'Ivy',:wo,'Jane','B2B','Mahe',:day,'Contractor','Acme','["Tom"]','["Seal the wall"]',:overall)"""),
                   {"id": survey_id(number), "wo": f"WO-{number}", "day": day, "overall": sum(scores) / 2})
        for question, score in enumerate(scores, 1):
            db.execute(text("""INSERT INTO installation_survey_responses (survey_id, question_number, question_key, question_text, score)
                VALUES (CAST(:id AS uuid),:q,:k,:t,:s)"""),
                       {"id": survey_id(number), "q": question, "k": f"inst_q{question}", "t": f"Q{question}", "s": score})
    from app.core.db_inspect import reset_cache

    reset_cache()


def export(db, **kw):
    response = export_installation_report(
        report_type=kw.pop("report_type", "lifetime"), date_from=kw.pop("date_from", None), date_to=kw.pop("date_to", None),
        survey_id=kw.pop("survey_id", None), download=False, db=db, current_user=SimpleNamespace(name="Admin", email="a@example.com"))
    return {**response["report"], "report_html": response["report_html"]}


def test_good_and_priority_installations_are_counted_at_the_limits(db, seeded):
    # Overall scores 4.0, 2.0, 3.0 and 4.5: 4.0 is good and 3.0 is not a priority.
    assert export(db)["summary"] == {"total_surveys": 4, "overall_average_score": 3.38, "good_surveys": 2, "low_surveys": 1}


def test_a_period_is_compared_with_every_assessment(db, seeded):
    body = export(db, report_type="date", date_from="2026-03-01", date_to="2026-03-31")
    assert body["summary"] == {"total_surveys": 2, "overall_average_score": 3.0, "good_surveys": 1, "low_surveys": 1}
    assert {q["question_number"]: q["average_score"] for q in body["question_averages"]} == {1: 3.5, 2: 2.5}
    assert body["all_time"] == {"overall_average_score": 3.38, "categories": {"Technical": 3.5, "Safety": 3.25},
                                "questions": {"1": 3.5, "2": 3.25}}


def test_the_lifetime_report_has_the_same_all_time_averages(db, seeded):
    assert export(db)["all_time"] == export(db, date_from="2026-04-01")["all_time"]


def test_checks_carry_their_category(db, seeded):
    assert [(q["question_number"], q["category"]) for q in export(db)["question_averages"]] == [(1, "Technical"), (2, "Safety")]


def test_one_assessment_is_compared_with_all_of_them(db, seeded):
    body = export(db, report_type="survey", survey_id=survey_id(2))
    assert body["survey_detail"]["work_order"] == "WO-2"
    assert [r["score"] for r in body["survey_detail"]["responses"]] == [2, 2]
    assert body["all_time"]["questions"] == {"1": 3.5, "2": 3.25}
    assert "WO-2" in body["report_html"] and "1.50 below" in body["report_html"]


def test_an_unknown_assessment_is_not_answered_with_the_lifetime_report(db, seeded):
    with pytest.raises(HTTPException) as error:
        export(db, report_type="survey", survey_id=survey_id(99))
    assert error.value.status_code == 404


def test_a_period_without_assessments_has_no_average(db, seeded):
    body = export(db, date_from="2030-01-01")
    assert body["summary"] == {"total_surveys": 0, "overall_average_score": None, "good_surveys": 0, "low_surveys": 0}
    assert "Nothing was assessed in this period." in body["report_html"]
