from __future__ import annotations

"""Lightweight draft-plan builder for pre-planning review.

This module creates a simple draft training plan from the analysis-layer
outputs. It is not the final formal plan and does not replace SmartCoach.

The draft output is intended for later review, adjustment, and user preview
before any future formal plan builder is introduced.

Completion and performance builds are intentionally different here.
Completion plans remain conservative and consistency-driven. Performance plans
need deterministic quality structure so the selected strategy results in
tempo, interval, and aerobic-support sessions instead of collapsing into
easy-running-only templates.
"""

from dataclasses import dataclass, field
from typing import Tuple

from .constraints import classify_medium_support_distance
from .constraints import resolve_medium_support_bounds
from .goal_analyzer import GoalAnalysis
from .models import UserProfile
from .periodization import BASE, BUILD
from .periodization import PeriodizationWeekPolicy
from .periodization import build_periodization_policy_schedule
from .periodization import policy_for_phase
from .profile_analyzer import ProfileAnalysis
from .strategy_rules import StrategyRules
from .strategy_selector import StrategySelection

__all__ = [
    "DraftWorkout",
    "DraftWeek",
    "DraftPlan",
    "build_draft_plan",
]

DELOAD_FREQUENCY_WEEKS = 4
DELOAD_VOLUME_RATIO = 0.8
DELOAD_LSD_WEIGHT_RATIO = 0.85

DELOAD_LIGHT_STIMULUS_TYPES = (
    "tempo_run",
    "marathon_pace",
    "progression_run",
    "strides",
)

STRUCTURE_MAX_LSD_TO_SUPPORT_RATIO = 1.8
STRUCTURE_MIN_QUALITY_TO_SUPPORT_RATIO = 0.8
STRUCTURE_MIN_INTERVAL_TO_SUPPORT_RATIO = 0.5
MIN_REMAINING_SESSION_KM = 3.0
MAX_SESSION_PROGRESSION_RATIO = 1.15
KEY_SESSION_TYPES = {"lsd", "aerobic_run", "tempo_run", "progression_run", "marathon_pace"}

REALISM_QUALITY_TYPES = {
    "interval_run",
    "tempo_run",
    "marathon_pace",
    "progression_run",
}

QUALITY_TO_SUPPORT_MIN_RATIO = {
    "interval_run": STRUCTURE_MIN_INTERVAL_TO_SUPPORT_RATIO,
    "tempo_run": STRUCTURE_MIN_QUALITY_TO_SUPPORT_RATIO,
    "marathon_pace": STRUCTURE_MIN_QUALITY_TO_SUPPORT_RATIO,
    "progression_run": STRUCTURE_MIN_QUALITY_TO_SUPPORT_RATIO,
}

SUPPORT_AEROBIC_TYPES = {"easy_run", "recovery_run", "run_walk", "aerobic_run"}
MEDIUM_SUPPORT_TYPES = {"aerobic_run", "easy_run", "tempo_run", "progression_run"}
MEDIUM_SUPPORT_GOAL_FAMILIES = {"performance", "race", "endurance", "marathon"}
DAY_ORDER = {
    "Mon": 0,
    "Tue": 1,
    "Wed": 2,
    "Thu": 3,
    "Fri": 4,
    "Sat": 5,
    "Sun": 6,
}


QUALITY_WORKOUT_TYPES = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
}
HIGH_INTENSITY_WORKOUT_TYPES = {
    "interval_run",
    "sprint",
}
FATIGUE_SENSITIVE_TYPES = QUALITY_WORKOUT_TYPES | {"lsd"}

INTENSITY_MAP = {
    "easy_run": "low",
    "aerobic_run": "low_moderate",
    "recovery_run": "low",
    "run_walk": "low",
    "lsd": "low",
    "tempo_run": "moderate",
    "progression_run": "moderate",
    "marathon_pace": "moderate",
    "interval_run": "high",
    "sprint": "high",
    "strides": "high",
}

PACE_MIN_PER_KM = {
    "easy_run": 7,
    "aerobic_run": 6.5,
    "recovery_run": 7,
    "run_walk": 7,
    "lsd": 7,
    "tempo_run": 6,
    "progression_run": 6,
    "marathon_pace": 6,
    "interval_run": 5,
    "sprint": 5,
    "strides": 5,
}

DISTANCE_WEIGHTS = {
    "recovery_run": 0.7,
    "run_walk": 0.7,
    "easy_run": 1.1,
    "aerobic_run": 1.4,
    "lsd": 1.6,
    "tempo_run": 1.2,
    "progression_run": 1.2,
    "marathon_pace": 1.3,
    "interval_run": 0.9,
    "sprint": 0.5,
    "strides": 0.4,
}

DAY_SCHEDULES = {
    2: ["Wed", "Sun"],
    3: ["Tue", "Thu", "Sun"],
    4: ["Mon", "Wed", "Fri", "Sun"],
    5: ["Mon", "Tue", "Thu", "Fri", "Sun"],
    6: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sun"],
}


@dataclass
class DraftWorkout:
    day: str
    workout_type: str
    planned_km: float
    planned_minutes: int
    intensity: str
    notes: list[str] = field(default_factory=list)


@dataclass
class DraftWeek:
    week_number: int
    target_weekly_km: float
    workouts: list[DraftWorkout]
    phase: str = BASE
    notes: list[str] = field(default_factory=list)


@dataclass
class DraftPlan:
    weeks: list[DraftWeek]
    notes: list[str] = field(default_factory=list)


def build_draft_plan(
    profile: UserProfile,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    selection: StrategySelection,
    rules: StrategyRules,
    weeks: int = 8,
) -> DraftPlan:
    """Build a lightweight draft plan from profile, analysis, and strategy rules."""

    current_weekly_km = _resolve_starting_weekly_km(profile)
    weekly_days = _resolve_weekly_training_days(profile)
    schedule_days = DAY_SCHEDULES[weekly_days]
    preferred_long_run_day = _resolve_preferred_long_run_day(profile)

    draft_weeks: list[DraftWeek] = []
    prev_type_distances: dict[str, float] = {}
    policy_schedule = build_periodization_policy_schedule(
        total_weeks=weeks,
        performance_focus=goal_analysis.performance_focus,
    )

    for week_number in range(1, weeks + 1):
        policy = (
            policy_schedule[week_number - 1]
            if week_number <= len(policy_schedule)
            else policy_for_phase(week_number=week_number, phase=BUILD)
        )
        phase = policy.phase
        is_recovery_phase = policy.is_recovery_phase
        target_weekly_km = _resolve_target_weekly_km(
            current_weekly_km=current_weekly_km,
            safe_weekly_growth=profile_analysis.safe_weekly_growth,
            week_number=week_number,
            policy=policy,
        )

        workout_types, required_flags = _select_weekly_workout_types(
            rules=rules,
            profile_analysis=profile_analysis,
            goal_analysis=goal_analysis,
            weekly_days=weekly_days,
            policy=policy,
        )
        allocated_km, capped_indices = _allocate_weekly_distances(
            workout_types=workout_types,
            target_weekly_km=target_weekly_km,
            profile_analysis=profile_analysis,
            goal_analysis=goal_analysis,
            rules=rules,
            policy=policy,
        )
        (
            workout_types,
            required_flags,
            allocated_km,
            structure_workout_notes,
            structure_week_notes,
        ) = _optimize_week_structure(
            schedule_days=schedule_days,
            workout_types=workout_types,
            required_flags=required_flags,
            distances=allocated_km,
            target_weekly_km=target_weekly_km,
            profile_analysis=profile_analysis,
            goal_analysis=goal_analysis,
            rules=rules,
            week_number=week_number,
            policy=policy,
        )

        # Limit week-to-week jumps of key sessions (skip deload weeks)
        if not is_recovery_phase:
            continuity_adjusted, continuity_indices, removed_distance = _apply_week_continuity(
                workout_types,
                allocated_km,
                prev_type_distances,
            )
            if continuity_adjusted:
                structure_week_notes.append(
                    "Key session progression was smoothed based on the previous week."
                )
                for idx in continuity_indices:
                    _add_workout_note(
                        structure_workout_notes,
                        idx,
                        "Distance was capped to avoid an abrupt week-to-week jump.",
                    )
            if removed_distance > 0:
                _redistribute_to_support_sessions(
                    workout_types=workout_types,
                    distances=allocated_km,
                    amount=removed_distance,
                    excluded_indices=set(continuity_indices),
                )
            allocated_km = _round_distances_to_target(
                allocated_km,
                target_weekly_km,
                workout_types=workout_types,
            )
            if _apply_builder_support_hierarchy(
                workout_types=workout_types,
                distances=allocated_km,
                target_weekly_km=target_weekly_km,
                profile_analysis=profile_analysis,
                goal_analysis=goal_analysis,
            ):
                structure_week_notes.append(
                    "Support hierarchy was re-shaped after continuity smoothing to keep easy runs from absorbing redistributed volume."
                )
                allocated_km = _round_distances_to_target(
                    allocated_km,
                    target_weekly_km,
                    workout_types=workout_types,
                )
                _apply_easy_run_role_constraints(
                    workout_types=workout_types,
                    distances=allocated_km,
                    target_weekly_km=target_weekly_km,
                    goal_analysis=goal_analysis,
                )
                _enforce_long_run_hierarchy(
                    workout_types=workout_types,
                    distances=allocated_km,
                    goal_analysis=goal_analysis,
                )
                allocated_km = _round_distances_to_target(
                    allocated_km,
                    target_weekly_km,
                    workout_types=workout_types,
                )

        completion_cap_excess = _apply_completion_goal_cap(
            workout_types=workout_types,
            distances=allocated_km,
            goal_analysis=goal_analysis,
        )
        if completion_cap_excess > 0:
            structure_week_notes.append(
                "Completion-goal session cap was enforced to avoid workouts exceeding goal distance."
            )

        workout_types, required_flags, allocated_km = _align_long_run_day(
            schedule_days=schedule_days,
            workout_types=workout_types,
            required_flags=required_flags,
            distances=allocated_km,
            preferred_day=preferred_long_run_day,
        )

        workouts: list[DraftWorkout] = []
        for idx, (day, workout_type) in enumerate(zip(schedule_days, workout_types)):
            planned_km = allocated_km[idx]
            pace = PACE_MIN_PER_KM.get(workout_type, 7)
            planned_minutes = int(round(planned_km * pace))

            workout_notes: list[str] = []
            if required_flags[idx]:
                workout_notes.append(
                    f"This workout type was selected because it is required by the {selection.strategy_name} strategy."
                )
            if idx in capped_indices:
                workout_notes.append(
                    "Distance was capped by long-run policy limits for this draft week."
                )
            workout_notes.extend(structure_workout_notes.get(idx, []))

            workouts.append(
                DraftWorkout(
                    day=day,
                    workout_type=workout_type,
                    planned_km=planned_km,
                    planned_minutes=planned_minutes,
                    intensity=INTENSITY_MAP.get(workout_type, "low"),
                    notes=workout_notes,
                )
            )

        used_long_run_support = any(workout.workout_type == "lsd" for workout in workouts)
        week_notes = [
            f"Training phase for this draft week: {phase}.",
            f"Target weekly distance for this draft week: {target_weekly_km:.1f} km.",
            f"Workout count for this draft week: {len(workouts)}.",
            (
                "Long-run support was included in this draft week."
                if used_long_run_support
                else "Long-run support was not included in this draft week."
            ),
        ]
        week_notes.extend(policy.notes)
        week_notes.extend(structure_week_notes)
        prev_type_distances = _build_type_distance_map(workout_types, allocated_km)

        draft_weeks.append(
            DraftWeek(
                week_number=week_number,
                target_weekly_km=target_weekly_km,
                workouts=workouts,
                phase=phase,
                notes=week_notes,
            )
        )

    plan_notes = [
        "This is a draft plan, not the final formal plan.",
        "It was generated from profile analysis, goal analysis, strategy selection, and strategy rules.",
        "It should be reviewed before being saved as a formal plan.",
        f"Draft strategy used: {selection.strategy_name}.",
        f"Goal family interpreted for this draft: {goal_analysis.goal_family}.",
    ]

    return DraftPlan(weeks=draft_weeks, notes=plan_notes)


def _is_deload_week(week_number: int) -> bool:
    """Deprecated: periodization recovery behavior now comes from policy objects."""

    return week_number > 0 and week_number % DELOAD_FREQUENCY_WEEKS == 0


def _resolve_target_weekly_km(
    current_weekly_km: float,
    safe_weekly_growth: float,
    week_number: int,
    policy: PeriodizationWeekPolicy,
) -> float:
    target_weekly_km = current_weekly_km * ((1 + safe_weekly_growth) ** (week_number - 1))
    target_weekly_km *= policy.volume_multiplier
    return round(target_weekly_km, 1)


def _phase_volume_multiplier(phase: str) -> float:
    """Deprecated: use PeriodizationWeekPolicy.volume_multiplier instead."""

    from .periodization import policy_for_phase

    return policy_for_phase(week_number=1, phase=phase).volume_multiplier


def _resolve_starting_weekly_km(profile: UserProfile) -> float:
    base = getattr(profile, "current_weekly_km", 0.0) or 0.0
    try:
        base = float(base)
    except (TypeError, ValueError):
        base = 0.0
    return base if base > 0 else 5.0


def _resolve_weekly_training_days(profile: UserProfile) -> int:
    weekly_days = 3
    preferences = getattr(profile, "preferences", None)
    if preferences is not None:
        raw = getattr(preferences, "weekly_days", 3)
        try:
            weekly_days = int(raw)
        except (TypeError, ValueError):
            weekly_days = 3
    return max(2, min(6, weekly_days))


def _resolve_preferred_long_run_day(profile: UserProfile) -> str | None:
    preferences = getattr(profile, "preferences", None)
    if preferences is None:
        return None
    preferred_day = getattr(preferences, "long_run_day", None)
    if not isinstance(preferred_day, str):
        return None
    preferred_day = preferred_day.strip()
    if preferred_day not in DAY_ORDER:
        return None
    return preferred_day


def _select_weekly_workout_types(
    rules: StrategyRules,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    weekly_days: int,
    policy: PeriodizationWeekPolicy,
) -> Tuple[list[str], list[bool]]:
    available_pool = [
        workout
        for workout in rules.workout_pool
        if workout not in set(rules.forbidden_workouts)
    ]
    if not policy.allow_high_intensity:
        # Recovery policies may preserve light sharpness, but should not select
        # true hard-intensity workouts such as intervals or sprints.
        available_pool = [
            workout
            for workout in available_pool
            if workout not in HIGH_INTENSITY_WORKOUT_TYPES
        ]

    if not available_pool:
        available_pool = ["easy_run"]

    selected: list[str] = []
    required_flags: list[bool] = []
    quality_count = 0
    max_quality_sessions = _resolve_max_quality_sessions(
        rules=rules,
        available_pool=available_pool,
        policy=policy,
    )

    if policy.is_recovery_phase:
        recovery_required = _build_recovery_required_workouts(
            rules=rules,
            available_pool=available_pool,
            policy=policy,
        )
    else:
        recovery_required = []

    for workout_type in recovery_required or rules.required_workouts:
        if len(selected) >= weekly_days:
            break
        if workout_type in rules.forbidden_workouts:
            continue
        if workout_type not in available_pool:
            continue
        if workout_type in QUALITY_WORKOUT_TYPES and quality_count >= max_quality_sessions:
            continue
        selected.append(workout_type)
        required_flags.append(True)
        if workout_type in QUALITY_WORKOUT_TYPES:
            quality_count += 1

    # Insert one aerobic_run when available and training days >= 4.
    # This provides medium aerobic support volume between easy runs and LSD,
    # improving structural continuity and reducing over-reliance on the long run.
    if (
        weekly_days >= 4
        and "aerobic_run" in available_pool
        and "aerobic_run" not in selected
        and len(selected) < weekly_days
    ):
        selected.append("aerobic_run")
        required_flags.append(False)
        if "aerobic_run" in QUALITY_WORKOUT_TYPES:
            quality_count += 1

    if not policy.is_recovery_phase:
        quality_count = _inject_performance_quality_sessions(
            selected=selected,
            required_flags=required_flags,
            available_pool=available_pool,
            quality_count=quality_count,
            max_quality_sessions=max_quality_sessions,
            profile_analysis=profile_analysis,
            goal_analysis=goal_analysis,
            weekly_days=weekly_days,
        )

    fallback_workout = _resolve_fallback_workout(available_pool, policy.is_recovery_phase)

    while len(selected) < weekly_days:
        candidate = fallback_workout
        if candidate in QUALITY_WORKOUT_TYPES and quality_count >= max_quality_sessions:
            non_quality = next(
                (workout for workout in available_pool if workout not in QUALITY_WORKOUT_TYPES),
                "",
            )
            candidate = non_quality

        if not candidate or candidate in rules.forbidden_workouts:
            break

        selected.append(candidate)
        required_flags.append(False)
        if candidate in QUALITY_WORKOUT_TYPES:
            quality_count += 1

    return selected, required_flags


def _inject_performance_quality_sessions(
    *,
    selected: list[str],
    required_flags: list[bool],
    available_pool: list[str],
    quality_count: int,
    max_quality_sessions: int,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    weekly_days: int,
) -> int:
    """Inject deterministic quality structure for performance-oriented plans.

    Strategy selection alone is not enough. Without this step, a performance
    plan can degrade into easy runs plus LSD because the fallback filler logic
    naturally prefers simple aerobic sessions. This helper preserves the
    conservative completion path while ensuring performance plans receive the
    quality structure they actually need.
    """

    if not goal_analysis.performance_focus:
        return quality_count
    if max_quality_sessions <= 0:
        return quality_count

    desired_quality_sessions = min(
        max_quality_sessions,
        _resolve_desired_quality_sessions(
            profile_analysis=profile_analysis,
            weekly_days=weekly_days,
        ),
    )
    if desired_quality_sessions <= quality_count:
        return quality_count

    for workout_type in _preferred_quality_order(goal_analysis):
        if len(selected) >= weekly_days:
            break
        if quality_count >= desired_quality_sessions:
            break
        if workout_type not in available_pool:
            continue
        if workout_type in selected and workout_type != "strides":
            continue
        selected.append(workout_type)
        required_flags.append(False)
        if workout_type in QUALITY_WORKOUT_TYPES:
            quality_count += 1

    return quality_count


def _resolve_desired_quality_sessions(
    *,
    profile_analysis: ProfileAnalysis,
    weekly_days: int,
) -> int:
    if weekly_days <= 4 or profile_analysis.level == "beginner":
        return 1
    if profile_analysis.level == "advanced":
        return 2
    return 2 if weekly_days >= 5 else 1


def _preferred_quality_order(goal_analysis: GoalAnalysis) -> list[str]:
    if goal_analysis.distance_category == "mid":
        return ["tempo_run", "interval_run", "strides"]
    if goal_analysis.distance_category == "short":
        return ["interval_run", "tempo_run", "strides"]
    return ["tempo_run", "progression_run", "interval_run", "strides"]


def _allocate_weekly_distances(
    workout_types: list[str],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
    policy: PeriodizationWeekPolicy,
) -> Tuple[list[float], set[int]]:
    count = len(workout_types)
    if count == 0:
        return [], set()

    minimum_km = 1.0 if target_weekly_km >= count else max(0.5, round(target_weekly_km / count, 1))
    distances = [minimum_km for _ in workout_types]
    remaining = max(0.0, target_weekly_km - (minimum_km * count))

    weights = [
        _distance_weight_for_workout(
            workout_type,
            policy=policy,
        )
        for workout_type in workout_types
    ]
    total_weight = sum(weights) or float(count)

    for idx, weight in enumerate(weights):
        extra = remaining * (weight / total_weight)
        distances[idx] += extra

    capped_indices: set[int] = set()
    lsd_indices = [idx for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"]
    for idx in lsd_indices:
        weekly_cap = target_weekly_km * rules.max_long_run_ratio
        profile_cap = profile_analysis.max_long_run_km * rules.long_run_multiplier
        cap = min(weekly_cap, profile_cap)
        if distances[idx] > cap:
            excess = distances[idx] - cap
            distances[idx] = cap
            capped_indices.add(idx)
            _redistribute_excess(
                distances=distances,
                workout_types=workout_types,
                excess=excess,
                excluded_indices={idx},
            )

    _apply_builder_support_hierarchy(
        workout_types=workout_types,
        distances=distances,
        target_weekly_km=target_weekly_km,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
    )

    distances = _round_distances_to_target(
        distances,
        target_weekly_km,
        workout_types=workout_types,
    )
    return distances, capped_indices


def _resolve_max_quality_sessions(
    rules: StrategyRules,
    available_pool: list[str],
    policy: PeriodizationWeekPolicy,
) -> int:
    max_quality = max(
        0,
        rules.max_quality_sessions_per_week + policy.max_quality_modifier,
    )
    if max_quality <= 0:
        return 0
    if not policy.is_recovery_phase:
        return max_quality
    light_stimulus_available = any(
        workout in available_pool for workout in DELOAD_LIGHT_STIMULUS_TYPES
    )
    if policy.preserve_sharpness:
        light_stimulus_available = light_stimulus_available or any(
            workout in available_pool for workout in ("strides", "tempo_run")
        )
    return min(max_quality, 1) if light_stimulus_available else 0


def _build_recovery_required_workouts(
    rules: StrategyRules,
    available_pool: list[str],
    policy: PeriodizationWeekPolicy,
) -> list[str]:
    selected: list[str] = []
    for workout_type in rules.required_workouts:
        if workout_type in QUALITY_WORKOUT_TYPES:
            continue
        if workout_type in available_pool:
            selected.append(workout_type)

    light_pool = (
        ("strides", "tempo_run")
        if policy.preserve_sharpness
        else DELOAD_LIGHT_STIMULUS_TYPES
    )
    light_stimulus = next((workout for workout in light_pool if workout in available_pool), "")
    if light_stimulus:
        selected.append(light_stimulus)

    if not selected and "easy_run" in available_pool:
        selected.append("easy_run")

    return list(dict.fromkeys(selected))


def _resolve_fallback_workout(available_pool: list[str], is_recovery_phase: bool) -> str:
    if "easy_run" in available_pool:
        return "easy_run"
    if is_recovery_phase:
        non_quality = next(
            (workout for workout in available_pool if workout not in QUALITY_WORKOUT_TYPES),
            "",
        )
        if non_quality:
            return non_quality
    return available_pool[0] if available_pool else "easy_run"


def _distance_weight_for_workout(
    workout_type: str,
    policy: PeriodizationWeekPolicy,
) -> float:
    weight = DISTANCE_WEIGHTS.get(workout_type, 1.0)
    if policy.reduce_long_run_stress and workout_type == "lsd":
        if policy.preserve_sharpness:
            return weight * 0.75
        return weight * DELOAD_LSD_WEIGHT_RATIO
    if not policy.allow_high_intensity and workout_type in {"interval_run", "sprint"}:
        return weight * 0.75
    if policy.max_quality_modifier < 0 and workout_type in QUALITY_WORKOUT_TYPES:
        return weight * 0.9
    if policy.prioritize_specificity and workout_type in {"tempo_run", "interval_run", "progression_run"}:
        return weight * 1.05
    return weight


def _apply_completion_goal_cap(
    workout_types: list[str],
    distances: list[float],
    goal_analysis: GoalAnalysis,
) -> float:
    if goal_analysis.goal_family != "completion":
        return 0.0
    if goal_analysis.event_distance_km is None or goal_analysis.event_distance_km <= 0:
        return 0.0

    cap = float(goal_analysis.event_distance_km)
    capped_types = {"lsd", "aerobic_run", "easy_run", "tempo_run", "progression_run"}
    excess = 0.0

    for idx, workout_type in enumerate(workout_types):
        if workout_type not in capped_types:
            continue
        if distances[idx] <= cap:
            continue
        excess += distances[idx] - cap
        distances[idx] = cap

    if excess <= 0:
        return 0.0

    for idx in _completion_cap_redistribution_priority(workout_types):
        if excess <= 0:
            break
        available_room = max(0.0, cap - distances[idx])
        if available_room <= 0:
            continue
        add = min(available_room, excess)
        distances[idx] += add
        excess = round(excess - add, 4)

    return round(max(0.0, excess), 1)


def _completion_cap_redistribution_priority(workout_types: list[str]) -> list[int]:
    preferred_types = [
        "easy_run",
        "aerobic_run",
        "recovery_run",
        "run_walk",
        "tempo_run",
        "progression_run",
        "lsd",
    ]
    ordered_indices: list[int] = []
    for preferred_type in preferred_types:
        ordered_indices.extend(
            idx
            for idx, workout_type in enumerate(workout_types)
            if workout_type == preferred_type and idx not in ordered_indices
        )
    ordered_indices.extend(
        idx for idx in range(len(workout_types)) if idx not in ordered_indices
    )
    return ordered_indices


def _align_long_run_day(
    schedule_days: list[str],
    workout_types: list[str],
    required_flags: list[bool],
    distances: list[float],
    preferred_day: str | None,
) -> tuple[list[str], list[bool], list[float]]:
    if preferred_day is None or preferred_day not in schedule_days:
        return workout_types, required_flags, distances

    lsd_idx = next(
        (idx for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"),
        None,
    )
    if lsd_idx is None:
        return workout_types, required_flags, distances

    preferred_idx = schedule_days.index(preferred_day)
    if preferred_idx == lsd_idx:
        return workout_types, required_flags, distances

    swapped_types = list(workout_types)
    swapped_flags = list(required_flags)
    swapped_distances = list(distances)

    swapped_types[lsd_idx], swapped_types[preferred_idx] = (
        swapped_types[preferred_idx],
        swapped_types[lsd_idx],
    )
    swapped_flags[lsd_idx], swapped_flags[preferred_idx] = (
        swapped_flags[preferred_idx],
        swapped_flags[lsd_idx],
    )
    swapped_distances[lsd_idx], swapped_distances[preferred_idx] = (
        swapped_distances[preferred_idx],
        swapped_distances[lsd_idx],
    )

    return swapped_types, swapped_flags, swapped_distances


def _optimize_week_structure(
    schedule_days: list[str],
    workout_types: list[str],
    required_flags: list[bool],
    distances: list[float],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
    week_number: int = 1,
    policy: PeriodizationWeekPolicy | None = None,
) -> tuple[list[str], list[bool], list[float], dict[int, list[str]], list[str]]:
    """Apply structural realism checks based on workout roles.

    Workout roles matter because easy runs, aerobic runs, and LSD serve
    different purposes. Performance plans become distorted when easy runs
    absorb too much support mileage or overtake the long run, so this stage
    keeps those roles separated without changing the overall architecture.
    """
    types = list(workout_types)
    flags = list(required_flags)
    kms = list(distances)
    workout_notes: dict[int, list[str]] = {}
    week_notes: list[str] = []
    is_recovery_phase = bool(policy.is_recovery_phase) if policy is not None else False

    pre_shaped = _apply_builder_support_hierarchy(
        workout_types=types,
        distances=kms,
        target_weekly_km=target_weekly_km,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
    )
    if pre_shaped:
        week_notes.append(
            "Builder-side support hierarchy shaping was applied so easy runs do not absorb medium-support volume."
        )

    separated = _separate_quality_workouts(schedule_days, types, flags, kms)
    if separated is not None:
        types, flags, kms = separated
        week_notes.append("Quality workouts were redistributed to avoid stacked fatigue.")

    medium_idx = _ensure_medium_support(
        workout_types=types,
        distances=kms,
        target_weekly_km=target_weekly_km,
        goal_analysis=goal_analysis,
        week_number=week_number,
        is_recovery_phase=is_recovery_phase,
    )
    if medium_idx is not None:
        _add_workout_note(
            workout_notes,
            medium_idx,
            "Distance was adjusted to preserve medium aerobic support volume.",
        )
        week_notes.append("A medium support session was preserved to improve weekly structure.")

    constrained_easy_indices = _apply_easy_run_role_constraints(
        workout_types=types,
        distances=kms,
        target_weekly_km=target_weekly_km,
        goal_analysis=goal_analysis,
    )
    if constrained_easy_indices:
        for idx in constrained_easy_indices:
            _add_workout_note(
                workout_notes,
                idx,
                "Distance was reduced so easy_run keeps a recovery-support role instead of dominating aerobic volume.",
            )
        week_notes.append("Easy-run role constraints were applied to preserve aerobic-support hierarchy.")

    lsd_idx = _rebalance_long_run(
        workout_types=types,
        distances=kms,
        target_weekly_km=target_weekly_km,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        rules=rules,
        preferred_support_idx=medium_idx,
    )
    if lsd_idx is not None:
        _add_workout_note(
            workout_notes,
            lsd_idx,
            "Distance was shortened to keep the long run proportional to supporting aerobic volume.",
        )
        week_notes.append("The long run was shortened to avoid structural overload.")

    hierarchy_adjusted_indices = _enforce_long_run_hierarchy(
        workout_types=types,
        distances=kms,
        goal_analysis=goal_analysis,
    )
    if hierarchy_adjusted_indices:
        for idx in hierarchy_adjusted_indices:
            _add_workout_note(
                workout_notes,
                idx,
                "Distance was reduced so LSD remains the week's structurally dominant endurance session.",
            )
        week_notes.append("Long-run hierarchy was enforced so easy runs do not exceed LSD.")

    adjusted_quality_indices = _ensure_quality_realism(
        workout_types=types,
        distances=kms,
        goal_analysis=goal_analysis,
    )
    if adjusted_quality_indices:
        for idx in adjusted_quality_indices:
            _add_workout_note(
                workout_notes,
                idx,
                "Distance was increased to keep the quality session realistic relative to easy volume.",
            )
        week_notes.append("Quality session sizing was adjusted to avoid undersized workouts.")

    kms = _round_distances_to_target(
        kms,
        target_weekly_km,
        workout_types=types,
    )
    _apply_easy_run_role_constraints(
        workout_types=types,
        distances=kms,
        target_weekly_km=target_weekly_km,
        goal_analysis=goal_analysis,
    )
    _enforce_long_run_hierarchy(
        workout_types=types,
        distances=kms,
        goal_analysis=goal_analysis,
    )
    _ensure_quality_realism(
        workout_types=types,
        distances=kms,
        goal_analysis=goal_analysis,
    )
    return types, flags, kms, workout_notes, week_notes


def _apply_builder_support_hierarchy(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> bool:
    """Shape support roles before validation so adjusters can fine-tune, not reconstruct.

    Builder-side structure matters because repeated post-build repair makes the
    plan feel mechanical. Performance plans should therefore express their role
    hierarchy at generation time: LSD carries the longest endurance stimulus,
    aerobic_run carries the primary medium support load, and easy_run stays in
    a recovery/frequency role instead of becoming the default volume sink.
    """
    if not goal_analysis.performance_focus:
        return False

    changed = False
    changed = _shape_support_allocation(
        workout_types=workout_types,
        distances=distances,
        target_weekly_km=target_weekly_km,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
    ) or changed
    changed = _limit_builder_aerobic_density(
        workout_types=workout_types,
        distances=distances,
        target_weekly_km=target_weekly_km,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
    ) or changed
    return changed


def _separate_quality_workouts(
    schedule_days: list[str],
    workout_types: list[str],
    required_flags: list[bool],
    distances: list[float],
) -> tuple[list[str], list[bool], list[float]] | None:
    quality_indices = [
        idx for idx, workout_type in enumerate(workout_types)
        if workout_type in FATIGUE_SENSITIVE_TYPES
    ]
    if len(quality_indices) < 2:
        return None

    current_slots = sorted(quality_indices)
    if all(
        _day_gap(schedule_days[current_slots[idx - 1]], schedule_days[current_slots[idx]]) > 1
        for idx in range(1, len(current_slots))
    ):
        return None

    preferred_order_map = {
        5: [4, 1, 3, 0, 2],
        6: [5, 2, 0, 4, 1, 3],
    }
    preferred_order = preferred_order_map.get(len(schedule_days), list(range(len(schedule_days))))

    target_slots: list[int] = []
    for idx in preferred_order:
        if all(
            _day_gap(schedule_days[idx], schedule_days[existing]) > 1
            for existing in target_slots
        ):
            target_slots.append(idx)
        if len(target_slots) == len(quality_indices):
            break

    if len(target_slots) < len(quality_indices):
        return None

    quality_entries = [
        (workout_types[idx], required_flags[idx], distances[idx]) for idx in quality_indices
    ]
    non_quality_entries = [
        (workout_types[idx], required_flags[idx], distances[idx])
        for idx in range(len(workout_types))
        if idx not in quality_indices
    ]

    reordered: list[tuple[str, bool, float] | None] = [None] * len(workout_types)
    for slot, entry in zip(target_slots, quality_entries):
        reordered[slot] = entry

    non_quality_iter = iter(non_quality_entries)
    for idx in range(len(reordered)):
        if reordered[idx] is None:
            reordered[idx] = next(non_quality_iter)

    return (
        [entry[0] for entry in reordered if entry is not None],
        [entry[1] for entry in reordered if entry is not None],
        [entry[2] for entry in reordered if entry is not None],
    )


def _resolve_medium_support_ratio(goal_family: str, week_number: int, is_recovery_phase: bool) -> float:
    """Return a deterministic preferred ratio for medium aerobic support.

    Uses strategy-based offsets and week position to produce structural
    variation without randomness. A 3-week cycle prevents identical
    ratios across consecutive weeks. Deload weeks use a lower ratio.
    """
    base_map = {
        "marathon": 0.26,
        "endurance": 0.25,
        "performance": 0.24,
        "race": 0.23,
    }
    base = base_map.get(goal_family, 0.24)

    # 3-week deterministic cycle: -0.01, 0, +0.01
    phase = (week_number - 1) % 3
    cycle_offset = (phase - 1) * 0.01  # phase 0 → -0.01, 1 → 0, 2 → +0.01

    ratio = base + cycle_offset

    # Recovery phases use a shorter medium session.
    if is_recovery_phase:
        ratio -= 0.02

    _, target_min, target_max = resolve_medium_support_bounds(40.0)
    lower_ratio = target_min / 40.0
    upper_ratio = target_max / 40.0
    return max(lower_ratio - 0.02, min(upper_ratio, ratio))


def _ensure_medium_support(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    goal_analysis: GoalAnalysis,
    week_number: int = 1,
    is_recovery_phase: bool = False,
) -> int | None:
    if target_weekly_km < 35 or len(workout_types) < 4:
        return None
    if goal_analysis.goal_family not in MEDIUM_SUPPORT_GOAL_FAMILIES:
        return None

    strong_min_km, _, target_max_km = resolve_medium_support_bounds(target_weekly_km)

    for idx, workout_type in enumerate(workout_types):
        if workout_type != "aerobic_run":
            continue
        support_status = classify_medium_support_distance(distances[idx], target_weekly_km)
        if support_status in {"strong", "acceptable"}:
            return idx

    candidate_idx = next(
        (
            idx for idx, workout_type in enumerate(workout_types)
            if workout_type in {"aerobic_run", "easy_run", "recovery_run"}
        ),
        None,
    )
    if candidate_idx is None:
        return None

    # Only force medium support when the current structure actually lacks
    # aerobic continuity. Healthy weeks are left alone to avoid template-like
    # repetition.

    lsd_idx = next((idx for idx, wt in enumerate(workout_types) if wt == "lsd"), None)
    avg_support = _average_support_distance(
        workout_types,
        distances,
        goal_analysis=goal_analysis,
    )

    # Condition A: LSD/support ratio is too high (> 1.6)
    lsd_ratio_high = (
        lsd_idx is not None
        and avg_support is not None
        and avg_support > 0
        and distances[lsd_idx] / avg_support > 1.6
    )

    # Condition B: no non-quality workout in the 20%-28% weekly volume band
    _, low_bound, high_bound = resolve_medium_support_bounds(target_weekly_km)
    no_medium_layer = not any(
        low_bound <= d <= high_bound
        for idx, d in enumerate(distances)
        if workout_types[idx] == "aerobic_run"
    )

    if not lsd_ratio_high and not no_medium_layer:
        return None  # Structure is already healthy, no intervention needed

    preferred_ratio = _resolve_medium_support_ratio(goal_analysis.goal_family, week_number, is_recovery_phase)
    target_km = min(target_max_km, max(strong_min_km, target_weekly_km * preferred_ratio))
    if distances[candidate_idx] >= target_km:
        return candidate_idx

    transferred = _pull_distance_to_target(
        distances=distances,
        target_idx=candidate_idx,
        target_km=target_km,
        source_indices=_support_source_priority(workout_types, candidate_idx),
    )
    return candidate_idx if transferred else None


def _rebalance_long_run(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
    preferred_support_idx: int | None,
) -> int | None:
    lsd_idx = next((idx for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"), None)
    if lsd_idx is None:
        return None

    average_support = _average_support_distance(
        workout_types,
        distances,
        goal_analysis=goal_analysis,
    )
    if average_support is None or average_support <= 0:
        return None

    structural_cap = average_support * STRUCTURE_MAX_LSD_TO_SUPPORT_RATIO
    ratio_cap = target_weekly_km * rules.max_long_run_ratio
    profile_cap = profile_analysis.max_long_run_km * rules.long_run_multiplier

    # structural_cap and ratio_cap are hard limits.
    # profile_cap acts as a soft guide to allow slight progression
    # beyond current profile capacity while preventing excessive jumps.
    # The softness is adaptive: lower-volume runners get more headroom
    # (1.15), higher-volume runners get less (1.05).
    allowed_km = min(structural_cap, ratio_cap)
    if target_weekly_km < 35:
        soft_multiplier = 1.15
    elif target_weekly_km < 60:
        soft_multiplier = 1.10
    else:
        soft_multiplier = 1.05
    soft_profile_cap = profile_cap * soft_multiplier
    if allowed_km > soft_profile_cap:
        allowed_km = soft_profile_cap
    if distances[lsd_idx] <= allowed_km:
        return None

    excess = distances[lsd_idx] - allowed_km
    distances[lsd_idx] = allowed_km

    preferred_sources = []
    if preferred_support_idx is not None and preferred_support_idx != lsd_idx:
        preferred_sources.append(preferred_support_idx)
    preferred_sources.extend(
        idx for idx, workout_type in enumerate(workout_types)
        if idx != lsd_idx and workout_type in SUPPORT_AEROBIC_TYPES
    )
    _push_distance_from_source(
        distances=distances,
        source_idx=lsd_idx,
        recipient_indices=list(dict.fromkeys(preferred_sources)),
        amount=excess,
    )
    return lsd_idx


def _build_type_distance_map(workout_types: list[str], distances: list[float]) -> dict[str, float]:
    """Map each key workout type to its distance (uses the max if duplicates exist)."""
    result: dict[str, float] = {}
    for wt, km in zip(workout_types, distances):
        if wt in KEY_SESSION_TYPES:
            result[wt] = max(result.get(wt, 0.0), km)
    return result


def _apply_week_continuity(
    workout_types: list[str],
    distances: list[float],
    prev_type_distances: dict[str, float],
) -> tuple[bool, list[int], float]:
    """Limit week-to-week progression of key sessions to MAX_SESSION_PROGRESSION_RATIO.

    Does nothing for week 1 (prev_type_distances empty) or deload weeks.
    Returns whether any session was adjusted, which indices changed,
    and total removed distance.
    """
    if not prev_type_distances:
        return False, [], 0.0

    adjusted = False
    adjusted_indices: list[int] = []
    removed_distance = 0.0
    for idx, wt in enumerate(workout_types):
        if wt not in KEY_SESSION_TYPES:
            continue
        prev_km = prev_type_distances.get(wt)
        if prev_km is None or prev_km <= 0:
            continue
        cap = prev_km * MAX_SESSION_PROGRESSION_RATIO
        if distances[idx] > cap:
            removed_distance += distances[idx] - cap
            distances[idx] = cap
            adjusted = True
            adjusted_indices.append(idx)
    return adjusted, adjusted_indices, removed_distance


def _redistribute_to_support_sessions(
    workout_types: list[str],
    distances: list[float],
    amount: float,
    excluded_indices: set[int] | None = None,
) -> None:
    if amount <= 0:
        return

    excluded = excluded_indices or set()
    ordered_types = ["aerobic_run", "easy_run", "recovery_run", "run_walk"]
    candidates: list[int] = []
    for workout_type in ordered_types:
        candidates.extend(
            idx
            for idx, candidate_type in enumerate(workout_types)
            if candidate_type == workout_type and idx not in excluded
        )

    if not candidates:
        return

    share = amount / len(candidates)
    for idx in candidates:
        distances[idx] += share


def _ensure_quality_realism(
    workout_types: list[str],
    distances: list[float],
    goal_analysis: GoalAnalysis,
) -> list[int]:
    adjusted: list[int] = []
    average_support = _average_support_distance(
        workout_types,
        distances,
        goal_analysis=goal_analysis,
    )
    if average_support is None or average_support <= 0:
        return adjusted

    for idx, workout_type in enumerate(workout_types):
        if workout_type not in REALISM_QUALITY_TYPES:
            continue
        minimum_km = average_support * QUALITY_TO_SUPPORT_MIN_RATIO.get(
            workout_type,
            STRUCTURE_MIN_QUALITY_TO_SUPPORT_RATIO,
        )
        if distances[idx] >= minimum_km:
            continue
        transferred = _pull_distance_to_target(
            distances=distances,
            target_idx=idx,
            target_km=minimum_km,
            source_indices=_quality_source_priority(workout_types, idx),
        )
        if transferred:
            adjusted.append(idx)
            average_support = (
                _average_support_distance(
                    workout_types,
                    distances,
                    goal_analysis=goal_analysis,
                )
                or average_support
            )
    return adjusted


def _average_support_distance(
    workout_types: list[str],
    distances: list[float],
    goal_analysis: GoalAnalysis,
) -> float | None:
    """Return a support reference without letting oversized easy runs distort it.

    Aerobic runs are meant to carry medium support. In performance plans,
    oversized easy runs should not inflate the support average because that can
    create false quality-realism warnings when the real structural problem is
    easy-run role drift.
    """
    lsd_distance = next(
        (distances[idx] for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"),
        None,
    )
    values = [
        distances[idx]
        for idx, workout_type in enumerate(workout_types)
        if workout_type in SUPPORT_AEROBIC_TYPES
        and not (
            goal_analysis.performance_focus
            and workout_type == "easy_run"
            and lsd_distance is not None
            and distances[idx] > lsd_distance * 0.9
        )
    ]
    if not values:
        return None
    return sum(values) / len(values)


def _apply_easy_run_role_constraints(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    goal_analysis: GoalAnalysis,
) -> list[int]:
    """Keep easy runs in a support role for performance-oriented plans.

    Easy runs should support recovery and frequency. Aerobic runs should carry
    the medium-support load, while LSD should remain structurally dominant.
    """
    if not goal_analysis.performance_focus:
        return []

    lsd_idx = next((idx for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"), None)
    if lsd_idx is None:
        return []

    lsd_distance = distances[lsd_idx]
    easy_cap = min(lsd_distance * 0.85, target_weekly_km * 0.22)
    changed: list[int] = []

    for idx, workout_type in enumerate(workout_types):
        if workout_type != "easy_run":
            continue
        if distances[idx] <= easy_cap:
            continue
        excess = distances[idx] - easy_cap
        distances[idx] = easy_cap
        changed.append(idx)
        _redistribute_role_excess(
            workout_types=workout_types,
            distances=distances,
            amount=excess,
            ordered_types=["aerobic_run", "lsd", "easy_run", "recovery_run", "run_walk"],
            excluded_indices={idx},
            target_weekly_km=target_weekly_km,
            goal_analysis=goal_analysis,
        )

    return changed


def _shape_support_allocation(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> bool:
    """Push support volume toward LSD then aerobic_run before easy_run.

    This is soft guidance rather than a hard clip. The builder should prefer a
    structurally coherent first draft so the adjuster only needs to smooth edge
    cases instead of rebuilding support distribution after the fact.
    """
    if not goal_analysis.performance_focus:
        return False

    lsd_idx = next((idx for idx, wt in enumerate(workout_types) if wt == "lsd"), None)
    aerobic_indices = [idx for idx, wt in enumerate(workout_types) if wt == "aerobic_run"]
    easy_indices = [idx for idx, wt in enumerate(workout_types) if wt == "easy_run"]
    if lsd_idx is None or not easy_indices:
        return False

    changed = False
    lsd_distance = distances[lsd_idx]
    easy_cap = min(lsd_distance * 0.85, target_weekly_km * 0.22)
    primary_aerobic_idx = max(aerobic_indices, key=lambda idx: distances[idx]) if aerobic_indices else None
    _, target_min_km, target_max_km = resolve_medium_support_bounds(target_weekly_km)
    moderate_volume = 30 <= target_weekly_km <= 45
    allow_dense_aerobic = profile_analysis.level == "advanced" or goal_analysis.goal_family == "marathon"

    for idx in easy_indices:
        if distances[idx] <= easy_cap:
            continue
        excess = distances[idx] - easy_cap
        distances[idx] = easy_cap
        changed = True

        if primary_aerobic_idx is not None:
            aerobic_room = max(0.0, target_max_km - distances[primary_aerobic_idx])
            if moderate_volume and not allow_dense_aerobic and distances[primary_aerobic_idx] >= target_weekly_km * 0.22:
                aerobic_room = 0.0
            add_to_aerobic = min(excess, aerobic_room)
            if add_to_aerobic > 0:
                distances[primary_aerobic_idx] += add_to_aerobic
                excess -= add_to_aerobic

        lsd_room = max(0.0, max(target_min_km, easy_cap + 0.3) - distances[lsd_idx])
        add_to_lsd = min(excess, lsd_room)
        if add_to_lsd > 0:
            distances[lsd_idx] += add_to_lsd
            excess -= add_to_lsd

        if excess > 0:
            _redistribute_role_excess(
                workout_types=workout_types,
                distances=distances,
                amount=excess,
                ordered_types=["aerobic_run", "lsd", "easy_run", "recovery_run", "run_walk"],
                excluded_indices={idx},
                target_weekly_km=target_weekly_km,
                goal_analysis=goal_analysis,
            )

    return changed


def _enforce_long_run_hierarchy(
    workout_types: list[str],
    distances: list[float],
    goal_analysis: GoalAnalysis,
) -> list[int]:
    if not goal_analysis.performance_focus:
        return []

    lsd_idx = next((idx for idx, workout_type in enumerate(workout_types) if workout_type == "lsd"), None)
    if lsd_idx is None:
        return []

    changed: list[int] = []
    for idx, workout_type in enumerate(workout_types):
        if workout_type != "easy_run":
            continue
        if distances[idx] <= distances[lsd_idx]:
            continue
        excess = distances[idx] - distances[lsd_idx] + 0.2
        distances[idx] = max(MIN_REMAINING_SESSION_KM, distances[idx] - excess)
        changed.append(idx)
        _redistribute_role_excess(
            workout_types=workout_types,
            distances=distances,
            amount=excess,
            ordered_types=["aerobic_run", "lsd", "recovery_run", "run_walk", "easy_run"],
            excluded_indices={idx},
            target_weekly_km=sum(distances),
            goal_analysis=goal_analysis,
        )

    return changed


def _limit_builder_aerobic_density(
    workout_types: list[str],
    distances: list[float],
    target_weekly_km: float,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> bool:
    """Avoid generating multiple large aerobic runs in moderate-volume weeks.

    A second aerobic-style run can exist, but in 30-45 km performance weeks it
    should not compete with the primary medium-support run unless the runner is
    advanced. Preserving that identity keeps the weekly structure easier to
    interpret and reduces downstream repair.
    """
    if not goal_analysis.performance_focus:
        return False
    if not (30 <= target_weekly_km <= 45):
        return False
    if profile_analysis.level == "advanced" or goal_analysis.goal_family == "marathon":
        return False

    threshold = target_weekly_km * 0.22
    aerobic_indices = [
        idx for idx, wt in enumerate(workout_types)
        if wt == "aerobic_run" and distances[idx] > threshold
    ]
    if len(aerobic_indices) <= 1:
        return False

    primary_idx = max(aerobic_indices, key=lambda idx: distances[idx])
    changed = False
    for idx in aerobic_indices:
        if idx == primary_idx:
            continue
        excess = distances[idx] - threshold
        if excess <= 0:
            continue
        distances[idx] = threshold
        changed = True
        _redistribute_role_excess(
            workout_types=workout_types,
            distances=distances,
            amount=excess,
            ordered_types=["lsd", "easy_run", "recovery_run", "run_walk"],
            excluded_indices={idx},
            target_weekly_km=target_weekly_km,
            goal_analysis=goal_analysis,
        )

    return changed


def _redistribute_role_excess(
    workout_types: list[str],
    distances: list[float],
    amount: float,
    ordered_types: list[str],
    excluded_indices: set[int] | None = None,
    target_weekly_km: float = 0.0,
    goal_analysis: GoalAnalysis | None = None,
) -> None:
    if amount <= 0:
        return

    excluded = excluded_indices or set()
    remaining = amount
    _, _, target_max_km = resolve_medium_support_bounds(target_weekly_km) if target_weekly_km > 0 else (0.0, 0.0, 0.0)
    for workout_type in ordered_types:
        candidate_indices = [
            idx
            for idx, candidate_type in enumerate(workout_types)
            if candidate_type == workout_type and idx not in excluded
        ]
        for idx in candidate_indices:
            if remaining <= 0:
                return
            room = float("inf")
            per_transfer_cap = 1.0
            if (
                goal_analysis is not None
                and goal_analysis.performance_focus
                and workout_type == "aerobic_run"
                and target_weekly_km > 0
            ):
                room = max(0.0, target_max_km - distances[idx])
            if workout_type == "tempo_run":
                per_transfer_cap = 0.5
                room = min(room, 1.0)
            transfer = min(remaining, per_transfer_cap, room)
            if transfer <= 0:
                continue
            distances[idx] += transfer
            remaining = round(remaining - transfer, 4)


def _support_source_priority(workout_types: list[str], target_idx: int) -> list[int]:
    # Priority: LSD surplus first, quality surplus, aerobic_run, then easy/recovery
    # This protects core aerobic structure while allowing LSD to absorb redistributions.
    lsd = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt == "lsd"
    ]
    quality = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt in {"tempo_run", "progression_run", "marathon_pace"}
    ]
    aerobic_run = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt == "aerobic_run"
    ]
    easy_recovery = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt in {"easy_run", "recovery_run", "run_walk"}
    ]
    return lsd + quality + aerobic_run + easy_recovery


def _quality_source_priority(workout_types: list[str], target_idx: int) -> list[int]:
    # When undersized quality workouts need distance, pull from sources in this order:
    #  1. LSD surplus (prefer to trim the long run before touching support)
    #  2. aerobic_run (medium support that can absorb some trimming)
    #  3. recovery_run (short, non-structural session)
    #  4. easy_run / run_walk (preserve core aerobic structure as long as possible)
    lsd = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt == "lsd"
    ]
    aerobic = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt == "aerobic_run"
    ]
    recovery = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt == "recovery_run"
    ]
    easy = [
        idx for idx, wt in enumerate(workout_types)
        if idx != target_idx and wt in {"easy_run", "run_walk"}
    ]
    return lsd + aerobic + recovery + easy


def _pull_distance_to_target(
    distances: list[float],
    target_idx: int,
    target_km: float,
    source_indices: list[int],
) -> bool:
    needed = max(0.0, target_km - distances[target_idx])
    if needed <= 0:
        return False

    moved = 0.0
    for source_idx in source_indices:
        if source_idx == target_idx:
            continue
        available = max(0.0, distances[source_idx] - MIN_REMAINING_SESSION_KM)
        if available <= 0:
            continue
        take = min(available, needed - moved)
        if take <= 0:
            continue
        distances[source_idx] -= take
        distances[target_idx] += take
        moved += take
        if moved >= needed - 1e-6:
            break

    return moved > 0


def _push_distance_from_source(
    distances: list[float],
    source_idx: int,
    recipient_indices: list[int],
    amount: float,
) -> None:
    if amount <= 0 or not recipient_indices:
        return
    share = amount / len(recipient_indices)
    for recipient_idx in recipient_indices:
        distances[recipient_idx] += share


def _add_workout_note(note_map: dict[int, list[str]], idx: int, note: str) -> None:
    note_map.setdefault(idx, []).append(note)


def _day_gap(left_day: str, right_day: str) -> int:
    return abs(DAY_ORDER.get(left_day, 99) - DAY_ORDER.get(right_day, 99))


def _redistribute_excess(
    distances: list[float],
    workout_types: list[str],
    excess: float,
    excluded_indices: set[int],
) -> None:
    candidates = [
        idx for idx in range(len(distances)) if idx not in excluded_indices
    ]
    if not candidates or excess <= 0:
        return

    weights = [DISTANCE_WEIGHTS.get(workout_types[idx], 1.0) for idx in candidates]
    total_weight = sum(weights) or float(len(candidates))

    for idx, weight in zip(candidates, weights):
        distances[idx] += excess * (weight / total_weight)


def _round_distances_to_target(
    distances: list[float],
    target_weekly_km: float,
    workout_types: list[str] | None = None,
) -> list[float]:
    rounded = [round(max(0.0, distance), 1) for distance in distances]
    current_total = round(sum(rounded), 1)
    target_total = round(target_weekly_km, 1)
    delta = round(target_total - current_total, 1)

    if not rounded or abs(delta) < 0.1:
        return rounded

    if workout_types is None or len(workout_types) != len(rounded):
        idx = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[idx] = round(max(0.0, rounded[idx] + delta), 1)
        return rounded

    if delta > 0:
        recipient_idx = _select_positive_rounding_index(workout_types, rounded)
        if recipient_idx is None:
            recipient_idx = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[recipient_idx] = round(max(0.0, rounded[recipient_idx] + delta), 1)
        return rounded

    remaining = abs(delta)
    for idx in _negative_rounding_priority(workout_types):
        removable = max(0.0, rounded[idx] - MIN_REMAINING_SESSION_KM)
        if removable <= 0:
            continue
        take = min(removable, remaining)
        rounded[idx] = round(rounded[idx] - take, 1)
        remaining = round(remaining - take, 1)
        if remaining <= 0:
            break

    if remaining > 0:
        idx = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[idx] = round(max(0.0, rounded[idx] - remaining), 1)
    return rounded


def _select_positive_rounding_index(
    workout_types: list[str],
    distances: list[float],
) -> int | None:
    for workout_type in ["aerobic_run", "easy_run", "recovery_run", "run_walk"]:
        for idx, candidate_type in enumerate(workout_types):
            if candidate_type == workout_type:
                return idx
    for idx, candidate_type in enumerate(workout_types):
        if candidate_type == "lsd":
            return idx
    if not distances:
        return None
    return max(range(len(distances)), key=lambda i: distances[i])


def _negative_rounding_priority(workout_types: list[str]) -> list[int]:
    ordered_indices: list[int] = []
    for workout_type in ["lsd", "aerobic_run", "easy_run", "recovery_run"]:
        ordered_indices.extend(
            idx
            for idx, candidate_type in enumerate(workout_types)
            if candidate_type == workout_type and idx not in ordered_indices
        )
    ordered_indices.extend(
        idx for idx in range(len(workout_types)) if idx not in ordered_indices
    )
    return ordered_indices
