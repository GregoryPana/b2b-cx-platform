from datetime import datetime, timedelta
import html as html_lib
import json
import os
import re
import smtplib
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.answer_validity import require_valid_completion, require_visit_state, answer_is_valid
from ..core.auth.dependencies import require_roles, get_current_user
from ..core.auth.entra import AuthUser
from ..core.database import get_db
from .visits_dashboard import resolve_actor_user_id

router = APIRouter(prefix="/mystery-shopper", tags=["mystery-shopper"])

MYSTERY_REPORT_TYPE_LABELS = {
    "survey": "selected-location-report",
    "date": "date-range-report",
    "lifetime": "lifetime-overview-report",
}


def _slug_filename_part(value: str | None, fallback: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return cleaned or fallback


def _mystery_scope_label(payload: dict[str, Any]) -> str:
    selected_visit = payload.get("selected_visit_info") or {}
    if selected_visit.get("location_name"):
        return _slug_filename_part(str(selected_visit.get("location_name")), "selected-location")
    locations = {str(item.get("location_name") or "").strip() for item in payload.get("visit_details") or [] if item.get("location_name")}
    if len(locations) == 1:
        return _slug_filename_part(next(iter(locations)), "selected-location")
    filters = payload.get("filters") or {}
    if filters.get("location_id") is not None:
        return f"location-{filters.get('location_id')}"
    return "all-locations"


def _mystery_date_label(payload: dict[str, Any]) -> str:
    filters = payload.get("filters") or {}
    selected_visit = payload.get("selected_visit_info") or {}
    generated = datetime.utcnow().date().isoformat()
    if selected_visit.get("visit_date"):
        return _slug_filename_part(str(selected_visit.get("visit_date")), generated)
    if filters.get("report_date"):
        return _slug_filename_part(str(filters.get("report_date")), generated)
    if filters.get("date_from") and filters.get("date_to"):
        return f"{_slug_filename_part(str(filters.get('date_from')), 'from')}-to-{_slug_filename_part(str(filters.get('date_to')), 'to')}"
    if filters.get("date_from"):
        return f"from-{_slug_filename_part(str(filters.get('date_from')), 'from')}"
    if filters.get("date_to"):
        return f"through-{_slug_filename_part(str(filters.get('date_to')), 'to')}"
    return f"generated-{generated}"


def build_mystery_report_filename(payload: dict[str, Any], extension: str) -> str:
    filters = payload.get("filters") or {}
    report_type = MYSTERY_REPORT_TYPE_LABELS.get(str(filters.get("report_type") or "lifetime"), "report")
    generated = datetime.utcnow().date().isoformat()
    return f"cwscx-mystery-shopper-{report_type}-{_mystery_scope_label(payload)}-{_mystery_date_label(payload)}-generated-{generated}.{extension}"


class LocationCreate(BaseModel):
    name: str


class LocationUpdate(BaseModel):
    name: str | None = None
    active: bool | None = None


class PurposeCreate(BaseModel):
    name: str


class PurposeUpdate(BaseModel):
    name: str | None = None
    active: bool | None = None


class MysteryVisitCreate(BaseModel):
    location_id: int
    representative_id: int | None = None
    created_by: int | None = None
    visit_date: str
    visit_type: str = "Planned"
    visit_time: str
    purpose_of_visit: str
    staff_on_duty: str
    shopper_name: str


class MysteryHeaderUpdate(BaseModel):
    location_id: int
    visit_time: str
    purpose_of_visit: str
    staff_on_duty: str
    shopper_name: str


class MysteryResponsePayload(BaseModel):
    question_id: int
    score: int | None = None
    answer_text: str | None = None
    verbatim: str | None = None
    actions: list[Any] = []


class MysteryReportEmailRequest(BaseModel):
    to: list[str]
    subject: str | None = None
    report_type: str | None = "lifetime"
    location_id: int | None = None
    visit_id: str | None = None
    report_date: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    message: str | None = None


from ..core.db_inspect import has_column, has_table  # noqa: E402  (replaces local helpers)


def get_response_table(db: Session) -> str | None:
    if has_table(db, "b2b_visit_responses"):
        return "b2b_visit_responses"
    if has_table(db, "responses"):
        return "responses"
    return None


def get_mystery_answer_table(db: Session) -> str | None:
    return "mystery_shopper_answers" if has_table(db, "mystery_shopper_answers") else None


def _require_mystery_visit(db: Session, visit_id: str) -> int:
    survey_type_id = _ensure_mystery_shopper_schema(db)
    exists = db.execute(
        text("SELECT 1 FROM visits WHERE id = :visit_id AND survey_type_id = :survey_type_id LIMIT 1"),
        {"visit_id": visit_id, "survey_type_id": survey_type_id},
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Visit not found")
    return survey_type_id


def _require_mystery_question(db: Session, question_id: int, survey_type_id: int | None = None) -> int:
    survey_type_id = survey_type_id or _ensure_mystery_shopper_schema(db)
    exists = db.execute(
        text("SELECT 1 FROM questions WHERE id = :question_id AND survey_type_id = :survey_type_id LIMIT 1"),
        {"question_id": question_id, "survey_type_id": survey_type_id},
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Question not found")
    return survey_type_id


def resolve_mystery_actor_user_id(db: Session, current_user: AuthUser) -> int:
    return int(resolve_actor_user_id(db, current_user))


def ensure_mystery_visit_access(db: Session, visit_id: str, current_user: AuthUser) -> None:
    survey_type_id = _ensure_mystery_shopper_schema(db)
    if current_user.has_any_role(("MYSTERY_ADMIN",)):
        visit_exists = db.execute(
            text(
                """
                SELECT 1
                FROM visits
                WHERE id = :visit_id
                  AND survey_type_id = :survey_type_id
                LIMIT 1
                """
            ),
            {"visit_id": visit_id, "survey_type_id": survey_type_id},
        ).scalar()
        if not visit_exists:
            raise HTTPException(status_code=404, detail="Visit not found")
        return
    actor_user_id = resolve_mystery_actor_user_id(db, current_user)
    visit_row = db.execute(
        text(
            """
            SELECT representative_id
            FROM visits
            WHERE id = :visit_id
              AND survey_type_id = :survey_type_id
            LIMIT 1
            """
        ),
        {"visit_id": visit_id, "survey_type_id": survey_type_id},
    ).fetchone()
    if not visit_row:
        raise HTTPException(status_code=404, detail="Visit not found")
    if int(visit_row[0] or 0) != actor_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this draft")


def upsert_mystery_answer(
    db: Session,
    visit_id: str,
    question_id: int,
    score: int | None,
    answer_text: str | None,
    verbatim: str | None,
    actions: list[Any] | None,
) -> None:
    mystery_answer_table = get_mystery_answer_table(db)
    if not mystery_answer_table:
        return

    db.execute(
        text(
            """
            INSERT INTO mystery_shopper_answers (visit_id, question_id, score, answer_text, verbatim, actions)
            VALUES (:visit_id, :question_id, :score, :answer_text, :verbatim, CAST(:actions AS jsonb))
            ON CONFLICT (visit_id, question_id) DO UPDATE SET
                score = EXCLUDED.score,
                answer_text = EXCLUDED.answer_text,
                verbatim = EXCLUDED.verbatim,
                actions = EXCLUDED.actions,
                updated_at = NOW()
            """
        ),
        {
            "visit_id": visit_id,
            "question_id": question_id,
            "score": score,
            "answer_text": answer_text,
            "verbatim": verbatim,
            "actions": json.dumps(actions or []),
        },
    )


def normalize_actions_value(value: Any) -> list[Any]:
    if not value:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


def validate_mystery_response(question_row: Any, payload: MysteryResponsePayload) -> None:
    question = dict(question_row._mapping) if hasattr(question_row, "_mapping") else dict(question_row)
    if not question["is_mandatory"] and payload.score is None and not (payload.answer_text or "").strip():
        return
    if not answer_is_valid(question, payload.score, payload.answer_text):
        raise HTTPException(status_code=400, detail="Answer is missing, invalid, or outside declared bounds")


MYSTERY_METRIC_THRESHOLDS = {
    # metric key -> (green at or above, amber at or above); anything lower is red.
    # Shared with the dashboard via backend/tests/analytics/metric_threshold_contract.json.
    "mystery_nps": (50.0, 0.0),
    "mystery_csat": (8.0, 6.0),
    "mystery_overall_experience": (8.0, 6.0),
    "mystery_quality": (4.0, 3.0),
}
MYSTERY_METRIC_SCALES = {
    "nps": "-100..100",
    "csat": "0-10",
    "overall_experience": "0-10",
    "quality": "1-5",
}


def _mystery_level(metric: str, value: Any) -> str:
    if value is None:
        return "neutral"
    good_at, warn_at = MYSTERY_METRIC_THRESHOLDS[metric]
    number = float(value)
    return "high" if number >= good_at else ("mid" if number >= warn_at else "low")


def mystery_nps_level(value: Any) -> str:
    return _mystery_level("mystery_nps", value)


def mystery_csat_level(value: Any) -> str:
    return _mystery_level("mystery_csat", value)


def mystery_overall_experience_level(value: Any) -> str:
    return _mystery_level("mystery_overall_experience", value)


def mystery_quality_level(value: Any) -> str:
    return _mystery_level("mystery_quality", value)


MYSTERY_CATEGORY_ORDER = [
    "External Environment & First Impression",
    "Store Environment & Comfort",
    "Staff Appearance & Professionalism",
    "Customer Service Interaction",
    "Time & Efficiency",
    "Overall Experience (CSAT & NPS)",
]
# Same bands as the "Pass Rate" chart on the dashboard analytics page.
MYSTERY_PASS_RATE_THRESHOLDS = (80.0, 50.0)
MYSTERY_REPORT_HIGHLIGHT_LIMIT = 3


def mystery_pass_rate_level(percent: Any) -> str:
    if percent is None:
        return "neutral"
    good_at, warn_at = MYSTERY_PASS_RATE_THRESHOLDS
    return "high" if float(percent) >= good_at else ("mid" if float(percent) >= warn_at else "low")


def _valid_question_averages(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Question averages that have ratings and sit inside their declared scale."""
    valid = []
    for item in items:
        low, high, average = item.get("score_min"), item.get("score_max"), item.get("average_score")
        if low is None or high is None or high <= low or average is None:
            continue
        if low <= average <= high and int(item.get("response_count") or 0) > 0:
            valid.append(item)
    return valid


def rollup_mystery_categories(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Answer-weighted mean per category and exact declared scale.

    Mirrors ``buildMysteryCategoryRollup`` on the analytics page: scales are never mixed or normalized.
    """
    groups: dict[tuple[str, Any, Any], list[float]] = {}
    for item in _valid_question_averages(items):
        key = (str(item.get("category") or "Uncategorized"), item["score_min"], item["score_max"])
        totals = groups.setdefault(key, [0.0, 0])
        totals[0] += float(item["average_score"]) * int(item["response_count"])
        totals[1] += int(item["response_count"])

    def rank(key: tuple[str, Any, Any]) -> tuple[Any, ...]:
        order = MYSTERY_CATEGORY_ORDER
        return (order.index(key[0]) if key[0] in order else len(order), key)

    return [
        {
            "category": key[0],
            "score_min": key[1],
            "score_max": key[2],
            "average": round(groups[key][0] / groups[key][1], 2),
            "count": int(groups[key][1]),
        }
        for key in sorted(groups, key=rank)
    ]


def rank_mystery_questions(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Highest and lowest rated 1-5 questions; one scale only, and never the same question in both lists."""
    ranked = sorted(
        (item for item in _valid_question_averages(items) if item["score_min"] == 1 and item["score_max"] == 5),
        key=lambda item: (-float(item["average_score"]), int(item.get("question_number") or 0)),
    )
    size = min(MYSTERY_REPORT_HIGHLIGHT_LIMIT, len(ranked) // 2)
    return {"highest": ranked[:size], "lowest": ranked[::-1][:size]}


def order_mystery_choices(rows: list[dict[str, Any]], question_key: str) -> list[dict[str, Any]]:
    """Distribution rows in questionnaire order (shortest wait first) with their share of answers."""
    question = next((q for q in MYSTERY_SHOPPER_QUESTIONS if q["question_key"] == question_key), None)
    choices = json.loads((question or {}).get("choices") or "[]")
    total = sum(int(row.get("count") or 0) for row in rows)
    ordered = sorted(rows, key=lambda row: choices.index(row["label"]) if row["label"] in choices else len(choices))
    return [
        {"label": row["label"], "count": int(row["count"] or 0), "percent": round(int(row["count"] or 0) / total * 100, 1)}
        for row in ordered
        if total
    ]


def compare_mystery_categories(
    selected: list[dict[str, Any]], overall: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Selected-visit category means beside the all-visit means, matched on the same declared scale."""
    overall_by_key = {(row["category"], row["score_min"], row["score_max"]): row["average"] for row in overall}
    compared = []
    for row in selected:
        key = (row["category"], row["score_min"], row["score_max"])
        compared.append({**row, "overall_average": overall_by_key.get(key)})
    return compared


def build_mystery_report_payload(
    db: Session,
    report_type: str | None,
    location_id: int | None,
    visit_id: str | None,
    report_date: str | None,
    date_from: str | None,
    date_to: str | None,
) -> dict[str, Any]:
    """Build the Mystery Shopper report payload.

    Populations (see docs/testing/ANALYTICS_CALCULATION_ASSURANCE.md):
    * ``visit_details`` / ``summary.total_visits`` / ``summary.visit_status_counts`` are the
      selected-scope *inventory* and include every status.
    * every score metric (NPS, CSAT, Overall Experience, Quality, ``summary.average_score``,
      ``summary.total_responses``) is the *Approved-only* population, read from the
      authoritative ``mystery_shopper_answers`` table.
    * ``overall_*`` metrics are lifetime: all locations, all dates, Approved only.
    """
    from ..routers.analytics import (
        get_comprehensive_analytics,
        get_question_averages,
        get_yes_no_question_analytics,
    )

    if visit_id:
        try:
            visit_id = str(uuid.UUID(str(visit_id)))
        except ValueError:
            raise HTTPException(status_code=400, detail="visit_id must be a valid UUID")

    survey_type_id = _ensure_mystery_shopper_schema(db)
    if visit_id:
        owning_visit = db.execute(
            text("SELECT survey_type_id FROM visits WHERE id = :visit_id"),
            {"visit_id": visit_id},
        ).first()
        if owning_visit is None or owning_visit[0] != survey_type_id:
            raise HTTPException(status_code=400, detail="visit does not belong to Mystery Shopper")
    answer_table = get_mystery_answer_table(db)
    if not answer_table:
        raise HTTPException(status_code=500, detail="Mystery Shopper answers table not found")

    normalized_report_type = (report_type or "lifetime").strip().lower()
    if normalized_report_type not in {"lifetime", "survey", "date"}:
        normalized_report_type = "lifetime"

    effective_date_from = date_from
    effective_date_to = date_to
    if report_date:
        effective_date_from = report_date
        effective_date_to = report_date

    is_single_visit = normalized_report_type == "survey" and bool(visit_id)
    scoped_visit_id = visit_id if is_single_visit else None

    where_clauses = ["v.survey_type_id = :survey_type_id"]
    params: dict[str, Any] = {"survey_type_id": survey_type_id}
    if location_id is not None:
        where_clauses.append("m.location_id = :location_id")
        params["location_id"] = location_id
    if scoped_visit_id:
        where_clauses.append("v.id = :scoped_visit_id")
        params["scoped_visit_id"] = scoped_visit_id
    if effective_date_from:
        where_clauses.append("v.visit_date >= :date_from")
        params["date_from"] = effective_date_from
    if effective_date_to:
        where_clauses.append("v.visit_date <= :date_to")
        params["date_to"] = effective_date_to
    where_sql = " AND ".join(where_clauses)

    # Inventory: every status. Per-visit figures come from the authoritative answers table;
    # avg_score is the mean of the 0-10 scale answers only (never mixed with 1-5 answers).
    visit_rows = db.execute(
        text(
            f"""
            SELECT
                v.id,
                l.id AS location_id,
                l.name AS location_name,
                v.visit_date,
                v.status,
                m.visit_time,
                m.purpose_of_visit,
                m.staff_on_duty,
                m.shopper_name,
                COUNT(CASE WHEN q.id IS NOT NULL AND (r.score IS NOT NULL OR COALESCE(r.answer_text, '') <> '') THEN 1 END) AS response_count,
                AVG(CASE WHEN q.input_type = 'score' AND q.score_min = 0 AND q.score_max = 10 AND r.score BETWEEN 0 AND 10 THEN r.score END)::float AS average_score
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN mystery_shopper_locations l ON l.id = m.location_id
            LEFT JOIN {answer_table} r ON r.visit_id = v.id
            LEFT JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
            WHERE {where_sql}
            GROUP BY v.id, l.id, l.name, v.visit_date, v.status, m.visit_time, m.purpose_of_visit, m.staff_on_duty, m.shopper_name
            ORDER BY v.visit_date DESC, m.visit_time DESC NULLS LAST, v.id DESC
            """
        ),
        params,
    ).mappings().all()

    approved_rows = [row for row in visit_rows if str(row["status"]) == "Approved"]
    total_visits = len(visit_rows)
    total_locations = len({row["location_id"] for row in visit_rows if row["location_id"] is not None})
    total_responses = sum(int(row["response_count"] or 0) for row in approved_rows)
    status_order = ["Approved", "Pending", "Draft", "Needs Changes", "Rejected"]
    status_counts: dict[str, int] = {}
    for row in visit_rows:
        status_counts[str(row["status"])] = status_counts.get(str(row["status"]), 0) + 1
    visit_status_counts = {k: status_counts[k] for k in status_order if k in status_counts}
    visit_status_counts.update({k: v for k, v in status_counts.items() if k not in visit_status_counts})

    scale_rows = db.execute(
        text(
            f"""
            SELECT q.score_min, q.score_max, AVG(r.score)::float AS average, COUNT(r.score) AS count
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN {answer_table} r ON r.visit_id = v.id
            JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
            WHERE {where_sql}
              AND v.status = 'Approved'
              AND q.input_type = 'score'
              AND r.score IS NOT NULL
              AND r.score BETWEEN COALESCE(q.score_min, 0) AND COALESCE(q.score_max, 10)
            GROUP BY q.score_min, q.score_max
            ORDER BY q.score_max DESC, q.score_min
            """
        ),
        params,
    ).mappings().all()
    average_score_by_scale = [
        {
            "score_min": row["score_min"],
            "score_max": row["score_max"],
            "average": round(float(row["average"]), 2),
            "count": int(row["count"] or 0),
        }
        for row in scale_rows
    ]
    zero_to_ten = next((s for s in average_score_by_scale if s["score_min"] == 0 and s["score_max"] == 10), None)
    average_score = zero_to_ten["average"] if zero_to_ten else None

    location_filter = str(location_id) if location_id is not None else None
    analytics_selected = get_comprehensive_analytics(
        survey_type="Mystery Shopper",
        mystery_location_ids=location_filter,
        date_from=effective_date_from,
        date_to=effective_date_to,
        visit_id=scoped_visit_id,
        db=db,
    )
    analytics_overall = get_comprehensive_analytics(survey_type="Mystery Shopper", db=db)
    question_averages_selected = get_question_averages(
        survey_type="Mystery Shopper",
        mystery_location_ids=location_filter,
        date_from=effective_date_from,
        date_to=effective_date_to,
        visit_id=scoped_visit_id,
        db=db,
    )

    yes_no_items = [
        item
        for item in get_yes_no_question_analytics(
            survey_type="Mystery Shopper",
            mystery_location_ids=location_filter,
            date_from=effective_date_from,
            date_to=effective_date_to,
            visit_id=scoped_visit_id,
            db=db,
        ).get("items") or []
        if item["total_count"] > 0
    ]

    has_question_number = has_column(db, "questions", "question_number")
    question_number_select = "q.question_number" if has_question_number else "q.id"

    def weighted_average(items: list[dict[str, Any]]) -> float | None:
        score_sum = 0.0
        count_sum = 0
        for item in items:
            score = float(item.get("average_score") or 0.0)
            count = int(item.get("response_count") or 0)
            if count <= 0:
                continue
            score_sum += score * count
            count_sum += count
        return round(score_sum / count_sum, 2) if count_sum else None

    question_items = list(question_averages_selected.get("items") or [])

    def is_overall_experience(item: dict[str, Any]) -> bool:
        return "overall experience" in str(item.get("category") or "").lower()

    # Pool only declared compatible scales, never infer a scale from observed scores.
    # The recommendation rating is included in Overall Experience, not the NPS index.
    overall_experience_avg = weighted_average([
        item for item in question_items
        if is_overall_experience(item) and item.get("score_min") == 0 and item.get("score_max") == 10
    ])
    quality_avg = weighted_average([
        item for item in question_items
        if not is_overall_experience(item) and item.get("score_min") == 1 and item.get("score_max") == 5
    ])

    selected_mystery = analytics_selected.get("mystery_shopper") or {}
    category_scores = rollup_mystery_categories(question_items)
    insights: dict[str, Any] = {
        "category_scores": category_scores,
        "question_highlights": rank_mystery_questions(question_items),
        "service_standards": yes_no_items,
        "waiting_time": order_mystery_choices(
            selected_mystery.get("waiting_time_distribution") or [], "ms_waiting_time"),
        "service_completion": order_mystery_choices(
            selected_mystery.get("service_completion_distribution") or [], "ms_service_completion_time"),
        "category_comparison": [],
        "recommendation_rating": None,
    }
    if is_single_visit:
        # Benchmark = every approved visit (all locations, all dates), the same scope as the ``overall_*`` metrics.
        overall_items = list(get_question_averages(survey_type="Mystery Shopper", db=db).get("items") or [])
        insights["category_comparison"] = compare_mystery_categories(
            category_scores, rollup_mystery_categories(overall_items))
        # One visit has one recommendation answer: report the rating itself, not an NPS index of one.
        insights["recommendation_rating"] = next(
            (int(item["average_score"]) for item in _valid_question_averages(question_items)
             if item.get("question_key") == "ms_recommend_outlet_nps"
             and item["score_min"] == 0 and item["score_max"] == 10),
            None,
        )

    selected_visit_info = None
    survey_question_details: list[dict[str, Any]] = []
    if normalized_report_type == "survey" and visit_id:
        detail = db.execute(
            text(
                """
                SELECT
                    v.id,
                    l.name AS location_name,
                    v.visit_date,
                    v.status,
                    m.visit_time,
                    m.purpose_of_visit,
                    m.staff_on_duty,
                    m.shopper_name,
                    v.submitted_by_name,
                    v.submitted_by_email,
                    v.submitted_at
                FROM visits v
                JOIN mystery_shopper_assessments m ON m.visit_id = v.id
                JOIN mystery_shopper_locations l ON l.id = m.location_id
                WHERE v.id = :visit_id
                  AND v.survey_type_id = :survey_type_id
                LIMIT 1
                """
            ),
            {"visit_id": visit_id, "survey_type_id": survey_type_id},
        ).mappings().first()
        if detail:
            selected_visit_info = {
                "visit_id": str(detail["id"]),
                "location_name": detail["location_name"],
                "business_name": detail["location_name"],
                "visit_date": detail["visit_date"].isoformat() if detail["visit_date"] else None,
                "status": detail["status"],
                "visit_time": detail["visit_time"],
                "purpose_of_visit": detail["purpose_of_visit"],
                "staff_on_duty": detail["staff_on_duty"],
                "shopper_name": detail["shopper_name"],
                "submitted_by_name": detail["submitted_by_name"],
                "submitted_by_email": detail["submitted_by_email"],
                "submitted_at": detail["submitted_at"].isoformat() if detail["submitted_at"] else None,
            }

        qrows = db.execute(
            text(
                f"""
                SELECT
                    q.id AS question_id,
                    {question_number_select} AS question_number,
                    q.question_key,
                    q.category,
                    q.question_text,
                    q.input_type,
                    q.score_min,
                    q.score_max,
                    r.score,
                    r.answer_text,
                    r.verbatim,
                    r.actions
                FROM {answer_table} r
                JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
                JOIN visits v ON v.id = r.visit_id AND v.survey_type_id = :survey_type_id
                WHERE r.visit_id = :visit_id
                ORDER BY {question_number_select}, q.id
                """
            ),
            {"visit_id": visit_id, "survey_type_id": survey_type_id},
        ).mappings().all()
        survey_question_details = [
            {**dict(row), "actions": normalize_actions_value(row["actions"])} for row in qrows
        ]

    return {
        "filters": {
            "report_type": normalized_report_type,
            "location_id": location_id,
            "visit_id": visit_id,
            "report_date": report_date,
            "date_from": effective_date_from,
            "date_to": effective_date_to,
        },
        "summary": {
            "total_visits": total_visits,
            "total_locations": total_locations,
            "total_responses": total_responses,
            "average_score": average_score,
            "average_score_scale": "0-10",
            "average_score_by_scale": average_score_by_scale,
            "approved_visits": len(approved_rows),
            "visit_status_counts": visit_status_counts,
            "inventory_population": "all_statuses",
            "kpi_population": "approved_only",
            "is_single_visit": is_single_visit,
        },
        "mystery_metrics": {
            "selected_nps": (analytics_selected.get("nps") or {}).get("nps"),
            "overall_nps": (analytics_overall.get("nps") or {}).get("nps"),
            "selected_csat": (analytics_selected.get("mystery_shopper") or {}).get("csat_average"),
            "overall_csat": (analytics_overall.get("mystery_shopper") or {}).get("csat_average"),
            "selected_overall_experience": overall_experience_avg,
            "selected_quality": quality_avg,
            "scales": dict(MYSTERY_METRIC_SCALES),
            "selected_population": "approved_only",
            "overall_scope": "all_locations_all_dates_approved",
        },
        "insights": insights,
        "analytics_selected": analytics_selected,
        "analytics_overall": analytics_overall,
        "selected_visit_info": selected_visit_info,
        "survey_question_details": survey_question_details,
        "visit_details": [
            {
                "visit_id": str(row["id"]),
                "visit_date": row["visit_date"].isoformat() if row["visit_date"] else None,
                "status": row["status"],
                "counts_in_kpis": str(row["status"]) == "Approved",
                "location_id": row["location_id"],
                "location_name": row["location_name"],
                "visit_time": row["visit_time"],
                "purpose_of_visit": row["purpose_of_visit"],
                "staff_on_duty": row["staff_on_duty"],
                "shopper_name": row["shopper_name"],
                "response_count": int(row["response_count"] or 0),
                "avg_score": round(float(row["average_score"]), 2) if row["average_score"] is not None else None,
            }
            for row in visit_rows
        ],
    }


def render_mystery_report_html(payload: dict[str, Any], generated_by: str) -> str:  # noqa: C901
    filters = payload.get("filters", {}) or {}
    summary = payload.get("summary", {}) or {}
    metrics = payload.get("mystery_metrics", {}) or {}
    insights = payload.get("insights", {}) or {}
    selected_visit_info = payload.get("selected_visit_info") or {}
    visit_details = payload.get("visit_details") or []
    survey_question_details = payload.get("survey_question_details") or []
    is_visit_report = bool(selected_visit_info)

    def _esc(value: Any) -> str:
        # Shopper comments, names and lookups are free text: never let them become report markup.
        return html_lib.escape(str(value))

    REPORT_TYPE_LABELS_HUMAN = {
        "lifetime": "Lifetime Overview",
        "survey": "Single Visit Detail",
        "date": "Date Range Summary",
    }
    report_type_label = REPORT_TYPE_LABELS_HUMAN.get(str(filters.get("report_type") or "lifetime"), "Report")
    generated_date = datetime.utcnow().strftime("%d %B %Y at %H:%M UTC")

    scope_parts = []
    if selected_visit_info.get("location_name"):
        scope_parts.append(selected_visit_info["location_name"])
    elif filters.get("location_id"):
        scope_parts.append((visit_details[0].get("location_name") if visit_details else None) or f"Location {filters['location_id']}")
    else:
        scope_parts.append("All Locations")
    if is_visit_report:
        scope_parts.append(f"Visit on {selected_visit_info.get('visit_date') or 'unknown date'}")
    elif filters.get("date_from") and filters.get("date_to"):
        scope_parts.append(f"{filters['date_from']} to {filters['date_to']}")
    elif filters.get("date_from"):
        scope_parts.append(f"From {filters['date_from']}")
    elif filters.get("date_to"):
        scope_parts.append(f"Up to {filters['date_to']}")
    else:
        scope_parts.append("All Dates")
    scope_label = _esc(" · ".join(str(part) for part in scope_parts))

    # ── Helper: numeric score → colour tokens ──────────────────────────────
    def _score_level(score: Any, score_max: Any) -> str:
        if score is None or score_max is None:
            return "neutral"
        s, m = float(score), float(score_max)
        if m <= 5:
            return "low" if s <= 2 else ("mid" if s == 3 else "high")
        return "low" if s <= 5 else ("mid" if s <= 7 else "high")

    def _mean_level(average: Any, score_min: Any, score_max: Any) -> str:
        """Means use the KPI thresholds for the two standard scales; other scales have no agreed bands."""
        if (score_min, score_max) == (1, 5):
            return mystery_quality_level(average)
        if (score_min, score_max) == (0, 10):
            return mystery_overall_experience_level(average)
        return "neutral"

    _COLORS = {
        "high":    ("d1fae5", "065f46", "6ee7b7"),
        "mid":     ("fef3c7", "92400e", "fcd34d"),
        "low":     ("fee2e2", "991b1b", "fca5a5"),
        "neutral": ("f1f5f9", "475569", "cbd5e1"),
    }
    _BAR_COLORS = {"high": "10b981", "mid": "f59e0b", "low": "ef4444", "neutral": "64748b"}

    def _badge(text: str, level: str) -> str:
        bg, fg, bd = _COLORS.get(level, _COLORS["neutral"])
        return (
            f'<span style="display:inline-block;padding:3px 10px;border-radius:4px;'
            f'background:#{bg};color:#{fg};border:1px solid #{bd};'
            f'font-weight:700;font-size:12px;white-space:nowrap">{_esc(text)}</span>'
        )

    def _score_badge(score: Any, score_max: Any) -> str:
        if score is None:
            return '<span style="color:#94a3b8">—</span>'
        return _badge(f"{score} / {score_max}", _score_level(score, score_max))

    def _answer_level(item: dict[str, Any]) -> str:
        if item.get("score") is not None and item.get("score_max") is not None:
            return _score_level(item["score"], item["score_max"])
        return {"yes": "high", "no": "low"}.get(str(item.get("answer_text") or "").strip().lower(), "neutral")

    def _answer_badge(item: dict[str, Any]) -> str:
        score = item.get("score")
        score_max = item.get("score_max")
        if score is not None and score_max is not None:
            return _score_badge(score, score_max)
        answer = str(item.get("answer_text") or "").strip()
        if answer.lower() == "yes":
            return _badge("Yes ✓", "high")
        if answer.lower() == "no":
            return _badge("No ✗", "low")
        return f'<span style="font-size:13px;color:#0f172a">{_esc(answer or "—")}</span>'

    def _status_badge(status: Any) -> str:
        s = str(status or "").strip()
        level_map = {"Approved": "high", "Pending": "mid", "Needs Changes": "mid", "Rejected": "low", "Draft": "neutral"}
        return _badge(s or "—", level_map.get(s, "neutral"))

    def _fmt(value: Any, decimals: int = 1) -> str:
        if value is None or value == "":
            return "—"
        try:
            formatted = f"{float(value):.{decimals}f}"
            # Rounding can leave a negative zero (e.g. -0.4 at 0 dp); never render "-0".
            return formatted[1:] if formatted.startswith("-") and float(formatted) == 0 else formatted
        except Exception:
            return _esc(value)

    def _disp_q_num(raw: Any) -> int:
        n = int(raw or 0)
        return n - 2000 if n > 1000 else n

    def _question_label(item: dict[str, Any]) -> str:
        return (
            f'<span style="color:#64748b;font-weight:600">Q{_disp_q_num(item.get("question_number"))}</span> '
            f'{_esc(item.get("question_text") or "—")}'
        )

    def _section(title: str, sub: str, body: str) -> str:
        return (
            "<div class='section'>\n"
            f"<div class='section-title'>{title}</div>\n"
            f"<div class='section-sub'>{sub}</div>\n"
            f"{body}</div>\n"
        )

    def _bar_row(label: str, percent: float, level: str, value: str, note: str) -> str:
        """Label, horizontal bar and exact value. `label` must already be escaped."""
        width = max(0.0, min(100.0, float(percent)))
        return (
            "<tr>"
            f"<td class='bar-label'>{label}</td>"
            "<td class='bar-cell'><div class='bar-track'>"
            f"<div style='height:8px;border-radius:4px;width:{width:.1f}%;background:#{_BAR_COLORS[level]}'></div></div></td>"
            f"<td class='bar-value'>{value}</td>"
            f"<td class='bar-note'>{note}</td>"
            "</tr>"
        )

    def _plural(count: int, noun: str) -> str:
        return f"{count} {noun}{'' if count == 1 else 's'}"

    # ── KPI cards ──────────────────────────────────────────────────────────
    def _kpi_card(label: str, value_str: str, level: str, explanation: str) -> str:
        bg_map = {"high": "#f0fdf4", "mid": "#fffbeb", "low": "#fef2f2", "neutral": "#f8fafc"}
        bd_map = {"high": "#bbf7d0", "mid": "#fde68a", "low": "#fecaca", "neutral": "#e2e8f0"}
        fg_map = {"high": "#14532d", "mid": "#78350f", "low": "#7f1d1d", "neutral": "#0f172a"}
        bg = bg_map.get(level, "#f8fafc")
        bd = bd_map.get(level, "#e2e8f0")
        fg = fg_map.get(level, "#0f172a")
        return (
            f'<div style="border-radius:10px;border:1px solid {bd};padding:12px 14px;background:{bg};color:{fg}">'
            f'<div style="font-size:11px;font-weight:700;letter-spacing:0.05em;text-transform:uppercase;margin-bottom:6px;opacity:0.75">{label}</div>'
            f'<div style="font-size:26px;font-weight:700;line-height:1">{value_str}</div>'
            f'<div style="font-size:11px;margin-top:8px;opacity:0.8;line-height:1.4">{explanation}</div>'
            f'</div>'
        )

    nps_val = metrics.get("selected_nps")
    csat_val = metrics.get("selected_csat")
    oe_val = metrics.get("selected_overall_experience")
    sq_val = metrics.get("selected_quality")
    standards = insights.get("service_standards") or []

    if is_visit_report:
        rating = insights.get("recommendation_rating")
        rating_level = "neutral" if rating is None else ("high" if rating >= 9 else ("mid" if rating >= 7 else "low"))
        rating_group = {"high": "Promoter (9–10)", "mid": "Passive (7–8)", "low": "Detractor (0–6)"}.get(rating_level, "No rating recorded")
        met = sum(int(item["yes_count"]) for item in standards)
        checked = sum(int(item["yes_count"]) + int(item["no_count"]) for item in standards)
        overall_csat = metrics.get("overall_csat")
        kpi_cards = [
            _kpi_card("Would Recommend?", f"{rating} / 10" if rating is not None else "—", rating_level, rating_group),
            _kpi_card("CSAT — Satisfaction Score", _fmt(csat_val, 2), mystery_csat_level(csat_val),
                      "Out of 10." + (f" All-visit average {_fmt(overall_csat, 1)}." if overall_csat is not None else "")),
            _kpi_card("Overall Experience Score", _fmt(oe_val, 2), mystery_overall_experience_level(oe_val),
                      "Out of 10. Satisfaction and recommendation ratings."),
            _kpi_card("Service Quality Score", _fmt(sq_val, 2), mystery_quality_level(sq_val),
                      "Out of 5. Store, staff and service ratings."),
            _kpi_card("Service Standards Met", f"{met} / {checked}" if checked else "—",
                      mystery_pass_rate_level(met / checked * 100 if checked else None),
                      "Yes/No checks answered Yes."),
        ]
    else:
        kpi_cards = [
            _kpi_card("Total Mystery Visits", str(summary.get("total_visits", 0)), "neutral",
                      f"All statuses. {summary.get('approved_visits', 0)} Approved and counted in the scores."),
            _kpi_card("Locations Covered", str(summary.get("total_locations", 0)), "neutral",
                      "Different locations visited."),
            _kpi_card("NPS — Would Recommend?", _fmt(nps_val, 2), mystery_nps_level(nps_val),
                      "From −100 to +100. 50 or above is excellent; below 0 needs immediate attention."),
            _kpi_card("CSAT — Satisfaction Score", _fmt(csat_val, 2), mystery_csat_level(csat_val),
                      "Out of 10. 8 or above is excellent; below 6 is a concern."),
            _kpi_card("Overall Experience Score", _fmt(oe_val, 2), mystery_overall_experience_level(oe_val),
                      "Out of 10. Satisfaction and recommendation ratings."),
            _kpi_card("Service Quality Score", _fmt(sq_val, 2), mystery_quality_level(sq_val),
                      "Out of 5. Store, staff and service ratings."),
        ]
    kpi_columns = len(kpi_cards)
    legend_html = "".join(
        f"<span class='legend-item'><span class='legend-dot' style='background:#{_BAR_COLORS[level]}'></span>{label}</span>"
        for level, label in [("high", "Good"), ("mid", "Needs attention"), ("low", "Priority area")]
    )
    kpi_html = (
        f"<div class='kpi-grid' style='grid-template-columns:repeat({kpi_columns},1fr)'>" + "".join(kpi_cards) + "</div>"
        f"<div class='legend'>{legend_html}</div>"
    )

    CATEGORY_DESCRIPTIONS = {
        "External Environment & First Impression": "How the store looks from outside and first impressions when entering — signage, cleanliness, and welcoming atmosphere.",
        "Store Environment & Comfort": "The inside of the store — tidiness, temperature, seating, displays, and how easy it is to find your way around.",
        "Staff Appearance & Professionalism": "How staff presented themselves — uniform, grooming, name badge, and professional behaviour.",
        "Customer Service Interaction": "How well the staff member assisted the customer — knowledge, communication, listening, and problem solving.",
        "Time & Efficiency": "How long the customer waited and how efficiently the visit was handled from start to finish.",
        "Overall Experience (CSAT & NPS)": "The customer's overall impression — their satisfaction rating and likelihood to recommend the service to others.",
    }

    sections: list[str] = []

    if is_visit_report:
        # ── Visit facts ────────────────────────────────────────────────────
        vi = selected_visit_info
        answers_by_key = {item.get("question_key"): item for item in survey_question_details if item.get("question_key")}

        def _text_answer(key: str) -> str:
            return str((answers_by_key.get(key) or {}).get("answer_text") or "").strip()

        meta_items = [
            ("Location", vi.get("location_name")),
            ("Visit Date", vi.get("visit_date")),
            ("Visit Time", vi.get("visit_time")),
            ("Purpose of Visit", vi.get("purpose_of_visit")),
            ("Staff on Duty", vi.get("staff_on_duty")),
            ("Shopper Name", vi.get("shopper_name")),
            ("Waiting Time", _text_answer("ms_waiting_time")),
            ("Time to Complete Service", _text_answer("ms_service_completion_time")),
            ("Status", vi.get("status")),
        ]
        meta_html = "<div class='meta-grid'>" + "".join(
            f'<div style="padding:8px 12px;background:#f8fafc;border-radius:6px">'
            f'<div style="font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:0.05em;color:#64748b;margin-bottom:2px">{label}</div>'
            f'<div style="font-size:14px;font-weight:500;color:#0f172a">{_esc(val)}</div>'
            f'</div>'
            for label, val in meta_items if val
        ) + "</div>"
        not_scored = "" if vi.get("status") in (None, "Approved") else (
            " This visit is not Approved, so it has no scores yet.")
        sections.append(_section("Visit at a Glance", f"The main facts and headline scores for this visit.{not_scored}",
                                 meta_html + kpi_html))

        # ── This visit vs all visits ───────────────────────────────────────
        comparison = insights.get("category_comparison") or []
        if comparison:
            def _difference(row: dict[str, Any]) -> str:
                if row["overall_average"] is None:
                    return "—"
                # Subtract the figures as printed, so the row always adds up for the reader.
                value = round(float(_fmt(row["average"], 1)) - float(_fmt(row["overall_average"], 1)), 1)
                if value == 0:
                    return '<span style="color:#475569">Same</span>'
                word, arrow, color = ("above", "▲", "065f46") if value > 0 else ("below", "▼", "991b1b")
                return f'<span style="color:#{color};font-weight:600">{arrow} {abs(value):.1f} {word}</span>'

            comparison_rows = "".join(
                "<tr>"
                f"<td>{_esc(row['category'])}</td>"
                f"<td class='num'>{_badge(_fmt(row['average'], 1) + ' / ' + str(row['score_max']), _mean_level(row['average'], row['score_min'], row['score_max']))}</td>"
                f"<td class='num'>{_fmt(row['overall_average'], 1)} / {_esc(row['score_max'])}</td>"
                f"<td class='num'>{_difference(row)}</td>"
                "</tr>"
                for row in comparison
            )
            sections.append(_section(
                "How This Visit Compares",
                "Average score by category for this visit, beside the average of all approved visits at every location.",
                "<table class='data'><thead><tr><th>Category</th><th class='num'>This Visit</th>"
                f"<th class='num'>All Visits</th><th class='num'>Difference</th></tr></thead><tbody>{comparison_rows}</tbody></table>",
            ))

        # ── Follow-up ──────────────────────────────────────────────────────
        low_items = [item for item in survey_question_details if _answer_level(item) == "low"]
        if low_items:
            follow_up_html = (
                "<table class='data'><thead><tr><th style='width:48%'>Question</th><th class='num'>Answer</th>"
                "<th style='width:36%'>Shopper Comment</th></tr></thead><tbody>"
                + "".join(
                    f"<tr><td>{_question_label(item)}</td><td class='num'>{_answer_badge(item)}</td>"
                    f"<td style='color:#475569'>{_esc(item.get('verbatim') or '—')}</td></tr>"
                    for item in low_items
                )
                + "</tbody></table>"
            )
        elif survey_question_details:
            follow_up_html = "<p class='empty'>No low scores or missed standards were recorded on this visit.</p>"
        else:
            follow_up_html = "<p class='empty'>No answers were recorded for this visit.</p>"

        action_rows = "".join(
            f"<tr><td>{_esc(action.get('action_required') or '—')}"
            f"<div style='font-size:11px;color:#64748b;margin-top:2px'>From Q{_disp_q_num(item.get('question_number'))}</div></td>"
            f"<td>{_esc(action.get('action_owner') or '—')}</td>"
            f"<td>{_esc(action.get('action_timeframe') or '—')}</td>"
            f"<td>{_esc(action.get('action_support_needed') or '—')}</td></tr>"
            for item in survey_question_details
            for action in (item.get("actions") or [])
            if isinstance(action, dict) and any(
                action.get(key) for key in ("action_required", "action_owner", "action_timeframe", "action_support_needed"))
        )
        if action_rows:
            follow_up_html += (
                "<div class='sub-title'>Action points</div>"
                "<table class='data'><thead><tr><th style='width:48%'>Action</th><th>Lead Owner</th><th>Timeframe</th>"
                f"<th>Support Needed</th></tr></thead><tbody>{action_rows}</tbody></table>"
            )
        closing_comment = _text_answer("ms_final_comments")
        if closing_comment:
            follow_up_html += (
                "<div class='sub-title'>Shopper's closing comment</div>"
                f"<div class='intro-box'>{_esc(closing_comment)}</div>"
            )
        sections.append(_section(
            "Points to Follow Up",
            "Answers in the red band: 2 or below out of 5, 5 or below out of 10, or a standard answered No.",
            follow_up_html,
        ))

        # ── Every answer ───────────────────────────────────────────────────
        grouped_questions: dict[str, list[dict[str, Any]]] = {}
        for row in survey_question_details:
            grouped_questions.setdefault(str(row.get("category") or "Uncategorized"), []).append(row)
        ordered_cats = [c for c in MYSTERY_CATEGORY_ORDER if c in grouped_questions] + [
            c for c in grouped_questions if c not in MYSTERY_CATEGORY_ORDER]
        answers_html = ""
        for category in ordered_cats:
            cat_desc = CATEGORY_DESCRIPTIONS.get(category, "")
            q_rows = ""
            for item in grouped_questions[category]:
                answer_html, comment = _answer_badge(item), item.get("verbatim")
                if item.get("question_key") == "ms_final_comments" and not comment:
                    # Free text belongs in the wide comment column, not the narrow answer column.
                    answer_html, comment = "—", item.get("answer_text")
                q_rows += (
                    f"<tr><td>{_question_label(item)}</td><td class='num'>{answer_html}</td>"
                    f"<td style='color:#475569'>{_esc(comment or '—')}</td></tr>"
                )
            answers_html += (
                "<div class='cat-block'>"
                "<div class='cat-head'>"
                f"<div style='font-size:14px;font-weight:700;color:#0f172a'>{_esc(category)}</div>"
                + (f"<div style='font-size:12px;color:#64748b;margin-top:2px'>{_esc(cat_desc)}</div>" if cat_desc else "")
                + "</div>"
                "<table class='data'><thead><tr><th style='width:48%'>Question</th><th class='num'>Score / Answer</th>"
                f"<th style='width:36%'>Verbatim / Comments</th></tr></thead><tbody>{q_rows}</tbody></table></div>"
            )
        if answers_html:
            sections.append(_section("All Survey Answers", "Every question from the visit with the shopper's comments.", answers_html))
    else:
        sections.append(_section("Performance Summary", "Headline scores from Approved visits only.", kpi_html))

        # ── Highest / lowest questions ─────────────────────────────────────
        highlights = insights.get("question_highlights") or {}
        if highlights.get("highest"):
            def _highlight(title: str, items: list[dict[str, Any]]) -> str:
                return (
                    f"<div class='panel'><div class='sub-title' style='margin-top:0'>{title}</div><table class='data'><tbody>"
                    + "".join(
                        f"<tr><td>{_question_label(item)}</td><td class='num'>"
                        f"{_badge(_fmt(item['average_score'], 2) + ' / 5', mystery_quality_level(item['average_score']))}</td></tr>"
                        for item in items
                    )
                    + "</tbody></table></div>"
                )

            sections.append(_section(
                "What Stands Out",
                "The highest and lowest rated of the questions scored 1–5.",
                "<div class='two-col'>" + _highlight("Highest rated", highlights["highest"])
                + _highlight("Lowest rated", highlights["lowest"]) + "</div>",
            ))

        # ── Category scores ────────────────────────────────────────────────
        category_scores = insights.get("category_scores") or []
        if category_scores:
            sections.append(_section(
                "Score by Category",
                "Average rating in each part of the visit. Categories keep their own scale, shown after each score.",
                "<table class='bars'><tbody>" + "".join(
                    _bar_row(
                        _esc(row["category"]),
                        row["average"] / row["score_max"] * 100,
                        _mean_level(row["average"], row["score_min"], row["score_max"]),
                        f"{_fmt(row['average'], 2)} / {_esc(row['score_max'])}",
                        _plural(row["count"], "rating"),
                    )
                    for row in category_scores
                ) + "</tbody></table>",
            ))

        # ── Yes/No standards and time ──────────────────────────────────────
        def _distribution(title: str, rows: list[dict[str, Any]]) -> str:
            if not rows:
                return ""
            return f"<div class='sub-title'>{title}</div><table class='bars'><tbody>" + "".join(
                _bar_row(_esc(row["label"]), row["percent"], "neutral", f"{row['percent']:.0f}%", _plural(row["count"], "visit"))
                for row in rows
            ) + "</tbody></table>"

        time_html = _distribution("Waiting time before being served", insights.get("waiting_time") or [])
        time_html += _distribution("Time taken to complete the service", insights.get("service_completion") or [])
        panels = []
        if standards:
            panels.append(
                "<div class='panel'><div class='sub-title'>Standards met (answered Yes)</div><table class='bars'><tbody>"
                + "".join(
                    _bar_row(_question_label(item), item["yes_percent"], mystery_pass_rate_level(item["yes_percent"]),
                             f"{item['yes_percent']:.0f}%", f"{item['yes_count']} of {item['total_count']}")
                    for item in standards
                )
                + "</tbody></table></div>"
            )
        if time_html:
            panels.append(f"<div class='panel'>{time_html}</div>")
        if panels:
            sections.append(_section(
                "Service Standards and Speed",
                "How often basic service standards were met, and how long customers waited.",
                f"<div class='{'two-col' if len(panels) == 2 else ''}'>" + "".join(panels) + "</div>",
            ))

        # ── Locations and staff ────────────────────────────────────────────
        def _csat_ranking(rows: list[dict[str, Any]], name_key: str) -> str:
            ranked = sorted(rows, key=lambda row: (row["csat_average"] is None, -(row["csat_average"] or 0), row[name_key]))
            return "<table class='bars'><tbody>" + "".join(
                _bar_row(
                    _esc(row[name_key]),
                    (row["csat_average"] or 0) * 10,
                    mystery_csat_level(row["csat_average"]),
                    _fmt(row["csat_average"], 2),
                    _plural(row["visits"], "visit"),
                )
                for row in ranked
            ) + "</tbody></table>"

        selected_analytics = (payload.get("analytics_selected") or {}).get("mystery_shopper") or {}
        locations = selected_analytics.get("location_breakdown") or []
        if len(locations) > 1:
            # Analytics returns at most the 12 most visited locations; list them best score first.
            sections.append(_section(
                "Performance by Location",
                "Average CSAT (out of 10) from Approved visits, highest first."
                + (" Shows the 12 most visited locations." if len(locations) >= 12 else ""),
                _csat_ranking(locations, "location_name"),
            ))
        staff = selected_analytics.get("staff_breakdown") or []
        if len(staff) > 1:
            # Analytics returns at most the 15 highest scoring names, so say when the list may be cut.
            sections.append(_section(
                "Performance by Staff on Duty",
                "Average CSAT (out of 10) from Approved visits, highest first. "
                "A score based on one or two visits is only an early indication."
                + (" Shows the 15 highest scoring names." if len(staff) >= 15 else ""),
                _csat_ranking(staff, "staff_name"),
            ))

        # ── Visit log ──────────────────────────────────────────────────────
        visit_rows_html = "".join(
            "<tr>"
            + "".join(
                f"<td>{_esc(row.get(key) or '—')}</td>"
                for key in ("visit_date", "location_name", "visit_time", "staff_on_duty", "purpose_of_visit")
            )
            + f"<td>{_status_badge(row.get('status'))}</td>"
            + "<td class='num'>"
            + (_badge(_fmt(row["avg_score"], 2), mystery_overall_experience_level(row["avg_score"]))
               if row.get("avg_score") is not None else '<span style="color:#94a3b8">—</span>')
            + "</td></tr>"
            for row in visit_details
        )
        sections.append(_section(
            "All Visits",
            "Every visit in this report, across all statuses. The average score covers the satisfaction and recommendation "
            "questions (0–10). Only <strong>Approved</strong> visits count towards the scores above.",
            "<table class='data'><thead><tr><th>Date</th><th>Location</th><th>Time</th><th>Staff on Duty</th>"
            "<th>Purpose of Visit</th><th>Status</th><th class='num'>Avg Score</th></tr></thead>"
            f"<tbody>{visit_rows_html}</tbody></table>"
            if visit_rows_html else "<p class='empty'>No visits found for the selected scope.</p>",
        ))

    # ── CSS (plain string, no f-string so no brace escaping needed) ────────
    css = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
       background: #f1f5f9; padding: 24px; color: #0f172a; }
.page { max-width: 1100px; margin: 0 auto; background: #fff;
        border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden; }
.hdr { background: #0b1f3a; color: #fff; padding: 20px 32px; }
.hdr h1 { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.hdr p { font-size: 13px; opacity: 0.75; margin-top: 4px; }
.section { padding: 18px 32px; border-bottom: 1px solid #e2e8f0; }
.section:last-child { border-bottom: none; }
.section-title { font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 4px; }
.section-sub { font-size: 13px; color: #64748b; margin-bottom: 14px; line-height: 1.5; }
.sub-title { font-size: 13px; font-weight: 700; color: #0f172a; margin: 18px 0 8px; }
.panel > .sub-title:first-child { margin-top: 0; }
.intro-box { background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px;
             padding: 14px 16px; font-size: 13px; color: #1e3a5f; line-height: 1.6; }
.notes { font-size: 12px; color: #64748b; line-height: 1.6; }
.empty { font-size: 13px; color: #64748b; padding: 8px 0; }
.kpi-grid { display: grid; gap: 10px; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; margin-bottom: 16px; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 32px; }
.legend { margin-top: 12px; font-size: 12px; color: #475569; }
.legend-item { display: inline-block; margin-right: 18px; }
.legend-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }
.cat-block + .cat-block { margin-top: 18px; }
.cat-head { background: #f1f5f9; border-radius: 8px 8px 0 0; padding: 10px 14px; border-bottom: 2px solid #e2e8f0; }
table { width: 100%; border-collapse: collapse; }
th { background: #f8fafc; padding: 9px 12px; text-align: left; font-size: 11px;
     font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;
     color: #64748b; border-bottom: 1px solid #e2e8f0; }
.data td { padding: 7px 12px; font-size: 13px; line-height: 1.45; vertical-align: top;
           border-bottom: 1px solid #f1f5f9; overflow-wrap: anywhere; }
th.num, .data td.num { text-align: center; white-space: nowrap; }
.bars td { padding: 6px 0; font-size: 13px; line-height: 1.4; vertical-align: middle; }
.bar-label { width: 42%; padding-right: 16px !important; }
.two-col .bar-label { width: 58%; }
.two-col .bar-value { width: 46px; }
.two-col .bar-note { width: 62px; }
.bar-track { height: 8px; border-radius: 4px; background: #e2e8f0; }
.bar-value { width: 84px; text-align: right; font-weight: 700; white-space: nowrap; }
.bar-note { width: 84px; text-align: right; color: #64748b; font-size: 11px !important; white-space: nowrap; }
.ftr { padding: 16px 32px; background: #f8fafc; font-size: 11px; color: #64748b; }
/* Keep cards, rows and short blocks whole across PDF pages, and headings with their content. */
.kpi-grid, .meta-grid, .two-col, .intro-box, .notes, .cat-head, .bars, .ftr, thead, tr { break-inside: avoid; }
.section-title, .section-sub, .sub-title, .cat-head { break-after: avoid; }
.ftr { break-before: avoid; }
@media (max-width: 760px) { .two-col { grid-template-columns: 1fr; }
                            .kpi-grid { grid-template-columns: 1fr 1fr !important; } }
@media print { body { background: #fff; padding: 0; }
               .page { border: none; border-radius: 0; } }
"""

    notes_html = (
        "<div class='notes'>"
        "This report is built from mystery shopping visits to Cable &amp; Wireless Seychelles locations. On each visit a "
        "mystery shopper rates the store, staff and service against a standard checklist. "
        "Scores use Approved visits only. "
        "Service Quality is the average of ratings declared on the 1–5 scale. "
        "Overall Experience is the average of ratings declared on the 0–10 scale, including the recommendation rating "
        "(not the NPS index). Incompatible scales are excluded."
        "</div>"
    )

    return (
        "<!doctype html>\n<html lang='en'>\n<head>\n"
        "<meta charset='utf-8' />\n"
        "<meta name='viewport' content='width=device-width,initial-scale=1' />\n"
        "<title>CW Seychelles — Mystery Shopper Report</title>\n"
        f"<style>{css}</style>\n"
        "</head>\n<body>\n<div class='page'>\n"

        # Header
        "<div class='hdr'>\n"
        f"<h1>Mystery Shopper Report &mdash; {report_type_label}</h1>\n"
        f"<p>Cable &amp; Wireless Seychelles &middot; {scope_label}</p>\n"
        f"<p>Generated by {_esc(generated_by)} &middot; {generated_date}</p>\n"
        "</div>\n"

        + "".join(sections)
        + _section("About This Report", "How the scores are worked out.", notes_html)

        # Footer
        + "<div class='ftr'>"
        f"Mystery Shopper Programme &mdash; Cable &amp; Wireless Seychelles &middot; {generated_date} &middot; Confidential"
        "</div>\n"

        "</div>\n</body>\n</html>"
    )


def render_mystery_report_pdf(payload: dict[str, Any], generated_by: str) -> bytes:
    from .pdf_reporter import html_to_pdf
    return html_to_pdf(render_mystery_report_html(payload, generated_by))


MYSTERY_SHOPPER_QUESTIONS: list[dict[str, Any]] = [
    {
        "question_number": 1,
        "category": "External Environment & First Impression",
        "question_key": "ms_signage_visibility_cleanliness",
        "question_text": "Was the store signage clearly visible and well maintained?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 2,
        "category": "External Environment & First Impression",
        "question_key": "ms_store_entrance_cleanliness",
        "question_text": "How clean was the store entrance?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 3,
        "category": "External Environment & First Impression",
        "question_key": "ms_promotional_material_display",
        "question_text": "How well were promotional materials displayed?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 4,
        "category": "External Environment & First Impression",
        "question_key": "ms_greeted_within_30_seconds",
        "question_text": "Were you greeted within 30 seconds of entering?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 5,
        "category": "External Environment & First Impression",
        "question_key": "ms_greeting_polite_warm",
        "question_text": "Was the greeting polite and welcoming?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 6,
        "category": "Store Environment & Comfort",
        "question_key": "ms_store_cleanliness",
        "question_text": "How clean was the inside of the store?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 7,
        "category": "Store Environment & Comfort",
        "question_key": "ms_queue_management",
        "question_text": "How well was the queue organised and managed?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 8,
        "category": "Store Environment & Comfort",
        "question_key": "ms_display_organization_posters",
        "question_text": "How well presented were the product displays and posters?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 9,
        "category": "Store Environment & Comfort",
        "question_key": "ms_aircon_ventilation",
        "question_text": "How comfortable was the temperature and ventilation?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 10,
        "category": "Store Environment & Comfort",
        "question_key": "ms_space_comfort",
        "question_text": "How comfortable and spacious did the store feel?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 11,
        "category": "Staff Appearance & Professionalism",
        "question_key": "ms_uniform_neat_complete",
        "question_text": "Was the staff uniform neat and complete?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 12,
        "category": "Staff Appearance & Professionalism",
        "question_key": "ms_personal_grooming",
        "question_text": "How well presented was the staff member's appearance?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 13,
        "category": "Staff Appearance & Professionalism",
        "question_key": "ms_name_badge_visibility",
        "question_text": "How visible was the staff member's name badge?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 14,
        "category": "Staff Appearance & Professionalism",
        "question_key": "ms_professional_behaviour",
        "question_text": "Did the staff member behave in a professional manner?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 15,
        "category": "Customer Service Interaction",
        "question_key": "ms_listened_actively",
        "question_text": "Did the staff member listen to you attentively?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 16,
        "category": "Customer Service Interaction",
        "question_key": "ms_asked_relevant_questions",
        "question_text": "Did the staff member ask relevant questions to understand your needs?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 17,
        "category": "Customer Service Interaction",
        "question_key": "ms_product_service_knowledge",
        "question_text": "How knowledgeable was the staff member about products and services?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 18,
        "category": "Customer Service Interaction",
        "question_key": "ms_information_accuracy",
        "question_text": "How accurate was the information provided to you?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 19,
        "category": "Customer Service Interaction",
        "question_key": "ms_handled_clarifying_questions",
        "question_text": "How well did the staff member handle your follow-up questions?",
        "input_type": "score",
        "score_min": 1,
        "score_max": 5,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 20,
        "category": "Customer Service Interaction",
        "question_key": "ms_solution_provided",
        "question_text": "Was a solution or resolution provided to you?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 21,
        "category": "Customer Service Interaction",
        "question_key": "ms_solution_helpful",
        "question_text": "Was the solution provided helpful?",
        "input_type": "yes_no",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Yes","No"]',
    },
    {
        "question_number": 22,
        "category": "Time & Efficiency",
        "question_key": "ms_waiting_time",
        "question_text": "How long did you wait before being served?",
        "input_type": "text",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Under 3 minutes","3-7 minutes","7-15 minutes","15+ minutes"]',
    },
    {
        "question_number": 23,
        "category": "Time & Efficiency",
        "question_key": "ms_service_completion_time",
        "question_text": "How would you rate the overall time taken to complete your service?",
        "input_type": "text",
        "score_min": None,
        "score_max": None,
        "is_mandatory": True,
        "is_nps": False,
        "choices": '["Quick","Acceptable","Slow"]',
    },
    {
        "question_number": 24,
        "category": "Overall Experience (CSAT & NPS)",
        "question_key": "ms_staff_interaction_satisfaction",
        "question_text": "How satisfied were you with your interaction with the staff?",
        "input_type": "score",
        "score_min": 0,
        "score_max": 10,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 25,
        "category": "Overall Experience (CSAT & NPS)",
        "question_key": "ms_store_environment_satisfaction",
        "question_text": "How satisfied were you with the overall store environment?",
        "input_type": "score",
        "score_min": 0,
        "score_max": 10,
        "is_mandatory": True,
        "is_nps": False,
        "choices": None,
    },
    {
        "question_number": 26,
        "category": "Overall Experience (CSAT & NPS)",
        "question_key": "ms_recommend_outlet_nps",
        "question_text": "How likely are you to recommend this store to a friend or family member?",
        "input_type": "score",
        "score_min": 0,
        "score_max": 10,
        "is_mandatory": True,
        "is_nps": True,
        "choices": None,
    },
    {
        "question_number": 27,
        "category": "Overall Experience (CSAT & NPS)",
        "question_key": "ms_final_comments",
        "question_text": "Any additional comments or suggestions?",
        "input_type": "text",
        "score_min": None,
        "score_max": None,
        "is_mandatory": False,
        "is_nps": False,
        "choices": None,
    },
]

DEFAULT_PURPOSE_OPTIONS = [
    "General Enquiry",
    "Billing",
    "Device",
    "Broadband",
    "Complaint",
    "Other",
]


def _utc_plus_4_today() -> str:
    now_utc = datetime.utcnow()
    return (now_utc + timedelta(hours=4)).date().isoformat()


def _has_column(db: Session, table_name: str, column_name: str) -> bool:
    return db.execute(
        text(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_name = :table_name AND column_name = :column_name
            LIMIT 1
            """
        ),
        {"table_name": table_name, "column_name": column_name},
    ).scalar() is not None


def _seed_locations_from_existing_mystery_visits(db: Session) -> int:
    inserted_rows = db.execute(
        text(
            """
            WITH mystery_businesses AS (
                SELECT DISTINCT v.business_id
                FROM visits v
                JOIN survey_types st ON st.id = v.survey_type_id
                WHERE LOWER(st.name) = LOWER('Mystery Shopper')
                  AND v.business_id IS NOT NULL
            ),
            candidate_locations AS (
                SELECT
                    mb.business_id,
                    TRIM(COALESCE(b.location, b.name)) AS location_name,
                    COALESCE(b.active, TRUE) AS is_active
                FROM mystery_businesses mb
                JOIN businesses b ON b.id = mb.business_id
                WHERE COALESCE(TRIM(COALESCE(b.location, b.name)), '') <> ''
            )
            INSERT INTO mystery_shopper_locations (name, business_id, active)
            SELECT cl.location_name, cl.business_id, cl.is_active
            FROM candidate_locations cl
            WHERE NOT EXISTS (
                SELECT 1
                FROM mystery_shopper_locations l
                WHERE l.business_id = cl.business_id
                   OR LOWER(l.name) = LOWER(cl.location_name)
            )
            RETURNING id
            """
        )
    ).fetchall()
    return len(inserted_rows)


def _seed_purpose_options_from_historical_assessments(db: Session) -> int:
    inserted_rows = db.execute(
        text(
            """
            WITH historical_purposes AS (
                SELECT
                    LOWER(TRIM(msa.purpose_of_visit)) AS normalized_name,
                    MIN(TRIM(msa.purpose_of_visit)) AS canonical_name
                FROM mystery_shopper_assessments msa
                WHERE COALESCE(TRIM(msa.purpose_of_visit), '') <> ''
                GROUP BY LOWER(TRIM(msa.purpose_of_visit))
            ),
            missing_purposes AS (
                SELECT hp.canonical_name
                FROM historical_purposes hp
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM mystery_shopper_purpose_options po
                    WHERE LOWER(po.name) = hp.normalized_name
                )
            ),
            ordered_purposes AS (
                SELECT
                    mp.canonical_name AS name,
                    COALESCE((SELECT MAX(sort_order) FROM mystery_shopper_purpose_options), 0)
                    + ROW_NUMBER() OVER (ORDER BY mp.canonical_name) AS sort_order
                FROM missing_purposes mp
            )
            INSERT INTO mystery_shopper_purpose_options (name, active, sort_order)
            SELECT op.name, TRUE, op.sort_order
            FROM ordered_purposes op
            RETURNING id
            """
        )
    ).fetchall()
    return len(inserted_rows)


def _bootstrap_mystery_shopper_schema(db: Session) -> int:
    db.execute(text(
        """
        CREATE TABLE IF NOT EXISTS mystery_shopper_locations (
            id SERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL UNIQUE,
            business_id INTEGER,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    ))

    db.execute(text(
        """
        CREATE TABLE IF NOT EXISTS mystery_shopper_assessments (
            id SERIAL PRIMARY KEY,
            visit_id UUID NOT NULL UNIQUE,
            location_id INTEGER NOT NULL REFERENCES mystery_shopper_locations(id),
            visit_time VARCHAR(20) NOT NULL,
            purpose_of_visit VARCHAR(120) NOT NULL,
            staff_on_duty VARCHAR(255) NOT NULL,
            shopper_name VARCHAR(255) NOT NULL,
            report_completed_date DATE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    ))

    db.execute(text(
        """
        CREATE TABLE IF NOT EXISTS mystery_shopper_purpose_options (
            id SERIAL PRIMARY KEY,
            name VARCHAR(120) NOT NULL UNIQUE,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    ))

    db.execute(text("ALTER TABLE mystery_shopper_locations ADD COLUMN IF NOT EXISTS business_id INTEGER"))
    db.execute(text("ALTER TABLE mystery_shopper_locations ALTER COLUMN business_id DROP NOT NULL"))
    db.execute(text("ALTER TABLE mystery_shopper_locations DROP CONSTRAINT IF EXISTS mystery_shopper_locations_business_id_fkey"))
    db.execute(text("ALTER TABLE mystery_shopper_assessments DROP CONSTRAINT IF EXISTS mystery_shopper_assessments_visit_id_fkey"))
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS mystery_shopper_answers (
                id BIGSERIAL PRIMARY KEY,
                visit_id UUID NOT NULL REFERENCES visits(id) ON DELETE CASCADE,
                question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
                score INTEGER,
                answer_text TEXT,
                verbatim TEXT,
                actions JSONB NOT NULL DEFAULT '[]'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_mystery_shopper_answers_visit_question UNIQUE (visit_id, question_id)
            )
            """
        )
    )
    db.execute(text("ALTER TABLE visits ALTER COLUMN business_id DROP NOT NULL"))

    db.execute(text(
        """
        INSERT INTO survey_types (name, description)
        VALUES ('Mystery Shopper', 'Customer service centre mystery shopper assessment')
        ON CONFLICT (name) DO NOTHING
        """
    ))

    # Compatibility guards for older schemas.
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS survey_type_id INTEGER"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS question_number INTEGER"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS input_type VARCHAR(80)"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS score_min INTEGER"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS score_max INTEGER"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS choices TEXT"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS question_key VARCHAR(128)"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS helper_text TEXT"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS requires_issue BOOLEAN NOT NULL DEFAULT FALSE"))
    db.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS requires_escalation BOOLEAN NOT NULL DEFAULT FALSE"))

    for index, purpose_name in enumerate(DEFAULT_PURPOSE_OPTIONS, start=1):
        db.execute(
            text(
                """
                INSERT INTO mystery_shopper_purpose_options (name, active, sort_order)
                VALUES (:name, TRUE, :sort_order)
                ON CONFLICT (name) DO UPDATE SET
                    sort_order = EXCLUDED.sort_order
                """
            ),
            {"name": purpose_name, "sort_order": index},
        )

    survey_type_id = db.execute(
        text("SELECT id FROM survey_types WHERE name = 'Mystery Shopper'")
    ).scalar()

    if not survey_type_id:
        raise HTTPException(status_code=500, detail="Failed to initialize Mystery Shopper survey type")

    db.execute(
        text(
            """
            UPDATE visits v
            SET business_id = NULL
            WHERE v.survey_type_id = :survey_type_id
              AND v.business_id IS NOT NULL
              AND EXISTS (
                  SELECT 1
                  FROM mystery_shopper_assessments msa
                  WHERE msa.visit_id = v.id
              )
            """
        ),
        {"survey_type_id": survey_type_id},
    )

    has_order_index = _has_column(db, "questions", "order_index")

    question_number_expr = ":question_number"
    # Some environments kept global uniqueness on question_number from older schemas.
    # Use an offset to avoid conflicts with B2B and other survey types.
    question_number_offset = 2000

    for question in MYSTERY_SHOPPER_QUESTIONS:
        payload = {
            "survey_type_id": survey_type_id,
            **question,
            "question_number": question_number_offset + int(question["question_number"]),
            "order_index": int(question["question_number"]),
        }

        order_index_column = "order_index," if has_order_index else ""
        order_index_value = ":order_index," if has_order_index else ""
        order_index_update = "order_index = :order_index," if has_order_index else ""

        existing_id = db.execute(
            text("SELECT id FROM questions WHERE question_key = :question_key LIMIT 1"),
            {"question_key": payload["question_key"]},
        ).scalar()

        if existing_id:
            db.execute(
                text(
                    """
                    UPDATE questions
                    SET
                        survey_type_id = :survey_type_id,
                        question_number = :question_number,
                        {order_index_update}
                        question_text = :question_text,
                        category = :category,
                        is_mandatory = :is_mandatory,
                        is_nps = :is_nps,
                        input_type = :input_type,
                        score_min = :score_min,
                        score_max = :score_max,
                        choices = :choices
                    WHERE id = :existing_id
                    """.format(order_index_update=order_index_update)
                ),
                {**payload, "existing_id": existing_id},
            )
        else:
            db.execute(
                text(
                    """
                    INSERT INTO questions (
                        survey_type_id,
                        question_number,
                        {order_index_column}
                        question_text,
                        category,
                        is_mandatory,
                        is_nps,
                        input_type,
                        score_min,
                        score_max,
                        choices,
                        helper_text,
                        requires_issue,
                        requires_escalation,
                        question_key
                    )
                    VALUES (
                        :survey_type_id,
                        :question_number,
                        {order_index_value}
                        :question_text,
                        :category,
                        :is_mandatory,
                        :is_nps,
                        :input_type,
                        :score_min,
                        :score_max,
                        :choices,
                        NULL,
                        FALSE,
                        FALSE,
                        :question_key
                    )
                    """.format(
                        order_index_column=order_index_column,
                        order_index_value=order_index_value,
                    )
                ),
                payload,
            )

    return int(survey_type_id)


def _ensure_mystery_shopper_schema(db: Session) -> int:
    required_tables = [
        "mystery_shopper_locations",
        "mystery_shopper_assessments",
        "mystery_shopper_purpose_options",
    ]
    missing_tables = [table_name for table_name in required_tables if not has_table(db, table_name)]
    if missing_tables:
        raise HTTPException(
            status_code=500,
            detail=(
                "Mystery Shopper schema is not initialized. "
                f"Missing tables: {', '.join(missing_tables)}. "
                "Run the Mystery Shopper bootstrap/migrations before serving requests."
            ),
        )

    survey_type_id = db.execute(
        text("SELECT id FROM survey_types WHERE name = 'Mystery Shopper'")
    ).scalar()
    if not survey_type_id:
        raise HTTPException(
            status_code=500,
            detail="Mystery Shopper survey type is not initialized. Run the Mystery Shopper bootstrap/migrations.",
        )

    has_question = db.execute(
        text(
            """
            SELECT 1
            FROM questions
            WHERE survey_type_id = :survey_type_id
            LIMIT 1
            """
        ),
        {"survey_type_id": survey_type_id},
    ).scalar()
    if not has_question:
        raise HTTPException(
            status_code=500,
            detail="Mystery Shopper questions are not initialized. Run the Mystery Shopper bootstrap/migrations.",
        )

    return int(survey_type_id)


@router.post("/bootstrap")
async def bootstrap_mystery_shopper(db: Session = Depends(get_db)):
    survey_type_id = _bootstrap_mystery_shopper_schema(db)
    seeded_location_count = _seed_locations_from_existing_mystery_visits(db)
    seeded_purpose_count = _seed_purpose_options_from_historical_assessments(db)
    db.commit()
    return {
        "message": "Mystery Shopper schema and questions are ready",
        "survey_type_id": survey_type_id,
        "question_count": len(MYSTERY_SHOPPER_QUESTIONS),
        "seeded_location_count": seeded_location_count,
        "seeded_purpose_count": seeded_purpose_count,
    }


@router.post("/seed-legacy")
async def seed_legacy_mystery_data(db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    seeded_location_count = _seed_locations_from_existing_mystery_visits(db)
    seeded_purpose_count = _seed_purpose_options_from_historical_assessments(db)
    db.commit()
    return {
        "message": "Legacy mystery shopper data seeding completed",
        "seeded_location_count": seeded_location_count,
        "seeded_purpose_count": seeded_purpose_count,
    }


@router.get("/locations")
async def list_locations(db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    rows = db.execute(
        text(
            """
            SELECT id, name, business_id, active
            FROM mystery_shopper_locations
            ORDER BY active DESC, name ASC
            """
        )
    ).all()
    db.commit()
    return [
        {
            "id": row[0],
            "name": row[1],
            "business_id": row[2],
            "active": bool(row[3]),
        }
        for row in rows
    ]


@router.post("/locations")
async def create_location(payload: LocationCreate, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Location name is required")

    existing = db.execute(
        text("SELECT id FROM mystery_shopper_locations WHERE LOWER(name) = LOWER(:name)"),
        {"name": name},
    ).scalar()
    if existing:
        raise HTTPException(status_code=400, detail="Location already exists")

    location_id = db.execute(
        text(
            """
            INSERT INTO mystery_shopper_locations (name, business_id, active)
            VALUES (:name, NULL, TRUE)
            RETURNING id
            """
        ),
        {"name": name},
    ).scalar()

    db.commit()
    return {"id": location_id, "name": name, "business_id": None, "active": True}


@router.put("/locations/{location_id}")
async def update_location(location_id: int, payload: LocationUpdate, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    row = db.execute(
        text("SELECT id, name, business_id, active FROM mystery_shopper_locations WHERE id = :id"),
        {"id": location_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Location not found")

    next_name = row[1]
    next_active = bool(row[3])

    if payload.name is not None:
        cleaned = payload.name.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Location name cannot be empty")
        next_name = cleaned

    if payload.active is not None:
        next_active = payload.active

    db.execute(
        text(
            """
            UPDATE mystery_shopper_locations
            SET name = :name, active = :active, updated_at = NOW()
            WHERE id = :id
            """
        ),
        {"id": location_id, "name": next_name, "active": next_active},
    )

    db.commit()
    return {"id": location_id, "name": next_name, "business_id": row[2], "active": next_active}


@router.delete("/locations/{location_id}")
async def deactivate_location(location_id: int, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    return await update_location(location_id, LocationUpdate(active=False), db)


@router.delete("/locations/{location_id}/purge")
async def purge_location(location_id: int, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)

    row = db.execute(
        text("SELECT id, name, business_id FROM mystery_shopper_locations WHERE id = :id"),
        {"id": location_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Location not found")

    assessment_count = db.execute(
        text("SELECT COUNT(*) FROM mystery_shopper_assessments WHERE location_id = :location_id"),
        {"location_id": location_id},
    ).scalar()
    if assessment_count and int(assessment_count) > 0:
        raise HTTPException(
            status_code=409,
            detail="Location has related assessments. Deactivate instead of deleting.",
        )

    db.execute(
        text("DELETE FROM mystery_shopper_locations WHERE id = :id"),
        {"id": location_id},
    )

    db.commit()
    return {
        "id": location_id,
        "name": row[1],
        "purged": True,
    }


@router.get("/purposes")
async def list_purpose_options(db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    rows = db.execute(
        text(
            """
            SELECT id, name, active, sort_order
            FROM mystery_shopper_purpose_options
            ORDER BY active DESC, sort_order ASC, name ASC
            """
        )
    ).all()
    db.commit()
    return [
        {
            "id": row[0],
            "name": row[1],
            "active": bool(row[2]),
            "sort_order": int(row[3] or 0),
        }
        for row in rows
    ]


@router.post("/purposes")
async def create_purpose_option(payload: PurposeCreate, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Purpose name is required")

    existing = db.execute(
        text("SELECT id FROM mystery_shopper_purpose_options WHERE LOWER(name) = LOWER(:name) LIMIT 1"),
        {"name": name},
    ).scalar()
    if existing:
        raise HTTPException(status_code=400, detail="Purpose already exists")

    next_sort = db.execute(
        text("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM mystery_shopper_purpose_options")
    ).scalar()

    purpose_id = db.execute(
        text(
            """
            INSERT INTO mystery_shopper_purpose_options (name, active, sort_order)
            VALUES (:name, TRUE, :sort_order)
            RETURNING id
            """
        ),
        {"name": name, "sort_order": int(next_sort or 1)},
    ).scalar()

    db.commit()
    return {
        "id": purpose_id,
        "name": name,
        "active": True,
        "sort_order": int(next_sort or 1),
    }


@router.put("/purposes/{purpose_id}")
async def update_purpose_option(purpose_id: int, payload: PurposeUpdate, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    row = db.execute(
        text("SELECT id, name, active, sort_order FROM mystery_shopper_purpose_options WHERE id = :id"),
        {"id": purpose_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Purpose not found")

    next_name = row[1]
    next_active = bool(row[2])

    if payload.name is not None:
        cleaned = payload.name.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Purpose name cannot be empty")
        conflict = db.execute(
            text(
                """
                SELECT id
                FROM mystery_shopper_purpose_options
                WHERE LOWER(name) = LOWER(:name) AND id <> :id
                LIMIT 1
                """
            ),
            {"name": cleaned, "id": purpose_id},
        ).scalar()
        if conflict:
            raise HTTPException(status_code=400, detail="Purpose already exists")
        next_name = cleaned

    if payload.active is not None:
        next_active = payload.active

    db.execute(
        text(
            """
            UPDATE mystery_shopper_purpose_options
            SET name = :name,
                active = :active,
                updated_at = NOW()
            WHERE id = :id
            """
        ),
        {"id": purpose_id, "name": next_name, "active": next_active},
    )

    db.commit()
    return {
        "id": purpose_id,
        "name": next_name,
        "active": next_active,
        "sort_order": int(row[3] or 0),
    }


@router.delete("/purposes/{purpose_id}")
async def deactivate_purpose_option(purpose_id: int, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)
    return await update_purpose_option(purpose_id, PurposeUpdate(active=False), db)


@router.delete("/purposes/{purpose_id}/purge")
async def purge_purpose_option(purpose_id: int, db: Session = Depends(get_db)):
    _ensure_mystery_shopper_schema(db)

    row = db.execute(
        text("SELECT id, name FROM mystery_shopper_purpose_options WHERE id = :id"),
        {"id": purpose_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Purpose not found")

    usage_count = db.execute(
        text(
            """
            SELECT COUNT(*)
            FROM mystery_shopper_assessments
            WHERE LOWER(TRIM(purpose_of_visit)) = LOWER(TRIM(:name))
            """
        ),
        {"name": row[1]},
    ).scalar()
    if usage_count and int(usage_count) > 0:
        raise HTTPException(
            status_code=409,
            detail="Purpose has historical assessments. Deactivate instead of deleting.",
        )

    db.execute(
        text("DELETE FROM mystery_shopper_purpose_options WHERE id = :id"),
        {"id": purpose_id},
    )
    db.commit()

    return {
        "id": purpose_id,
        "name": row[1],
        "purged": True,
    }


@router.post("/visits")
async def create_mystery_visit(
    payload: MysteryVisitCreate,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    actor_user_id = resolve_mystery_actor_user_id(db, current_user)
    is_public_session = current_user.claims.get("auth_mode") == "mystery_public"
    representative_id = (
        actor_user_id
        if is_public_session
        else (payload.representative_id or actor_user_id)
    )
    valid_purpose = db.execute(
        text(
            """
            SELECT id
            FROM mystery_shopper_purpose_options
            WHERE LOWER(name) = LOWER(:name) AND active = TRUE
            LIMIT 1
            """
        ),
        {"name": payload.purpose_of_visit.strip()},
    ).scalar()
    if not valid_purpose:
        raise HTTPException(status_code=400, detail="Purpose of visit is not an active configured option")

    location_row = db.execute(
        text("SELECT id, active FROM mystery_shopper_locations WHERE id = :id"),
        {"id": payload.location_id},
    ).fetchone()
    if not location_row:
        raise HTTPException(status_code=404, detail="Location not found")
    if not location_row[1]:
        raise HTTPException(status_code=400, detail="Selected location is inactive")

    existing_visit = db.execute(
        text(
            """
            SELECT v.id
            FROM visits v
            JOIN mystery_shopper_assessments msa ON msa.visit_id = v.id
            WHERE msa.location_id = :location_id
              AND v.visit_date = :visit_date
              AND v.survey_type_id = :survey_type_id
              AND v.status = 'Draft'
            LIMIT 1
            """
        ),
        {
            "location_id": payload.location_id,
            "visit_date": payload.visit_date,
            "survey_type_id": survey_type_id,
        },
    ).scalar()

    if existing_visit:
        raise HTTPException(status_code=400, detail="A draft already exists for this location and date")

    visit_id = db.execute(
        text(
            """
            INSERT INTO visits (
                id, business_id, representative_id, created_by,
                visit_date, visit_type, status, survey_type_id
            )
            VALUES (
                gen_random_uuid(), NULL, :representative_id, :created_by,
                :visit_date, :visit_type, 'Draft', :survey_type_id
            )
            RETURNING id
            """
        ),
        {
            "representative_id": representative_id,
            "created_by": actor_user_id,
            "visit_date": payload.visit_date,
            "visit_type": payload.visit_type,
            "survey_type_id": survey_type_id,
        },
    ).scalar()

    db.execute(
        text(
            """
            INSERT INTO mystery_shopper_assessments (
                visit_id, location_id, visit_time, purpose_of_visit, staff_on_duty, shopper_name
            )
            VALUES (
                :visit_id, :location_id, :visit_time, :purpose_of_visit, :staff_on_duty, :shopper_name
            )
            """
        ),
        {
            "visit_id": visit_id,
            "location_id": payload.location_id,
            "visit_time": payload.visit_time,
            "purpose_of_visit": payload.purpose_of_visit,
            "staff_on_duty": payload.staff_on_duty,
            "shopper_name": payload.shopper_name,
        },
    )

    db.commit()
    return {
        "visit_id": str(visit_id),
        "status": "Draft",
        "created_by": {
            "user_id": actor_user_id,
            "name": current_user.name,
            "email": current_user.email,
        },
    }


@router.put("/visits/{visit_id}/header")
async def update_mystery_header(
    visit_id: str,
    payload: MysteryHeaderUpdate,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    _ensure_mystery_shopper_schema(db)
    ensure_mystery_visit_access(db, visit_id, current_user)
    valid_purpose = db.execute(
        text(
            """
            SELECT id
            FROM mystery_shopper_purpose_options
            WHERE LOWER(name) = LOWER(:name) AND active = TRUE
            LIMIT 1
            """
        ),
        {"name": payload.purpose_of_visit.strip()},
    ).scalar()
    if not valid_purpose:
        raise HTTPException(status_code=400, detail="Purpose of visit is not an active configured option")

    location_row = db.execute(
        text("SELECT id, active FROM mystery_shopper_locations WHERE id = :id"),
        {"id": payload.location_id},
    ).fetchone()
    if not location_row:
        raise HTTPException(status_code=404, detail="Location not found")
    if not location_row[1]:
        raise HTTPException(status_code=400, detail="Selected location is inactive")

    db.execute(
        text(
            """
            INSERT INTO mystery_shopper_assessments (
                visit_id, location_id, visit_time, purpose_of_visit, staff_on_duty, shopper_name
            )
            VALUES (:visit_id, :location_id, :visit_time, :purpose_of_visit, :staff_on_duty, :shopper_name)
            ON CONFLICT (visit_id) DO UPDATE SET
                location_id = EXCLUDED.location_id,
                visit_time = EXCLUDED.visit_time,
                purpose_of_visit = EXCLUDED.purpose_of_visit,
                staff_on_duty = EXCLUDED.staff_on_duty,
                shopper_name = EXCLUDED.shopper_name,
                updated_at = NOW()
            """
        ),
        {
            "visit_id": visit_id,
            "location_id": payload.location_id,
            "visit_time": payload.visit_time,
            "purpose_of_visit": payload.purpose_of_visit,
            "staff_on_duty": payload.staff_on_duty,
            "shopper_name": payload.shopper_name,
        },
    )

    db.commit()
    return {"visit_id": visit_id, "message": "Header updated"}


@router.get("/visits/drafts")
async def list_mystery_drafts(
    representative_id: str | None = None,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    response_table = get_response_table(db)
    if not response_table:
        raise HTTPException(status_code=500, detail="No response table found")
    effective_representative_id = resolve_mystery_actor_user_id(db, current_user)
    where_rep = ""
    params: dict[str, Any] = {"survey_type_id": survey_type_id}
    if effective_representative_id is not None:
        where_rep = " AND v.representative_id = :representative_id"
        params["representative_id"] = effective_representative_id

    rows = db.execute(
        text(
            f"""
            SELECT
                v.id,
                v.representative_id,
                v.visit_date,
                v.visit_type,
                v.status,
                m.location_id,
                l.name AS location_name,
                m.visit_time,
                m.purpose_of_visit,
                m.staff_on_duty,
                m.shopper_name,
                COUNT(CASE WHEN q.id IS NOT NULL THEN r.id END) as response_count,
                COUNT(CASE WHEN q.is_mandatory = true AND (CASE WHEN COALESCE(q.input_type, 'score') = 'score' THEN
                    r.score IS NOT NULL AND (q.score_min IS NULL OR r.score >= q.score_min)
                    AND (q.score_max IS NULL OR r.score <= q.score_max)
                WHEN q.input_type = 'yes_no' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('y','n','yes','no')
                WHEN q.input_type = 'always_sometimes_never' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('always','sometimes','monthly','never')
                ELSE length(trim(COALESCE(r.answer_text, ''))) > 0 END) THEN 1 END) as mandatory_answered_count,
                (SELECT COUNT(*) FROM questions q2 WHERE q2.is_mandatory = true AND q2.survey_type_id = :survey_type_id) as mandatory_total_count
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN mystery_shopper_locations l ON l.id = m.location_id
            LEFT JOIN {response_table} r ON r.visit_id = v.id
            LEFT JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
            WHERE v.status = 'Draft' AND v.survey_type_id = :survey_type_id {where_rep}
            GROUP BY v.id, m.location_id, l.name, m.visit_time, m.purpose_of_visit, m.staff_on_duty, m.shopper_name
            ORDER BY v.visit_date ASC, m.visit_time ASC
            """
        ),
        params,
    ).all()

    db.commit()
    return [
        {
            "id": row[0],
            "visit_id": row[0],
            "representative_id": row[1],
            "visit_date": row[2].isoformat() if row[2] else None,
            "visit_type": row[3],
            "status": row[4],
            "location_id": row[5],
            "location_name": row[6],
            "visit_time": row[7],
            "purpose_of_visit": row[8],
            "staff_on_duty": row[9],
            "shopper_name": row[10],
            "response_count": row[11],
            "mandatory_answered_count": row[12],
            "mandatory_total_count": row[13],
            "is_started": row[11] > 0,
            "is_completed": row[13] > 0 and row[12] >= row[13],
        }
        for row in rows
    ]


@router.get("/admin/visits")
async def list_mystery_admin_visits(
    status: str | None = None,
    business_name: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    db: Session = Depends(get_db),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    response_table = get_response_table(db)
    if not response_table:
        raise HTTPException(status_code=500, detail="No response table found")

    where_clauses = ["v.survey_type_id = :survey_type_id"]
    params: dict[str, Any] = {"survey_type_id": survey_type_id}

    if status:
        where_clauses.append("v.status = :status")
        params["status"] = status
    if business_name:
        where_clauses.append("LOWER(l.name) LIKE LOWER(:business_name)")
        params["business_name"] = f"%{business_name}%"
    if date_from:
        where_clauses.append("v.visit_date >= :date_from")
        params["date_from"] = date_from
    if date_to:
        where_clauses.append("v.visit_date <= :date_to")
        params["date_to"] = date_to

    rows = db.execute(
        text(
            f"""
            SELECT
                v.id,
                NULL::INTEGER as business_id,
                l.name as business_name,
                v.representative_id,
                u.name as representative_name,
                v.visit_date,
                v.visit_type,
                v.status,
                NULL::VARCHAR as business_priority,
                NULL::VARCHAR as account_executive_name,
                v.submitted_by_name,
                v.submitted_by_email,
                v.submitted_at,
                COUNT(CASE WHEN q.id IS NOT NULL THEN r.id END) as response_count,
                COUNT(CASE WHEN q.is_mandatory = true AND (CASE WHEN COALESCE(q.input_type, 'score') = 'score' THEN
                    r.score IS NOT NULL AND (q.score_min IS NULL OR r.score >= q.score_min)
                    AND (q.score_max IS NULL OR r.score <= q.score_max)
                WHEN q.input_type = 'yes_no' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('y','n','yes','no')
                WHEN q.input_type = 'always_sometimes_never' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('always','sometimes','monthly','never')
                ELSE length(trim(COALESCE(r.answer_text, ''))) > 0 END) THEN 1 END) as mandatory_answered_count,
                (SELECT COUNT(*) FROM questions q2 WHERE q2.is_mandatory = true AND q2.survey_type_id = :survey_type_id) as mandatory_total_count,
                m.location_id,
                l.name as location_name,
                m.visit_time,
                m.purpose_of_visit,
                m.staff_on_duty,
                m.shopper_name,
                m.report_completed_date
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN mystery_shopper_locations l ON l.id = m.location_id
            LEFT JOIN users u ON v.representative_id = u.id
            LEFT JOIN {response_table} r ON r.visit_id = v.id
            LEFT JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
            WHERE {' AND '.join(where_clauses)}
            GROUP BY
                v.id,
                l.name,
                v.representative_id,
                u.name,
                v.visit_date,
                v.visit_type,
                v.status,
                v.submitted_by_name,
                v.submitted_by_email,
                v.submitted_at,
                m.location_id,
                m.visit_time,
                m.purpose_of_visit,
                m.staff_on_duty,
                m.shopper_name,
                m.report_completed_date
            ORDER BY v.visit_date DESC, m.visit_time DESC NULLS LAST, v.id DESC
            """
        ),
        params,
    ).mappings().all()

    return [
        {
            "id": row["id"],
            "visit_id": row["id"],
            "business_id": row["business_id"],
            "business_name": row["business_name"],
            "location_id": row["location_id"],
            "location_name": row["location_name"],
            "representative_id": row["representative_id"],
            "representative_name": row["representative_name"],
            "visit_date": row["visit_date"].isoformat() if row["visit_date"] else None,
            "visit_type": row["visit_type"],
            "status": row["status"],
            "business_priority": row["business_priority"],
            "account_executive_name": row["account_executive_name"],
            "team_member_names": [],
            "submitted_by_name": row["submitted_by_name"],
            "submitted_by_email": row["submitted_by_email"],
            "submitted_at": row["submitted_at"].isoformat() if row["submitted_at"] else None,
            "response_count": int(row["response_count"] or 0),
            "mandatory_answered_count": int(row["mandatory_answered_count"] or 0),
            "mandatory_total_count": int(row["mandatory_total_count"] or 0),
            "is_started": int(row["response_count"] or 0) > 0,
            "is_completed": int(row["mandatory_total_count"] or 0) > 0 and int(row["mandatory_answered_count"] or 0) >= int(row["mandatory_total_count"] or 0),
            "visit_time": row["visit_time"],
            "purpose_of_visit": row["purpose_of_visit"],
            "staff_on_duty": row["staff_on_duty"],
            "shopper_name": row["shopper_name"],
            "report_completed_date": row["report_completed_date"].isoformat() if row["report_completed_date"] else None,
        }
        for row in rows
    ]


@router.get("/visits/{visit_id}")
async def get_mystery_visit_detail(
    visit_id: str,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    ensure_mystery_visit_access(db, visit_id, current_user)
    response_table = get_mystery_answer_table(db)
    if not response_table:
        raise HTTPException(status_code=500, detail="No mystery shopper answer table found")

    question_order_col = "q.question_number" if has_column(db, "questions", "question_number") else "q.id"

    visit_row = db.execute(
        text(
            """
            SELECT
                v.id,
                v.representative_id,
                v.visit_date,
                v.visit_type,
                v.status,
                m.location_id,
                l.name AS location_name,
                m.visit_time,
                m.purpose_of_visit,
                m.staff_on_duty,
                m.shopper_name,
                m.report_completed_date
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN mystery_shopper_locations l ON l.id = m.location_id
            WHERE v.id = :visit_id
            """
        ),
        {"visit_id": visit_id},
    ).mappings().first()

    if not visit_row:
        raise HTTPException(status_code=404, detail="Visit not found")

    response_rows = db.execute(
        text(
            f"""
            SELECT
                r.id,
                r.question_id,
                r.score,
                r.answer_text,
                r.verbatim,
                r.actions,
                r.created_at,
                r.updated_at,
                {question_order_col} as question_number,
                q.question_text,
                q.input_type,
                q.category
            FROM {response_table} r
            JOIN questions q ON q.id = r.question_id AND q.survey_type_id = :survey_type_id
            WHERE r.visit_id = :visit_id
            ORDER BY {question_order_col}
            """
        ),
        {"visit_id": visit_id, "survey_type_id": survey_type_id},
    ).mappings().all()

    responses = [
        {
            "response_id": str(row["id"]),
            "question_id": row["question_id"],
            "question_number": row["question_number"] if row["question_number"] else row["question_id"],
            "question_text": row["question_text"],
            "question_type": row["input_type"],
            "category": row["category"] or "Uncategorized",
            "score": row["score"],
            "answer_text": row["answer_text"],
            "verbatim": row["verbatim"],
            "actions": normalize_actions_value(row["actions"]),
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        }
        for row in response_rows
    ]

    mandatory_counts_row = db.execute(
        text(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN q.is_mandatory = true AND (CASE WHEN COALESCE(q.input_type, 'score') = 'score' THEN
                    r.score IS NOT NULL AND (q.score_min IS NULL OR r.score >= q.score_min)
                    AND (q.score_max IS NULL OR r.score <= q.score_max)
                WHEN q.input_type = 'yes_no' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('y','n','yes','no')
                WHEN q.input_type = 'always_sometimes_never' THEN lower(trim(COALESCE(r.answer_text, ''))) IN ('always','sometimes','monthly','never')
                ELSE length(trim(COALESCE(r.answer_text, ''))) > 0 END) THEN 1 ELSE 0 END), 0) AS mandatory_answered_count,
                COALESCE(SUM(CASE WHEN q.is_mandatory = true THEN 1 ELSE 0 END), 0) AS mandatory_total_count
            FROM questions q
            JOIN visits v ON v.survey_type_id = q.survey_type_id
            LEFT JOIN {response_table} r
                ON r.visit_id = v.id
                AND r.question_id = q.id
            WHERE v.id = :visit_id
            """
        ),
        {"visit_id": visit_id},
    ).fetchone()

    mandatory_answered_count = int(mandatory_counts_row[0] or 0) if mandatory_counts_row else 0
    mandatory_total_count = int(mandatory_counts_row[1] or 0) if mandatory_counts_row else 0

    return {
        "id": visit_row["id"],
        "business_id": None,
        "business_name": visit_row["location_name"],
        "representative_id": visit_row["representative_id"],
        "representative_name": None,
        "visit_date": visit_row["visit_date"].isoformat() if visit_row["visit_date"] else None,
        "visit_type": visit_row["visit_type"],
        "status": visit_row["status"],
        "location_id": visit_row["location_id"],
        "location_name": visit_row["location_name"],
        "business_priority": None,
        "account_executive_name": None,
        "team_member_names": [],
        "submitted_by_name": None,
        "submitted_by_email": None,
        "submitted_at": None,
        "visit_time": visit_row["visit_time"],
        "purpose_of_visit": visit_row["purpose_of_visit"],
        "staff_on_duty": visit_row["staff_on_duty"],
        "shopper_name": visit_row["shopper_name"],
        "report_completed_date": visit_row["report_completed_date"].isoformat() if visit_row["report_completed_date"] else None,
        "mandatory_answered_count": mandatory_answered_count,
        "mandatory_total_count": mandatory_total_count,
        "is_started": len(responses) > 0,
        "is_completed": mandatory_total_count > 0 and mandatory_answered_count >= mandatory_total_count,
        "responses": responses,
    }


@router.post("/visits/{visit_id}/responses")
async def create_mystery_response(
    visit_id: str,
    payload: MysteryResponsePayload,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    ensure_mystery_visit_access(db, visit_id, current_user)
    _require_mystery_question(db, payload.question_id, survey_type_id)
    response_table = get_response_table(db)
    if not response_table:
        raise HTTPException(status_code=500, detail="No response table found")

    question_row = db.execute(
        text(
            """
            SELECT id, question_text, input_type, score_min, score_max, is_mandatory
            FROM questions
            WHERE id = :question_id AND survey_type_id = :survey_type_id
            """
        ),
        {"question_id": payload.question_id, "survey_type_id": survey_type_id},
    ).mappings().first()
    if not question_row:
        raise HTTPException(status_code=404, detail="Question not found")

    validate_mystery_response(question_row, payload)

    visit_exists = db.execute(text("SELECT 1 FROM visits WHERE id = :visit_id"), {"visit_id": visit_id}).scalar()
    if not visit_exists:
        raise HTTPException(status_code=404, detail="Visit not found")

    if response_table == "b2b_visit_responses":
        # Upsert on (visit_id, question_id): a re-save updates the existing row
        # instead of inserting a duplicate. Requires the UNIQUE
        # (visit_id, question_id) constraint (migration 20260710_000029).
        row = db.execute(
            text(
                """
                INSERT INTO b2b_visit_responses (visit_id, question_id, score, answer_text, verbatim, actions)
                VALUES (:visit_id, :question_id, :score, :answer_text, :verbatim, :actions)
                ON CONFLICT (visit_id, question_id) DO UPDATE SET
                    score = EXCLUDED.score,
                    answer_text = EXCLUDED.answer_text,
                    verbatim = EXCLUDED.verbatim,
                    actions = EXCLUDED.actions,
                    updated_at = NOW()
                RETURNING id, question_id, score, answer_text, verbatim, actions, created_at
                """
            ),
            {
                "visit_id": visit_id,
                "question_id": payload.question_id,
                "score": payload.score,
                "answer_text": payload.answer_text,
                "verbatim": payload.verbatim,
                "actions": json.dumps(payload.actions or []),
            },
        ).fetchone()
    else:
        row = db.execute(
            text(
                """
                INSERT INTO responses (visit_id, question_id, score, answer_text, verbatim, action_required, action_owner, action_timeframe, action_support_needed)
                VALUES (:visit_id, :question_id, :score, :answer_text, :verbatim, NULL, NULL, NULL, NULL)
                RETURNING id, question_id, score, answer_text, verbatim
                """
            ),
            {
                "visit_id": visit_id,
                "question_id": payload.question_id,
                "score": payload.score,
                "answer_text": payload.answer_text,
                "verbatim": payload.verbatim,
            },
        ).fetchone()

    upsert_mystery_answer(db, visit_id, payload.question_id, payload.score, payload.answer_text, payload.verbatim, payload.actions)
    db.commit()

    response_payload = {
        "response_id": str(row[0]),
        "question_id": row[1],
        "visit_id": visit_id,
        "score": row[2],
        "answer_text": row[3],
        "verbatim": row[4],
        "actions": normalize_actions_value(row[5]) if response_table == "b2b_visit_responses" else (payload.actions or []),
    }
    return response_payload


@router.put("/visits/{visit_id}/responses/{response_id}")
async def update_mystery_response(
    visit_id: str,
    response_id: str,
    payload: MysteryResponsePayload,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    ensure_mystery_visit_access(db, visit_id, current_user)
    _require_mystery_question(db, payload.question_id, survey_type_id)

    question_row = db.execute(
        text(
            """
            SELECT id, question_text, input_type, score_min, score_max, is_mandatory
            FROM questions
            WHERE id = :question_id AND survey_type_id = :survey_type_id
            """
        ),
        {"question_id": payload.question_id, "survey_type_id": survey_type_id},
    ).mappings().first()
    if not question_row:
        raise HTTPException(status_code=404, detail="Question not found")

    validate_mystery_response(question_row, payload)

    # The mystery survey UI reads/writes mystery_shopper_answers (integer ids),
    # so response_id here is a mystery_shopper_answers id.
    try:
        answer_id = int(response_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="Response not found")

    row = db.execute(
        text(
            """
            UPDATE mystery_shopper_answers
            SET score = :score,
                answer_text = :answer_text,
                verbatim = :verbatim,
                actions = CAST(:actions AS jsonb),
                updated_at = NOW()
            WHERE id = :response_id AND visit_id = :visit_id AND question_id = :question_id
            RETURNING id, question_id, score, answer_text, verbatim, actions, updated_at
            """
        ),
        {
            "response_id": answer_id,
            "visit_id": visit_id,
            "question_id": payload.question_id,
            "score": payload.score,
            "answer_text": payload.answer_text,
            "verbatim": payload.verbatim,
            "actions": json.dumps(payload.actions or []),
        },
    ).fetchone()

    if not row:
        db.rollback()
        raise HTTPException(status_code=404, detail="Response not found")

    # Keep b2b_visit_responses in sync: the dashboard review reads that table,
    # so without this an edit made in the mystery survey would show stale in
    # review. Mirrors the dual-write in create_mystery_response. Keyed on
    # (visit_id, question_id) via the UNIQUE constraint (migration 20260710_000029).
    response_table = get_response_table(db)
    if response_table == "b2b_visit_responses":
        db.execute(
            text(
                """
                INSERT INTO b2b_visit_responses (visit_id, question_id, score, answer_text, verbatim, actions)
                VALUES (:visit_id, :question_id, :score, :answer_text, :verbatim, CAST(:actions AS jsonb))
                ON CONFLICT (visit_id, question_id) DO UPDATE SET
                    score = EXCLUDED.score,
                    answer_text = EXCLUDED.answer_text,
                    verbatim = EXCLUDED.verbatim,
                    actions = EXCLUDED.actions,
                    updated_at = NOW()
                """
            ),
            {
                "visit_id": visit_id,
                "question_id": row[1],
                "score": payload.score,
                "answer_text": payload.answer_text,
                "verbatim": payload.verbatim,
                "actions": json.dumps(payload.actions or []),
            },
        )

    db.commit()

    response_payload = {
        "response_id": str(row[0]),
        "question_id": row[1],
        "visit_id": visit_id,
        "score": row[2],
        "answer_text": row[3],
        "verbatim": row[4],
        "actions": normalize_actions_value(row[5]),
    }
    return response_payload


@router.put("/visits/{visit_id}/approve", dependencies=[Depends(require_roles("CX_SUPER_ADMIN", "MYSTERY_ADMIN"))])
async def approve_mystery_visit(visit_id: str, payload: dict[str, Any], db: Session = Depends(get_db)):
    _require_mystery_visit(db, visit_id)
    require_visit_state(db, visit_id, {"Pending"})

    approval_notes = (payload.get("approval_notes") if isinstance(payload, dict) else None) or None
    db.execute(
        text(
            """
            UPDATE visits
            SET status = 'Approved',
                approval_timestamp = NOW(),
                approval_notes = :approval_notes
            WHERE id = :visit_id
            """
        ),
        {"visit_id": visit_id, "approval_notes": approval_notes},
    )
    db.commit()
    return {"visit_id": visit_id, "status": "Approved", "message": "Visit approved successfully"}


@router.put("/visits/{visit_id}/reject", dependencies=[Depends(require_roles("CX_SUPER_ADMIN", "MYSTERY_ADMIN"))])
async def reject_mystery_visit(visit_id: str, payload: dict[str, Any], db: Session = Depends(get_db)):
    _require_mystery_visit(db, visit_id)
    require_visit_state(db, visit_id, {"Pending"})

    rejection_notes = (payload.get("rejection_notes") if isinstance(payload, dict) else None) or None
    db.execute(
        text(
            """
            UPDATE visits
            SET status = 'Rejected',
                review_timestamp = NOW(),
                rejection_notes = :rejection_notes
            WHERE id = :visit_id
            """
        ),
        {"visit_id": visit_id, "rejection_notes": rejection_notes},
    )
    db.commit()
    return {"visit_id": visit_id, "status": "Rejected", "message": "Visit rejected successfully"}


@router.put("/visits/{visit_id}/needs-changes", dependencies=[Depends(require_roles("CX_SUPER_ADMIN", "MYSTERY_ADMIN"))])
async def request_mystery_changes(visit_id: str, payload: dict[str, Any], db: Session = Depends(get_db)):
    _require_mystery_visit(db, visit_id)
    require_visit_state(db, visit_id, {"Pending"})

    change_notes = (payload.get("change_notes") if isinstance(payload, dict) else None) or None
    db.execute(
        text(
            """
            UPDATE visits
            SET status = 'Draft',
                review_timestamp = NOW(),
                change_notes = :change_notes
            WHERE id = :visit_id
            """
        ),
        {"visit_id": visit_id, "change_notes": change_notes},
    )
    db.commit()
    return {"visit_id": visit_id, "status": "Draft", "message": "Changes requested successfully"}


@router.get("/reports/surveys")
async def list_mystery_report_surveys(location_id: int, db: Session = Depends(get_db)):
    survey_type_id = _ensure_mystery_shopper_schema(db)
    rows = db.execute(
        text(
            """
            SELECT
                v.id,
                v.visit_date,
                v.status,
                l.name AS business_name,
                l.id AS location_id
            FROM visits v
            JOIN mystery_shopper_assessments m ON m.visit_id = v.id
            JOIN mystery_shopper_locations l ON l.id = m.location_id
            WHERE m.location_id = :location_id
              AND v.survey_type_id = :survey_type_id
            ORDER BY v.visit_date DESC, v.id DESC
            """
        ),
        {"location_id": location_id, "survey_type_id": survey_type_id},
    ).mappings().all()
    eligible_statuses = {"Approved", "Completed"}
    eligible = []
    ineligible = []
    for row in rows:
        item = {
            "visit_id": str(row["id"]),
            "visit_date": row["visit_date"].isoformat() if row["visit_date"] else None,
            "status": row["status"] or "Draft",
            "business_name": row["business_name"],
            "location_id": row["location_id"],
        }
        if item["status"] in eligible_statuses:
            eligible.append(item)
        else:
            item["reason"] = "Survey is not completed/approved yet"
            ineligible.append(item)
    return {"location_id": location_id, "eligible": eligible, "ineligible": ineligible}


@router.get("/reports/export")
async def export_mystery_report(
    report_type: str | None = "lifetime",
    location_id: int | None = None,
    visit_id: str | None = None,
    report_date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
): 
    payload = build_mystery_report_payload(db, report_type, location_id, visit_id, report_date, date_from, date_to)
    report_html = render_mystery_report_html(payload, getattr(current_user, "name", "Unknown User"))
    filename = build_mystery_report_filename(payload, "html")
    if download:
        return HTMLResponse(content=report_html, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    return {"filename": filename, "report_html": report_html, "report": payload}


@router.get("/reports/pdf")
async def export_mystery_report_pdf(
    report_type: str | None = "lifetime",
    location_id: int | None = None,
    visit_id: str | None = None,
    report_date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
): 
    payload = build_mystery_report_payload(db, report_type, location_id, visit_id, report_date, date_from, date_to)
    pdf_bytes = render_mystery_report_pdf(payload, getattr(current_user, "name", "Unknown User"))
    filename = build_mystery_report_filename(payload, "pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/reports/email")
async def email_mystery_report(
    request: MysteryReportEmailRequest,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from = (
        os.getenv("SMTP_FROM", "").strip()
        or os.getenv("SMTP_EMAIL", "").strip()
        or os.getenv("STMP_EMAIL", "").strip()
        or smtp_user
    )
    smtp_use_tls_raw = os.getenv("SMTP_USE_TLS", "").strip().lower()
    smtp_use_ssl_raw = os.getenv("SMTP_USE_SSL", "").strip().lower()
    smtp_use_tls = (smtp_port == 587) if smtp_use_tls_raw == "" else smtp_use_tls_raw in {"1", "true", "yes"}
    smtp_use_ssl = (smtp_port == 465) if smtp_use_ssl_raw == "" else smtp_use_ssl_raw in {"1", "true", "yes"}

    if not smtp_host or not smtp_from:
        raise HTTPException(status_code=400, detail="SMTP is not configured. Set SMTP_HOST and SMTP_FROM (or SMTP_EMAIL/STMP_EMAIL).")

    payload = build_mystery_report_payload(db, request.report_type, request.location_id, request.visit_id, request.report_date, request.date_from, request.date_to)
    report_html = render_mystery_report_html(payload, getattr(current_user, "name", "Unknown User"))

    subject = request.subject or "CWSCX Mystery Shopper Report"
    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = smtp_from
    message["To"] = ", ".join(request.to)

    intro_text = request.message or "Please find the latest Mystery Shopper report below."
    message.attach(MIMEText(f"{intro_text}\n\nThis email contains an HTML report.", "plain"))
    message.attach(MIMEText(f"<p>{html_lib.escape(intro_text)}</p>{report_html}", "html"))

    try:
        smtp_client_cls = smtplib.SMTP_SSL if smtp_use_ssl else smtplib.SMTP
        with smtp_client_cls(smtp_host, smtp_port, timeout=20) as server:
            if not smtp_use_ssl:
                try:
                    server.ehlo()
                except Exception:
                    pass
                if smtp_use_tls:
                    if getattr(server, "has_extn", lambda *_args: False)("starttls"):
                        server.starttls()
                        try:
                            server.ehlo()
                        except Exception:
                            pass
                    else:
                        raise HTTPException(status_code=500, detail="SMTP server does not support STARTTLS.")
            if smtp_user and smtp_password:
                server.login(smtp_user, smtp_password)
            server.sendmail(smtp_from, list(request.to), message.as_string())
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to send report email: {exc}")

    return {"status": "sent", "recipients": request.to, "subject": subject, "summary": payload.get("summary", {})}


@router.put("/visits/{visit_id}/submit")
async def submit_mystery_visit(
    visit_id: str,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    # Schema validation rejects an uninitialized/empty module questionnaire (500).
    _ensure_mystery_shopper_schema(db)
    ensure_mystery_visit_access(db, visit_id, current_user)
    report_date = _utc_plus_4_today()

    response_table = get_mystery_answer_table(db)
    if not response_table:
        raise HTTPException(status_code=500, detail="No mystery shopper answer table found")

    require_visit_state(db, visit_id, {"Draft"})
    require_valid_completion(db, visit_id, response_table)

    db.execute(
        text("UPDATE visits SET status = 'Pending' WHERE id = :visit_id"),
        {"visit_id": visit_id},
    )
    db.execute(
        text(
            """
            UPDATE mystery_shopper_assessments
            SET report_completed_date = :report_completed_date,
                updated_at = NOW()
            WHERE visit_id = :visit_id
            """
        ),
        {"visit_id": visit_id, "report_completed_date": report_date},
    )
    db.commit()

    return {
        "visit_id": visit_id,
        "status": "Pending",
        "report_completed_date": report_date,
        "message": "Mystery Shopper visit submitted for review",
    }
