from __future__ import annotations

"""Profile analysis for pre-planning capacity assessment.

`UserProfile` stores raw user input such as weekly volume, longest recent run,
weekly training days, and self-reported injury risk.

`ProfileAnalysis` stores the system's interpreted training capacity and risk
assessment derived from that raw input.

This module is intentionally goal-independent. It should be used before any
goal-specific planning logic, and it must not generate training plans.
"""

from dataclasses import dataclass, field

from .models import UserProfile

__all__ = ["ProfileAnalysis", "analyse_profile"]


@dataclass
class ProfileAnalysis:
    """Structured interpretation of a user's current training profile."""

    level: str
    risk_level: str
    safe_weekly_growth: float
    max_long_run_km: float
    quality_allowed: bool
    notes: list[str] = field(default_factory=list)


def analyse_profile(profile: UserProfile) -> ProfileAnalysis:
    """Analyse raw profile data into a goal-independent training assessment."""

    weekly_km = float(profile.current_weekly_km)
    longest_run_km = float(profile.longest_run_km)
    weekly_days = int(profile.preferences.weekly_days)
    injury_risk = profile.preferences.injury_risk

    notes: list[str] = []

    if weekly_km < 10 or longest_run_km < 3:
        level = "beginner"
    elif weekly_km < 30 or longest_run_km < 10:
        level = "intermediate"
    else:
        level = "advanced"

    if injury_risk == "high":
        risk_level = "high"
        safe_weekly_growth = 0.03
        quality_allowed = False
        notes.append("High injury risk profile: keep progression conservative.")
    elif injury_risk == "low":
        risk_level = "low"
        safe_weekly_growth = 0.08
        quality_allowed = True
        notes.append("Low injury risk profile: progression can be more aggressive.")
    else:
        risk_level = "normal"
        safe_weekly_growth = 0.06
        quality_allowed = level != "beginner"
        notes.append("Normal injury risk profile: use standard weekly progression.")

    max_long_run_km = max(longest_run_km * 1.2, 3.0)

    notes.append(
        f"Training frequency observed from profile: {weekly_days} day(s) per week."
    )

    if level == "beginner":
        notes.append("Beginner profile: delay quality work until basic volume is stable.")
    elif level == "intermediate":
        notes.append("Intermediate profile: basic endurance is established.")
    else:
        notes.append("Advanced profile: current training base supports higher workload.")

    notes.append(
        f"Long run cap derived from recent longest run: {max_long_run_km:.1f} km."
    )

    return ProfileAnalysis(
        level=level,
        risk_level=risk_level,
        safe_weekly_growth=safe_weekly_growth,
        max_long_run_km=max_long_run_km,
        quality_allowed=quality_allowed,
        notes=notes,
    )
