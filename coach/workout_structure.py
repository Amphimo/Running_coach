from __future__ import annotations

"""Structural validation for draft training plans.

This module validates relationships between workouts inside a draft plan.
It focuses on training-structure realism rather than simple weekly volume.

It exists before adjustment and user-preview layers so the system can detect
structurally unrealistic plans early.

This module does not modify plans and does not generate workouts.

Workout roles matter here as much as volume. Easy runs should support
recovery, aerobic runs should carry medium support, and LSD should remain the
dominant endurance session. Validating those roles keeps performance plans
realistic and prevents oversized easy runs from distorting downstream checks.
"""

from dataclasses import dataclass, field

from .constraints import classify_medium_support_distance
from .constraints import resolve_medium_support_bounds
from .draft_plan_builder import DraftPlan, DraftWeek, DraftWorkout
from .goal_analyzer import GoalAnalysis
from .profile_analyzer import ProfileAnalysis
from .strategy_rules import StrategyRules

__all__ = [
    "DEFAULT_MAX_SINGLE_DAY_RATIO",
    "DEFAULT_MAX_LSD_DAY_RATIO",
    "DEFAULT_MAX_LSD_TO_SUPPORT_RATIO",
    "DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO",
    "StructureIssue",
    "StructureValidationResult",
    "validate_workout_structure",
]


DEFAULT_MAX_SINGLE_DAY_RATIO = 0.35
DEFAULT_MAX_LSD_DAY_RATIO = 0.45
DEFAULT_MAX_LSD_TO_SUPPORT_RATIO = 1.8
DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO = 0.8
DEFAULT_MAX_WARNINGS = 3

QUALITY_TYPES = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
    "lsd",
}

REALISM_QUALITY_TYPES = {
    "tempo_run",
    "interval_run",
    "marathon_pace",
    "progression_run",
}

INTERVAL_TYPES = {
    "interval_run",
}

# Per-type quality-to-support minimum ratios.
# Interval-based sessions are shorter by design (recovery intervals, speed work),
# so they use a lower threshold (0.5) than sustained-quality sessions (0.8).
QUALITY_TO_SUPPORT_MIN_RATIO = {
    "interval_run": 0.6,
    "sprint": 0.6,
    "tempo_run": DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO,
    "marathon_pace": DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO,
    "progression_run": DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO,
}

SUPPORT_AEROBIC_TYPES = {"easy_run", "recovery_run", "run_walk", "aerobic_run"}

DAY_ORDER = {
    "Mon": 0,
    "Tue": 1,
    "Wed": 2,
    "Thu": 3,
    "Fri": 4,
    "Sat": 5,
    "Sun": 6,
}


@dataclass
class StructureIssue:
    severity: str
    week_number: int
    code: str
    message: str
    suggestion: str


@dataclass
class StructureValidationResult:
    passed: bool
    issues: list[StructureIssue]
    notes: list[str] = field(default_factory=list)


def validate_workout_structure(
    draft_plan: DraftPlan,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> StructureValidationResult:
    """Validate structural balance and training-distribution realism."""

    issues: list[StructureIssue] = []
    notes: list[str] = []

    for week in draft_plan.weeks:
        _validate_single_day_ratio(week, issues)
        _validate_lsd_day_ratio(week, issues)
        _validate_lsd_to_easy_balance(week, goal_analysis, issues)
        _validate_lsd_ratio_against_rules(week, rules, issues)
        _validate_lsd_against_profile_capacity(week, profile_analysis, rules, issues)
        _validate_easy_run_role_hierarchy(week, goal_analysis, issues)
        _validate_tempo_role_hierarchy(week, goal_analysis, issues)
        _validate_quality_workout_realism(week, goal_analysis, issues)
        _validate_workout_identity_separation(week, goal_analysis, issues)
        _detect_back_to_back_quality(week, issues)
        _validate_completion_goal_overdistance(week, goal_analysis, issues)
        _validate_missing_medium_aerobic_support(week, goal_analysis, issues)

    if not issues:
        notes.append("Workout structure appears balanced across the draft plan.")
    else:
        if not any(issue.code == "single_day_overload" for issue in issues):
            notes.append("Single-day loading appears controlled.")
        if not any(issue.code == "lsd_easy_imbalance" for issue in issues):
            notes.append("Long-run and supporting aerobic distribution appears reasonable.")
        if not any(issue.code == "quality_too_small" for issue in issues):
            notes.append("Quality workout sizing appears acceptable relative to easy runs.")
        if not any(issue.code == "stacked_fatigue" for issue in issues):
            notes.append("Quality spacing is acceptable.")
        if not any(issue.code == "missing_medium_aerobic_support" for issue in issues):
            notes.append("Medium aerobic support volume appears sufficient.")

    has_critical = any(issue.severity == "critical" for issue in issues)
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    passed = not has_critical and warning_count <= DEFAULT_MAX_WARNINGS
    return StructureValidationResult(passed=passed, issues=issues, notes=notes)


def _find_long_run(week: DraftWeek) -> DraftWorkout | None:
    for workout in week.workouts:
        if workout.workout_type == "lsd":
            return workout
    return None


def _average_support_aerobic_distance(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
) -> float | None:
    """Average distance of supporting aerobic sessions.

    For performance plans, oversized easy runs are excluded from the support
    reference so they do not create false quality-realism warnings. Aerobic
    runs should carry medium support; easy runs should not dominate it.
    """
    long_run = _find_long_run(week)
    support_distances = [
        workout.planned_km
        for workout in week.workouts
        if workout.workout_type in SUPPORT_AEROBIC_TYPES
        and not (
            goal_analysis.performance_focus
            and long_run is not None
            and workout.workout_type == "easy_run"
            and workout.planned_km > long_run.planned_km * 0.9
        )
    ]
    if not support_distances:
        return None
    return sum(support_distances) / len(support_distances)


def _quality_workout_days(week: DraftWeek) -> list[tuple[int, DraftWorkout]]:
    items: list[tuple[int, DraftWorkout]] = []
    for workout in week.workouts:
        if workout.workout_type in QUALITY_TYPES:
            items.append((DAY_ORDER.get(workout.day, 99), workout))
    items.sort(key=lambda item: item[0])
    return items


def _validate_single_day_ratio(week: DraftWeek, issues: list[StructureIssue]) -> None:
    if week.target_weekly_km <= 0:
        return

    max_allowed = week.target_weekly_km * DEFAULT_MAX_SINGLE_DAY_RATIO
    for workout in week.workouts:
        if workout.workout_type == "lsd":
            continue
        if workout.planned_km > max_allowed:
            issues.append(
                StructureIssue(
                    severity="warning",
                    week_number=week.week_number,
                    code="single_day_overload",
                    message=(
                        f"{workout.workout_type} on {workout.day} is {workout.planned_km:.1f} km, "
                        f"above the single-day ratio limit of {max_allowed:.1f} km."
                    ),
                    suggestion="Reduce the largest session or redistribute volume across the week.",
                )
            )


def _validate_lsd_day_ratio(week: DraftWeek, issues: list[StructureIssue]) -> None:
    """Check that LSD doesn't dominate the week's volume on its own."""
    long_run = _find_long_run(week)
    if long_run is None or week.target_weekly_km <= 0:
        return

    max_allowed = week.target_weekly_km * DEFAULT_MAX_LSD_DAY_RATIO
    if long_run.planned_km > max_allowed:
        issues.append(
            StructureIssue(
                severity="warning",
                week_number=week.week_number,
                code="lsd_day_overload",
                message=(
                    f"LSD distance {long_run.planned_km:.1f} km is {long_run.planned_km / week.target_weekly_km * 100:.0f}% "
                    f"of weekly volume ({week.target_weekly_km:.1f} km), "
                    f"above the structural limit of {DEFAULT_MAX_LSD_DAY_RATIO * 100:.0f}%."
                ),
                suggestion="Reduce the long run or increase total weekly volume to restore balance.",
            )
        )


def _validate_lsd_ratio_against_rules(
    week: DraftWeek,
    rules: StrategyRules,
    issues: list[StructureIssue],
) -> None:
    long_run = _find_long_run(week)
    if long_run is None or week.target_weekly_km <= 0:
        return

    max_allowed = week.target_weekly_km * rules.max_long_run_ratio
    if long_run.planned_km > max_allowed:
        issues.append(
            StructureIssue(
                severity="critical",
                week_number=week.week_number,
                code="lsd_ratio_exceeded",
                message=(
                    f"LSD distance {long_run.planned_km:.1f} km exceeds the strategy ratio limit "
                    f"of {max_allowed:.1f} km for this week."
                ),
                suggestion="Reduce the long run or redistribute volume into other sessions.",
            )
        )


def _validate_lsd_against_profile_capacity(
    week: DraftWeek,
    profile_analysis: ProfileAnalysis,
    rules: StrategyRules,
    issues: list[StructureIssue],
) -> None:
    long_run = _find_long_run(week)
    if long_run is None:
        return

    max_supported = profile_analysis.max_long_run_km * rules.long_run_multiplier
    
    if long_run.planned_km > max_supported:
        severity = "critical" if long_run.planned_km > max_supported * 1.1 else "warning"
        issues.append(
            StructureIssue(
                severity=severity,
                week_number=week.week_number,
                code="lsd_capacity_exceeded",
                message=(
                    f"LSD distance {long_run.planned_km:.1f} km exceeds the profile-derived long-run "
                    f"capacity of {max_supported:.1f} km."
                ),
                suggestion="Shorten the long run or improve supporting training base before extending it.",
            )
        )


def _validate_lsd_to_easy_balance(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    long_run = _find_long_run(week)
    if long_run is None:
        return

    average_support = _average_support_aerobic_distance(week, goal_analysis)
    if average_support is None or average_support <= 0:
        return

    max_allowed = average_support * DEFAULT_MAX_LSD_TO_SUPPORT_RATIO
    if long_run.planned_km > max_allowed:
        severity = "critical" if long_run.planned_km > max_allowed * 1.15 else "warning"
        issues.append(
            StructureIssue(
                severity=severity,
                week_number=week.week_number,
                code="lsd_easy_imbalance",
                message=(
                    f"LSD distance {long_run.planned_km:.1f} km is oversized relative to average supporting aerobic distance "
                    f"{average_support:.1f} km."
                ),
                suggestion="Shorten the long run or increase supporting aerobic volume.",
            )
        )


def _validate_quality_workout_realism(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    average_support = _average_support_aerobic_distance(week, goal_analysis)
    if average_support is None or average_support <= 0:
        return

    for workout in week.workouts:
        if workout.workout_type not in REALISM_QUALITY_TYPES:
            continue
        # Interval-based sessions use a lower threshold (0.6) than sustained
        # quality (0.8), because interval/tempo structures are shorter by design.
        minimum_quality_distance = average_support * QUALITY_TO_SUPPORT_MIN_RATIO.get(
            workout.workout_type,
            DEFAULT_MIN_QUALITY_TO_SUPPORT_RATIO,
        )
        if workout.planned_km < minimum_quality_distance:
            issues.append(
                StructureIssue(
                    severity="warning",
                    week_number=week.week_number,
                    code="quality_too_small",
                    message=(
                        f"{workout.workout_type} on {workout.day} is only {workout.planned_km:.1f} km, "
                        f"below the realism threshold of {minimum_quality_distance:.1f} km "
                        f"relative to supporting aerobic volume."
                    ),
                    suggestion="Increase the quality session size slightly or reduce oversized supporting-run imbalance.",
                )
            )


def _detect_back_to_back_quality(week: DraftWeek, issues: list[StructureIssue]) -> None:
    quality_days = _quality_workout_days(week)
    for idx in range(1, len(quality_days)):
        prev_day, prev_workout = quality_days[idx - 1]
        current_day, current_workout = quality_days[idx]
        if current_day - prev_day == 1:
            issues.append(
                StructureIssue(
                    severity="warning",
                    week_number=week.week_number,
                    code="stacked_fatigue",
                    message=(
                        f"Back-to-back fatigue pattern detected: {prev_workout.workout_type} on "
                        f"{prev_workout.day} followed by {current_workout.workout_type} on {current_workout.day}."
                    ),
                    suggestion="Separate demanding workouts with an easier day or rest spacing.",
                )
            )


def _validate_completion_goal_overdistance(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    if goal_analysis.goal_family != "completion":
        return

    goal_distance_km = goal_analysis.event_distance_km
    if goal_distance_km is None or goal_distance_km <= 0:
        return

    for workout in week.workouts:
        if workout.planned_km > goal_distance_km:
            ratio = workout.planned_km / goal_distance_km
            severity = "warning" if ratio <= 1.1 else "critical"
            issues.append(
                StructureIssue(
                    severity=severity,
                    week_number=week.week_number,
                    code="completion_overdistance",
                    message=(
                        f"{workout.workout_type} on {workout.day} is {workout.planned_km:.1f} km, "
                        f"above the completion-goal distance of {goal_distance_km:.1f} km."
                    ),
                    suggestion="Keep single-session distance at or below goal distance for completion-oriented builds.",
                )
            )


def _validate_easy_run_role_hierarchy(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    if not goal_analysis.performance_focus:
        return

    long_run = _find_long_run(week)
    if long_run is None or week.target_weekly_km <= 0:
        return

    easy_cap = min(long_run.planned_km * 0.85, week.target_weekly_km * 0.22)
    for workout in week.workouts:
        if workout.workout_type != "easy_run":
            continue
        if workout.planned_km <= easy_cap:
            continue
        issues.append(
            StructureIssue(
                severity="warning",
                week_number=week.week_number,
                code="easy_run_role_violation",
                message=(
                    "easy_run appears oversized relative to the intended aerobic support hierarchy."
                ),
                suggestion=(
                    "Shift medium-support volume toward aerobic_run and keep LSD as the dominant endurance session."
                ),
            )
        )


def _validate_tempo_role_hierarchy(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    """Keep tempo work focused so it does not drift into medium-long support.

    Tempo is a quality stimulus, not the primary sink for support mileage.
    This is a structural preference rather than a safety rule, so the
    threshold stays soft and should prompt only modest repair.
    """
    if not goal_analysis.performance_focus or week.target_weekly_km <= 0:
        return

    long_run = _find_long_run(week)
    if long_run is None:
        return

    tempo_cap = min(long_run.planned_km * 0.80, week.target_weekly_km * 0.20)
    for workout in week.workouts:
        if workout.workout_type != "tempo_run":
            continue
        if workout.planned_km <= tempo_cap:
            continue
        severity = "warning" if workout.planned_km - tempo_cap > 0.5 else "info"
        issues.append(
            StructureIssue(
                severity=severity,
                week_number=week.week_number,
                code="tempo_role_violation",
                message=(
                    f"tempo_run on {workout.day} is {workout.planned_km:.1f} km, which is too close "
                    f"to medium-long support territory for a {week.target_weekly_km:.1f} km week."
                ),
                suggestion=(
                    "Reduce tempo slightly or redistribute support volume into aerobic_run or LSD "
                    "so tempo remains a focused quality session."
                ),
            )
        )


def _validate_workout_identity_separation(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    """Flag weeks where easy and tempo sessions become too similar in size.

    This is a coaching-preference check. It should preserve workout identity
    without blocking preview, because some realistic plans will tolerate small
    overlaps when overall structure is otherwise sound.
    """
    if not goal_analysis.performance_focus:
        return

    easy_runs = [workout for workout in week.workouts if workout.workout_type == "easy_run"]
    tempo_runs = [workout for workout in week.workouts if workout.workout_type == "tempo_run"]
    if not easy_runs or not tempo_runs:
        return

    for easy_run in easy_runs:
        for tempo_run in tempo_runs:
            if abs(easy_run.planned_km - tempo_run.planned_km) > 0.3:
                continue
            issues.append(
                StructureIssue(
                    severity="info",
                    week_number=week.week_number,
                    code="workout_identity_blur",
                    message=(
                        "easy_run and tempo_run distances are too similar, which weakens workout-role identity."
                    ),
                    suggestion=(
                        "Keep easy runs clearly easier or shorter than quality sessions, "
                        "or make tempo sessions more focused."
                    ),
                )
            )
            return


_MEDIUM_SUPPORT_WORKOUT_TYPES = {
    "aerobic_run",
    "easy_run",
    "tempo_run",
    "progression_run",
}

_MEDIUM_SUPPORT_GOAL_FAMILIES = {
    "performance",
    "race",
    "endurance",
    "marathon",
}


def _validate_missing_medium_aerobic_support(
    week: DraftWeek,
    goal_analysis: GoalAnalysis,
    issues: list[StructureIssue],
) -> None:
    """Detect missing medium support using a shared spectrum definition.

    Medium support is not binary. An 8.5-9.5 km aerobic run can be meaningful
    for a 35-45 km week even if it falls below the ideal 10 km benchmark.
    This validator therefore distinguishes weak support from acceptable
    support instead of treating both as structural failure.
    """
    if week.target_weekly_km < 35:
        return

    workout_count = len(week.workouts)
    if workout_count < 4:
        return

    if goal_analysis.goal_family not in _MEDIUM_SUPPORT_GOAL_FAMILIES:
        return

    strong_min_km, _, target_max_km = resolve_medium_support_bounds(week.target_weekly_km)
    best_support_status = "weak"
    for workout in week.workouts:
        if workout.workout_type != "aerobic_run":
            continue
        support_status = classify_medium_support_distance(
            workout.planned_km,
            week.target_weekly_km,
        )
        if support_status == "strong":
            return
        if support_status == "acceptable":
            best_support_status = "acceptable"

    if best_support_status == "acceptable":
        return

    for workout in week.workouts:
        if workout.workout_type not in _MEDIUM_SUPPORT_WORKOUT_TYPES:
            continue
        if strong_min_km <= workout.planned_km <= target_max_km:
            best_support_status = "acceptable"
            break

    if best_support_status == "weak":
        issues.append(
            StructureIssue(
                severity="warning",
                week_number=week.week_number,
                code="missing_medium_aerobic_support",
                message=(
                    f"Week lacks medium aerobic support volume between standard easy runs "
                    f"and the LSD ({week.target_weekly_km:.1f} km weekly target, "
                    f"{workout_count} sessions)."
                ),
                suggestion=(
                    "Introduce a medium aerobic run (10-12 km or 20-28% of weekly volume) "
                    "to improve aerobic continuity and reduce over-reliance on the LSD."
                ),
            )
        )
