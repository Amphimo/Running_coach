from __future__ import annotations

"""Shared lightweight constraint taxonomy for V2 planning.

Not all constraints are equally important. Hard safety constraints protect the
runner from unsafe plan output. Structural constraints improve realism and
coherence but should tolerate reasonable trade-offs. Coaching-preference
constraints express quality preferences and should remain flexible instead of
forcing unnecessary repair loops.

This module intentionally stays lightweight. It provides only a shared
category/severity philosophy so validators, reviewers, and adjusters can build
on the same foundation without redesigning the architecture.
"""

from enum import Enum

__all__ = [
    "ConstraintCategory",
    "CONSTRAINT_CATEGORY_DEFAULT_SEVERITY",
    "ISSUE_CATEGORY_MAP",
    "get_constraint_category",
    "get_default_severity_for_category",
]


class ConstraintCategory(str, Enum):
    """High-level taxonomy for plan constraints."""

    HARD_SAFETY = "HARD_SAFETY"
    STRUCTURAL = "STRUCTURAL"
    COACHING_PREFERENCE = "COACHING_PREFERENCE"


CONSTRAINT_CATEGORY_DEFAULT_SEVERITY = {
    ConstraintCategory.HARD_SAFETY: "critical",
    ConstraintCategory.STRUCTURAL: "warning",
    ConstraintCategory.COACHING_PREFERENCE: "info",
}


ISSUE_CATEGORY_MAP = {
    "weekly_growth_exceeded": ConstraintCategory.HARD_SAFETY,
    "forbidden_workout_detected": ConstraintCategory.HARD_SAFETY,
    "high_risk_intensity_violation": ConstraintCategory.HARD_SAFETY,
    "intensity_policy_violation": ConstraintCategory.HARD_SAFETY,
    "completion_overdistance": ConstraintCategory.HARD_SAFETY,
    "stacked_fatigue": ConstraintCategory.HARD_SAFETY,
    "consecutive_quality_days": ConstraintCategory.HARD_SAFETY,
    "taper_violation": ConstraintCategory.HARD_SAFETY,
    "empty_week": ConstraintCategory.HARD_SAFETY,
    "lsd_capacity_exceeded": ConstraintCategory.HARD_SAFETY,
    "lsd_ratio_exceeded": ConstraintCategory.STRUCTURAL,
    "easy_run_role_violation": ConstraintCategory.STRUCTURAL,
    "tempo_role_violation": ConstraintCategory.STRUCTURAL,
    "missing_medium_aerobic_support": ConstraintCategory.STRUCTURAL,
    "quality_session_limit_exceeded": ConstraintCategory.STRUCTURAL,
    "weekly_volume_mismatch": ConstraintCategory.STRUCTURAL,
    "support_imbalance": ConstraintCategory.STRUCTURAL,
    "lsd_easy_imbalance": ConstraintCategory.STRUCTURAL,
    "lsd_day_overload": ConstraintCategory.STRUCTURAL,
    "single_day_overload": ConstraintCategory.STRUCTURAL,
    "quality_too_small": ConstraintCategory.COACHING_PREFERENCE,
    "workout_identity_blur": ConstraintCategory.COACHING_PREFERENCE,
    "slight_quality_density": ConstraintCategory.COACHING_PREFERENCE,
    "minor_progression_irregularity": ConstraintCategory.COACHING_PREFERENCE,
}


def get_constraint_category(code: str) -> str:
    """Return a category string for an issue code.

    Unknown issues default to STRUCTURAL so the system remains conservative
    without treating every new issue as a hard safety failure.
    """

    return ISSUE_CATEGORY_MAP.get(code, ConstraintCategory.STRUCTURAL).value


def get_default_severity_for_category(category: str) -> str:
    """Return the baseline severity for a constraint category."""

    return CONSTRAINT_CATEGORY_DEFAULT_SEVERITY[
        ConstraintCategory(category)
    ]
