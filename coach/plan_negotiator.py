from __future__ import annotations

"""Rule-based negotiation layer between feasibility analysis and plan generation.

This layer exists between feasibility analysis and any future plan generation.
It is intended to support user-confirmation flows by exposing training cost,
expected load, and realism before plans are generated.

The module does not generate workouts, does not build plans, and does not
perform any persistence or UI work.
"""

from dataclasses import dataclass, field

from .feasibility_analyzer import FeasibilityAnalysis
from .goal_analyzer import GoalAnalysis
from .models import UserProfile
from .profile_analyzer import ProfileAnalysis

__all__ = ["NegotiationSummary", "negotiate_plan_constraints"]


@dataclass
class NegotiationSummary:
    accepted: bool
    negotiated_peak_weekly_km: float
    negotiated_max_long_run_km: float
    negotiated_training_days: int
    negotiated_target_weeks: int | None
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def negotiate_plan_constraints(
    profile: UserProfile,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    feasibility_analysis: FeasibilityAnalysis,
    target_weeks: int | None = None,
) -> NegotiationSummary:
    """Convert feasibility findings into a negotiation-oriented constraint summary."""

    weekly_days = _resolve_training_days(profile)
    negotiated_peak_weekly_km = feasibility_analysis.estimated_peak_weekly_km
    negotiated_max_long_run_km = feasibility_analysis.estimated_peak_long_run_km
    negotiated_training_days = weekly_days
    negotiated_target_weeks = target_weeks

    accepted = True
    notes = _generate_negotiation_notes(
        feasibility_analysis=feasibility_analysis,
        goal_analysis=goal_analysis,
        weekly_days=weekly_days,
        target_weeks=target_weeks,
    )
    warnings = list(feasibility_analysis.warnings)
    suggestions = list(feasibility_analysis.suggestions)

    accepted, negotiated_peak_weekly_km, negotiated_max_long_run_km, negotiated_target_weeks = (
        _apply_feasibility_adjustments(
            accepted=accepted,
            negotiated_peak_weekly_km=negotiated_peak_weekly_km,
            negotiated_max_long_run_km=negotiated_max_long_run_km,
            negotiated_target_weeks=negotiated_target_weeks,
            feasibility_analysis=feasibility_analysis,
            notes=notes,
            warnings=warnings,
        )
    )

    accepted = _apply_risk_adjustments(
        accepted=accepted,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        feasibility_analysis=feasibility_analysis,
        weekly_days=weekly_days,
        warnings=warnings,
        suggestions=suggestions,
    )

    if weekly_days <= 2 and (
        goal_analysis.goal_family in ("performance", "race")
        or goal_analysis.distance_category in ("mid", "long", "marathon")
    ):
        suggestions.append(
            "Consider increasing weekly training frequency to 3-4 days if schedule and recovery allow."
        )

    if feasibility_analysis.estimated_weekly_hours >= 7:
        warnings.append("Expected weekly training time is high.")

    if goal_analysis.goal_family in ("performance", "race") and profile_analysis.level == "beginner":
        accepted = False
        warnings.append(
            "Performance-oriented targets may be too aggressive for the current training background."
        )
        suggestions.append(
            "Consider shifting the first cycle toward completion or consistency goals."
        )

    if accepted:
        notes.append("Current goal shape appears broadly realistic.")

    return NegotiationSummary(
        accepted=accepted,
        negotiated_peak_weekly_km=round(negotiated_peak_weekly_km, 1),
        negotiated_max_long_run_km=round(negotiated_max_long_run_km, 1),
        negotiated_training_days=negotiated_training_days,
        negotiated_target_weeks=negotiated_target_weeks,
        notes=_dedupe_preserve_order(notes),
        warnings=_dedupe_preserve_order(warnings),
        suggestions=_dedupe_preserve_order(suggestions),
    )


def _resolve_training_days(profile: UserProfile) -> int:
    weekly_days = 3
    preferences = getattr(profile, "preferences", None)
    if preferences is not None:
        raw_days = getattr(preferences, "weekly_days", 3)
        try:
            weekly_days = int(raw_days)
        except (TypeError, ValueError):
            weekly_days = 3
    return max(1, min(7, weekly_days))


def _apply_feasibility_adjustments(
    *,
    accepted: bool,
    negotiated_peak_weekly_km: float,
    negotiated_max_long_run_km: float,
    negotiated_target_weeks: int | None,
    feasibility_analysis: FeasibilityAnalysis,
    notes: list[str],
    warnings: list[str],
) -> tuple[bool, float, float, int | None]:
    if feasibility_analysis.feasible:
        return (
            accepted,
            negotiated_peak_weekly_km,
            negotiated_max_long_run_km,
            negotiated_target_weeks,
        )

    accepted = False
    negotiated_peak_weekly_km *= 0.9
    negotiated_max_long_run_km *= 0.9

    if feasibility_analysis.recommended_weeks is not None:
        if negotiated_target_weeks is None:
            negotiated_target_weeks = feasibility_analysis.recommended_weeks
        else:
            negotiated_target_weeks = max(
                negotiated_target_weeks, feasibility_analysis.recommended_weeks
            )

    notes.append("The original goal shape appears aggressive relative to the requested timeline.")
    notes.append(
        "Negotiated peak load was reduced slightly to reflect a more conservative first-pass build."
    )
    warnings.append("Original goal request appears more aggressive than the current feasibility estimate supports.")

    return (
        accepted,
        negotiated_peak_weekly_km,
        negotiated_max_long_run_km,
        negotiated_target_weeks,
    )


def _apply_risk_adjustments(
    *,
    accepted: bool,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    feasibility_analysis: FeasibilityAnalysis,
    weekly_days: int,
    warnings: list[str],
    suggestions: list[str],
) -> bool:
    if feasibility_analysis.risk_level != "high":
        return accepted

    accepted = False
    warnings.extend(
        [
            "Progression risk is high for the current training background.",
            "Likely fatigue risk is elevated if the build is pushed too quickly.",
            "Recovery pressure may be significant under the current demand estimate.",
        ]
    )
    suggestions.extend(
        [
            "Extend build duration before attempting the full target demand.",
            "Prioritize consistency before adding more quality sessions.",
            "Avoid excessive quality sessions in the first cycle.",
            "Reduce target aggressiveness until the training base is more stable.",
        ]
    )
    return accepted


def _generate_negotiation_notes(
    *,
    feasibility_analysis: FeasibilityAnalysis,
    goal_analysis: GoalAnalysis,
    weekly_days: int,
    target_weeks: int | None,
) -> list[str]:
    notes = [
        "This summary exists before plan generation and is intended for future confirmation flows.",
        f"Estimated peak weekly distance demand: {feasibility_analysis.estimated_peak_weekly_km:.1f} km.",
        f"Estimated peak long-run demand: {feasibility_analysis.estimated_peak_long_run_km:.1f} km.",
        f"Estimated weekly training time at peak: {feasibility_analysis.estimated_weekly_hours:.1f} hours.",
        f"Current weekly training frequency assumption: {weekly_days} day(s) per week.",
        f"Goal family under negotiation: {goal_analysis.goal_family}.",
    ]

    if target_weeks is not None:
        notes.append(f"Requested timeline under negotiation: {target_weeks} week(s).")
    if feasibility_analysis.recommended_weeks is not None:
        notes.append(
            f"Recommended minimum timeline estimate: {feasibility_analysis.recommended_weeks} week(s)."
        )

    return notes


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
