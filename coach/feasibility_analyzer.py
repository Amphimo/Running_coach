from __future__ import annotations

"""Pre-planning feasibility analysis for training realism and readiness.

This module exists before plan generation. It evaluates whether a goal looks
realistic for the current user profile and whether the requested timeline is
aggressive.

It is designed to support future negotiation and user-confirmation flows by
estimating likely training demand, peak load, and timeline pressure.

This module does not generate workouts or plans.
"""

from dataclasses import dataclass, field
from typing import Optional

from .goal_analyzer import GoalAnalysis
from .models import UserProfile
from .profile_analyzer import ProfileAnalysis

__all__ = ["FeasibilityAnalysis", "analyse_feasibility"]


@dataclass
class FeasibilityAnalysis:
    feasible: bool
    risk_level: str
    recommended_weeks: int | None
    estimated_peak_weekly_km: float
    estimated_peak_long_run_km: float
    estimated_weekly_hours: float
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def analyse_feasibility(
    profile: UserProfile,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    target_weeks: int | None = None,
) -> FeasibilityAnalysis:
    """Evaluate training realism and likely load before draft-plan generation."""

    current_weekly_km, longest_run_km, weekly_days = _resolve_baseline_inputs(profile)
    estimated_peak_weekly_km = round(
        _estimate_peak_weekly_km(current_weekly_km, goal_analysis), 1
    )
    estimated_peak_long_run_km = round(
        _estimate_peak_long_run_km(longest_run_km, current_weekly_km, goal_analysis), 1
    )
    estimated_weekly_hours = round(estimated_peak_weekly_km / 8.0, 1)
    recommended_weeks = _estimate_recommended_weeks(goal_analysis)

    warnings: list[str] = []
    if estimated_peak_weekly_km > current_weekly_km * 2:
        warnings.append(
            "Estimated peak weekly distance is more than double the current weekly distance."
        )
    if target_weeks is not None and recommended_weeks is not None and target_weeks < recommended_weeks:
        warnings.append(
            f"Requested timeline ({target_weeks} weeks) is below the recommended minimum ({recommended_weeks} weeks)."
        )
    if estimated_weekly_hours >= 7.0:
        warnings.append(
            f"Estimated peak training time is high at about {estimated_weekly_hours:.1f} hours per week."
        )

    feasible = True
    if target_weeks is not None and recommended_weeks is not None and target_weeks < recommended_weeks:
        feasible = False

    risk_level = _assess_risk(
        profile_analysis=profile_analysis,
        current_weekly_km=current_weekly_km,
        estimated_peak_weekly_km=estimated_peak_weekly_km,
        weekly_days=weekly_days,
        target_weeks=target_weeks,
        recommended_weeks=recommended_weeks,
        warnings=warnings,
    )

    if risk_level == "high":
        feasible = False
        warnings.append("Overall progression risk is high for the current readiness level.")

    suggestions = _generate_suggestions(
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        weekly_days=weekly_days,
        feasible=feasible,
        risk_level=risk_level,
        target_weeks=target_weeks,
        recommended_weeks=recommended_weeks,
        estimated_peak_weekly_km=estimated_peak_weekly_km,
        current_weekly_km=current_weekly_km,
    )

    return FeasibilityAnalysis(
        feasible=feasible,
        risk_level=risk_level,
        recommended_weeks=recommended_weeks,
        estimated_peak_weekly_km=estimated_peak_weekly_km,
        estimated_peak_long_run_km=estimated_peak_long_run_km,
        estimated_weekly_hours=estimated_weekly_hours,
        warnings=_dedupe_preserve_order(warnings),
        suggestions=_dedupe_preserve_order(suggestions),
    )


def _resolve_baseline_inputs(profile: UserProfile) -> tuple[float, float, int]:
    current_weekly_km = getattr(profile, "current_weekly_km", 5.0) or 5.0
    longest_run_km = getattr(profile, "longest_run_km", 3.0) or 3.0
    weekly_days = 3

    try:
        current_weekly_km = float(current_weekly_km)
    except (TypeError, ValueError):
        current_weekly_km = 5.0

    try:
        longest_run_km = float(longest_run_km)
    except (TypeError, ValueError):
        longest_run_km = 3.0

    preferences = getattr(profile, "preferences", None)
    if preferences is not None:
        raw_days = getattr(preferences, "weekly_days", 3)
        try:
            weekly_days = int(raw_days)
        except (TypeError, ValueError):
            weekly_days = 3

    current_weekly_km = current_weekly_km if current_weekly_km > 0 else 5.0
    longest_run_km = longest_run_km if longest_run_km > 0 else 3.0
    weekly_days = max(1, weekly_days)
    return current_weekly_km, longest_run_km, weekly_days


def _estimate_peak_weekly_km(
    current_weekly_km: float,
    goal_analysis: GoalAnalysis,
) -> float:
    category = goal_analysis.distance_category
    family = goal_analysis.goal_family

    if family == "volume":
        return current_weekly_km * 1.5
    if family == "completion" and category == "short":
        return max(current_weekly_km * 1.2, 15.0)
    if family in ("performance", "race") and category == "short":
        return max(current_weekly_km * 1.5, 25.0)
    if family == "completion" and category == "mid":
        return max(current_weekly_km * 1.5, 25.0)
    if family in ("performance", "race") and category == "mid":
        return max(current_weekly_km * 1.8, 35.0)
    if category == "long":
        return max(current_weekly_km * 2.0, 45.0)
    if category == "marathon":
        return max(current_weekly_km * 2.5, 55.0)
    return max(current_weekly_km * 1.2, 15.0)


def _estimate_peak_long_run_km(
    longest_run_km: float,
    current_weekly_km: float,
    goal_analysis: GoalAnalysis,
) -> float:
    category = goal_analysis.distance_category
    family = goal_analysis.goal_family

    if family == "volume":
        return longest_run_km * 1.3
    if family == "completion" and category == "short":
        return 7.0
    if family in ("performance", "race") and category == "short":
        return 9.0
    if family == "completion" and category == "mid":
        return 11.0
    if family in ("performance", "race") and category == "mid":
        return 14.0
    if category == "long":
        return 21.0
    if category == "marathon":
        return 29.0
    return max(6.0, min(current_weekly_km * 0.35, 12.0))


def _estimate_recommended_weeks(goal_analysis: GoalAnalysis) -> Optional[int]:
    category = goal_analysis.distance_category
    family = goal_analysis.goal_family

    if family == "completion" and category == "short":
        return 6
    if family in ("performance", "race") and category == "short":
        return 8
    if family == "completion" and category == "mid":
        return 8
    if family in ("performance", "race") and category == "mid":
        return 10
    if category == "long":
        return 12
    if category == "marathon":
        return 16
    return None


def _assess_risk(
    profile_analysis: ProfileAnalysis,
    current_weekly_km: float,
    estimated_peak_weekly_km: float,
    weekly_days: int,
    target_weeks: int | None,
    recommended_weeks: int | None,
    warnings: list[str],
) -> str:
    if profile_analysis.level == "beginner":
        risk_score = 2
    elif profile_analysis.level == "intermediate":
        risk_score = 1
    else:
        risk_score = 0

    if estimated_peak_weekly_km > current_weekly_km * 2:
        risk_score += 1
        warnings.append("Projected mileage jump is aggressive relative to the current baseline.")

    if weekly_days <= 2:
        risk_score += 1
        warnings.append("Weekly training frequency is low for the estimated training demand.")

    if (
        target_weeks is not None
        and recommended_weeks is not None
        and target_weeks <= max(1, recommended_weeks - 2)
    ):
        risk_score += 1
        warnings.append("Timeline is significantly below the recommended preparation window.")

    if risk_score >= 2:
        return "high"
    if risk_score == 1:
        return "normal"
    return "low"


def _generate_suggestions(
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    weekly_days: int,
    feasible: bool,
    risk_level: str,
    target_weeks: int | None,
    recommended_weeks: int | None,
    estimated_peak_weekly_km: float,
    current_weekly_km: float,
) -> list[str]:
    suggestions: list[str] = []

    if not feasible and recommended_weeks is not None:
        suggestions.append(
            f"Extend training duration to at least {recommended_weeks} weeks."
        )

    if risk_level == "high":
        suggestions.append("Prioritize consistency before quality sessions.")
        suggestions.append("Lower peak weekly km expectations for the first build cycle.")

    if estimated_peak_weekly_km > current_weekly_km * 2:
        suggestions.append("Reduce target aggressiveness or build volume in multiple phases.")

    if weekly_days <= 2:
        suggestions.append("Increase weekly training frequency if recovery and schedule allow.")

    if goal_analysis.goal_family in ("performance", "race") and profile_analysis.level == "beginner":
        suggestions.append("Consider reducing goal aggressiveness before pursuing performance-oriented targets.")

    if target_weeks is None and goal_analysis.distance_category in ("long", "marathon"):
        suggestions.append("Plan a longer runway before locking a formal event build.")

    if not suggestions:
        suggestions.append("Current goal shape appears broadly realistic; maintain steady progression.")

    return suggestions


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
