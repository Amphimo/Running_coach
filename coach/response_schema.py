from __future__ import annotations

"""Typed response schema for Running_Couch V2 preview payloads.

TypedDict makes the response contract explicit without introducing a web
framework or validation library. It gives IDEs and future API/frontend code a
stable shape to target, reduces field-name typos, and keeps `app.py` from
treating an internally-created response like unknown external JSON.
"""

try:
    from typing import TypedDict
except ImportError:  # Python 3.7 compatibility.
    from typing_extensions import TypedDict

__all__ = [
    "OverviewPayload",
    "GoalPayload",
    "ReadinessPayload",
    "WeekPayload",
    "MetaPayload",
    "PreviewResponse",
]


class OverviewPayload(TypedDict):
    plan_style: str
    weekly_structure: str
    peak_weekly_km: float
    peak_long_run_km: float
    training_density: str
    coaching_focus: str


class GoalPayload(TypedDict):
    strategy_name: str
    goal_family: str
    performance_focus: bool


class ReadinessPayload(TypedDict):
    feasible: bool
    risk_level: str
    review_score: float


class WeekPayload(TypedDict):
    week_number: int
    target_weekly_km: float
    longest_run_km: float
    quality_sessions: list[str]
    workout_types: list[str]
    summary: str


class MetaPayload(TypedDict):
    schema_version: str
    generated_by: str


class PreviewResponse(TypedDict):
    status: str
    overview: OverviewPayload
    goal: GoalPayload
    readiness: ReadinessPayload
    messages: list[str]
    warnings: list[str]
    weeks: list[WeekPayload]
    meta: MetaPayload
