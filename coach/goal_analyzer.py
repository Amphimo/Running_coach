from __future__ import annotations

"""Goal analysis for goal-intent interpretation.

`Goal` stores raw target information such as goal type, target value, deadline,
and optional target distance.

`GoalAnalysis` stores the system's interpreted training intention derived from
that raw goal input.

This module accepts optional profile context so ambiguous event-distance goals
can be interpreted more accurately. Explicit user intent matters because
completion and performance goals require different downstream plan structure:
completion plans should stay conservative, while performance plans need more
quality support.
"""

from dataclasses import dataclass, field
from typing import Optional

from .models import Goal
from .models import UserProfile

__all__ = ["GoalAnalysis", "analyse_goal"]


@dataclass
class GoalAnalysis:
    """Structured interpretation of a user's training goal."""

    goal_family: str
    distance_category: str
    event_distance_km: float | None
    requires_long_run: bool
    allows_overdistance: bool
    priority: str
    performance_focus: bool
    notes: list[str] = field(default_factory=list)


def analyse_goal(goal: Goal, profile: UserProfile | None = None) -> GoalAnalysis:
    """Analyse raw goal data into a goal-intent summary."""

    goal_type = goal.goal_type
    notes: list[str] = []

    event_distance_km = _resolve_event_distance_km(goal)
    distance_category = _classify_distance_category(event_distance_km)
    performance_focus = _resolve_performance_focus(
        goal=goal,
        profile=profile,
        event_distance_km=event_distance_km,
        notes=notes,
    )

    if goal_type in ("weekly_km", "monthly_km"):
        goal_family = "volume"
        priority = "volume"
        notes.append("Volume goal detected from raw goal type.")
    elif goal_type in ("time_5k", "time_event"):
        goal_family = "performance"
        priority = "speed" if distance_category == "short" else "balanced"
        notes.append("Time-based goal detected: prioritize performance improvement.")
    elif goal_type == "race_plan":
        goal_family = "race"
        priority = "balanced"
        notes.append("Race goal detected from raw goal type.")
    elif goal_type == "distance_event":
        if performance_focus:
            goal_family = "performance"
            priority = "speed" if distance_category == "short" else "balanced"
            notes.append(
                "Distance-event goal was interpreted as performance-oriented rather than completion-only."
            )
        else:
            goal_family = "completion"
            priority = "endurance"
            notes.append(
                "Distance-event goal was interpreted as completion-oriented and kept conservative."
            )
    else:
        goal_family = "general"
        priority = "balanced" if performance_focus else "general"
        notes.append("Unknown goal type: falling back to general handling.")

    requires_long_run = _requires_long_run(goal_family, distance_category)
    allows_overdistance = _allows_overdistance(goal_family)

    if event_distance_km is None:
        notes.append("No event distance resolved from goal data.")
    else:
        notes.append(f"Resolved event distance: {event_distance_km:.1f} km.")
        notes.append(f"Distance category classified as: {distance_category}.")

    if requires_long_run:
        notes.append("Goal analysis indicates long-run support is required.")
    else:
        notes.append("Goal analysis indicates long-run support is not required.")

    if allows_overdistance:
        notes.append("Overdistance training is allowed for this goal family.")
    else:
        notes.append("Overdistance training is not allowed for this goal family.")

    return GoalAnalysis(
        goal_family=goal_family,
        distance_category=distance_category,
        event_distance_km=event_distance_km,
        requires_long_run=requires_long_run,
        allows_overdistance=allows_overdistance,
        priority=priority,
        performance_focus=performance_focus,
        notes=notes,
    )


def _resolve_performance_focus(
    *,
    goal: Goal,
    profile: UserProfile | None,
    event_distance_km: float | None,
    notes: list[str],
) -> bool:
    """Resolve whether the user intent is performance-oriented.

    Explicit user intent takes precedence. When intent is omitted, use
    deterministic heuristics so first-time completion plans stay simple while
    trained runners with performance language receive quality structure.
    """

    if goal.performance_focus is True:
        notes.append("Explicit goal intent marks this goal as performance-oriented.")
        return True
    if goal.performance_focus is False:
        notes.append("Explicit goal intent marks this goal as completion-oriented.")
        return False

    if goal.goal_type in ("time_5k", "time_event"):
        notes.append("Time-based goal implies performance intent.")
        return True

    score = 0
    note_text = (goal.note or "").lower()
    performance_keywords = ("race", "performance", "sub", "pace", "improve", "pb", "pr", "time")
    completion_keywords = ("finish", "complete", "completion", "first", "beginner", "survive")

    if any(keyword in note_text for keyword in performance_keywords):
        score += 2
        notes.append("Goal note contains performance-oriented language.")
    if any(keyword in note_text for keyword in completion_keywords):
        score -= 2
        notes.append("Goal note contains completion-oriented language.")

    if profile is not None:
        if getattr(profile, "current_5k_time_sec", None):
            score += 2
            notes.append("Existing 5K result suggests the athlete is pursuing performance rather than first-time completion.")

        current_weekly_km = float(getattr(profile, "current_weekly_km", 0.0) or 0.0)
        longest_run_km = float(getattr(profile, "longest_run_km", 0.0) or 0.0)

        if current_weekly_km >= 25:
            score += 1
            notes.append("Current weekly volume indicates a developed enough base to support performance-oriented planning.")
        elif current_weekly_km < 15:
            score -= 1
            notes.append("Low weekly volume leans toward completion-oriented planning.")

        if event_distance_km is not None and longest_run_km >= event_distance_km * 0.7:
            score += 1
            notes.append("Recent longest run suggests existing event-specific durability.")
        elif longest_run_km < 5:
            score -= 1
            notes.append("Short recent longest run suggests a completion-first build is safer.")

    performance_focus = score > 0
    if performance_focus:
        notes.append("Inferred goal intent: performance-oriented.")
    else:
        notes.append("Inferred goal intent: completion-oriented.")
    return performance_focus


def _resolve_event_distance_km(goal: Goal) -> Optional[float]:
    """Resolve the effective event distance from the raw Goal object."""

    if goal.goal_type == "time_5k":
        return 5.0

    if goal.goal_type == "time_event" and goal.target_distance_km is not None:
        return float(goal.target_distance_km)

    if goal.goal_type in ("distance_event", "race_plan"):
        return float(goal.target_value)

    return None


def _classify_distance_category(event_distance_km: float | None) -> str:
    if event_distance_km is None:
        return "none"
    if event_distance_km <= 5:
        return "short"
    if event_distance_km <= 10:
        return "mid"
    if event_distance_km <= 21.1:
        return "long"
    return "marathon"


def _requires_long_run(goal_family: str, distance_category: str) -> bool:
    if goal_family == "volume":
        return True
    if goal_family == "completion":
        return distance_category != "short"
    if goal_family in ("performance", "race"):
        return distance_category != "none"
    return False


def _allows_overdistance(goal_family: str) -> bool:
    if goal_family in ("performance", "race", "volume"):
        return True
    if goal_family == "completion":
        return False
    return False
