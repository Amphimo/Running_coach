from __future__ import annotations

"""Strategy metadata selection for later plan building.

`ProfileAnalysis` describes the user's current capacity and injury-risk
assessment.

`GoalAnalysis` describes the user's interpreted training intention.

`StrategySelection` describes the planning strategy that should be used later
by a plan builder.

This module only selects strategy metadata. It does not build workouts, does
not generate plans, and does not contain workout construction logic.

Completion and performance goals need different structures. Completion plans
should remain conservative and consistency-driven, while performance plans
need explicit quality support such as tempo and interval work.
"""

from dataclasses import dataclass, field

from .goal_analyzer import GoalAnalysis
from .profile_analyzer import ProfileAnalysis

__all__ = ["StrategySelection", "select_strategy"]


@dataclass
class StrategySelection:
    """Selected strategy metadata derived from profile and goal analysis."""

    strategy_name: str
    long_run_policy: str
    intensity_policy: str
    progression_policy: str
    notes: list[str] = field(default_factory=list)


def select_strategy(
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> StrategySelection:
    """Select planning strategy metadata from profile and goal analysis."""

    notes: list[str] = []

    strategy_name = _select_strategy_name(goal_analysis)
    long_run_policy = _select_long_run_policy(goal_analysis)
    intensity_policy = _select_intensity_policy(profile_analysis, goal_analysis)
    progression_policy = _select_progression_policy(profile_analysis)

    notes.append(f"Selected strategy: {strategy_name}.")
    notes.append(f"Long run policy: {long_run_policy}.")
    notes.append(f"Intensity policy: {intensity_policy}.")
    notes.append(f"Progression policy: {progression_policy}.")

    if profile_analysis.risk_level == "high":
        notes.append("High risk profile forces conservative intensity handling.")
    elif not profile_analysis.quality_allowed:
        notes.append("Profile analysis does not allow quality sessions yet.")

    if goal_analysis.goal_family in ("performance", "race"):
        notes.append("Goal analysis emphasizes event performance outcomes.")
    elif goal_analysis.goal_family == "volume":
        notes.append("Goal analysis emphasizes volume accumulation.")
    elif goal_analysis.goal_family == "completion":
        notes.append("Goal analysis emphasizes completion and durable endurance.")
    if goal_analysis.performance_focus:
        notes.append("Explicit or inferred goal intent favors a performance-oriented structure.")
    else:
        notes.append("Explicit or inferred goal intent favors a completion-oriented structure.")

    return StrategySelection(
        strategy_name=strategy_name,
        long_run_policy=long_run_policy,
        intensity_policy=intensity_policy,
        progression_policy=progression_policy,
        notes=notes,
    )


def _select_strategy_name(goal_analysis: GoalAnalysis) -> str:
    goal_family = goal_analysis.goal_family
    distance_category = goal_analysis.distance_category

    if goal_family == "volume":
        return "volume_building"

    if goal_analysis.performance_focus and distance_category == "short":
        return "five_k_performance"

    if goal_analysis.performance_focus and distance_category == "mid":
        return "ten_k_performance"

    if goal_family == "completion" and distance_category == "short":
        return "five_k_completion"

    if goal_family == "completion" and distance_category == "mid":
        return "ten_k_completion"

    if goal_family in ("performance", "race") and distance_category == "short":
        return "five_k_performance"

    if goal_family in ("performance", "race") and distance_category == "mid":
        return "ten_k_performance"

    if distance_category == "long":
        return "endurance_event"

    if distance_category == "marathon":
        return "marathon_event"

    return "general_fitness"


def _select_long_run_policy(goal_analysis: GoalAnalysis) -> str:
    if goal_analysis.goal_family == "volume":
        return "standard"

    if not goal_analysis.requires_long_run:
        return "none"

    if goal_analysis.distance_category == "short":
        return "minimal"

    if goal_analysis.distance_category in ("mid", "long"):
        return "standard"

    if goal_analysis.distance_category == "marathon":
        return "extended"

    return "none"


def _select_intensity_policy(
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> str:
    if profile_analysis.risk_level == "high":
        return "low_intensity_only"

    if not profile_analysis.quality_allowed:
        return "low_intensity_only"

    if goal_analysis.performance_focus or goal_analysis.goal_family in ("performance", "race"):
        return "performance_quality"

    return "controlled_quality"


def _select_progression_policy(profile_analysis: ProfileAnalysis) -> str:
    if profile_analysis.risk_level == "high" or profile_analysis.level == "beginner":
        return "conservative"

    if profile_analysis.risk_level == "low" and profile_analysis.level == "advanced":
        return "aggressive"

    return "standard"
