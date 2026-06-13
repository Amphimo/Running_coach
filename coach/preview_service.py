from __future__ import annotations

"""Shared backend boundary for preview generation.

Flask/Jinja routes, Flask JSON APIs, Vue/FastAPI integrations, and developer
tools should call this service when they need a preview response. UI layers
should not reach into DraftPlan, validators, reviewers, or adjusters directly.
"""

from coach.models import UserProfile
from coach.planning_pipeline import build_reviewed_draft_plan
from coach.plan_preview import build_preview_summary
from coach.response_formatter import build_preview_response
from coach.response_schema import PreviewResponse


def build_preview_response_for_profile(
    profile: UserProfile,
    weeks: int = 8,
) -> PreviewResponse:
    pipeline_result = build_reviewed_draft_plan(profile, weeks=weeks)
    preview = build_preview_summary(pipeline_result)
    response = build_preview_response(preview)
    return response
