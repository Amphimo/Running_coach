from __future__ import annotations

"""Stable response contract for Running_Couch V2 previews.

Preview dataclasses are useful inside Python, but frontend, API, mobile, CLI,
and export layers need a stable JSON-safe boundary. This module converts the
presentation-oriented PreviewPlanSummary into a plain dictionary payload while
keeping internal planning objects private.

The schema version is explicit so future changes can add fields or revise
semantics without silently breaking clients that depend on this contract.
"""

from typing import Any, cast

from .plan_preview import PreviewPlanSummary
from .response_schema import PreviewResponse

__all__ = ["build_preview_response"]

SCHEMA_VERSION = "preview.v1"
GENERATED_BY = "Running_Couch V2"


def build_preview_response(
    preview: PreviewPlanSummary,
) -> PreviewResponse:
    """Convert a preview summary into a stable JSON-safe response payload.

    This function is the future boundary between backend planning code and
    UI/API consumers. It intentionally exposes only user-facing summary data,
    not raw DraftPlan objects, validator findings, adjustment internals, or
    analysis dataclasses.
    """

    response: PreviewResponse = {
        "status": str(preview.preview_status),
        "overview": {
            "plan_style": str(preview.overview.plan_style),
            "weekly_structure": str(preview.overview.weekly_structure),
            "peak_weekly_km": float(preview.overview.peak_weekly_km),
            "peak_long_run_km": float(preview.overview.peak_long_run_km),
            "training_density": str(preview.overview.training_density),
            "coaching_focus": str(preview.overview.coaching_focus),
        },
        "goal": {
            "strategy_name": str(preview.strategy_name),
            "goal_family": str(preview.goal_family),
            "performance_focus": bool(preview.performance_focus),
        },
        "readiness": {
            "feasible": bool(preview.feasible),
            "risk_level": str(preview.risk_level),
            "review_score": float(preview.final_review_score),
        },
        "messages": [str(message) for message in preview.key_messages],
        "warnings": [str(warning) for warning in preview.warnings],
        "weeks": [
            {
                "week_number": int(week.week_number),
                "target_weekly_km": float(week.target_weekly_km),
                "longest_run_km": float(week.longest_run_km),
                "quality_sessions": [str(item) for item in week.quality_sessions],
                "workout_types": [str(item) for item in week.workout_types],
                "summary": str(week.summary),
            }
            for week in preview.weekly_previews
        ],
        "meta": {
            "schema_version": SCHEMA_VERSION,
            "generated_by": GENERATED_BY,
        },
    }
    return cast(PreviewResponse, _json_safe(response))


def _json_safe(value: Any) -> Any:
    """Normalize nested values to basic JSON-safe Python types."""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return str(value)
