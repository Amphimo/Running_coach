from __future__ import annotations

"""Structured strategy rules for future plan building.

`StrategySelection` only describes the chosen planning direction.

`StrategyRules` defines concrete planning constraints and workout-structure
rules that a future plan builder can apply.

This module still does not generate actual workouts. It only translates
strategy metadata into rule-layer constraints.

Completion plans stay conservative so first-time or lower-readiness runners
can build durability safely. Performance plans reserve space for quality
structure because 10K pace improvement depends on threshold, interval, and
aerobic-support work rather than easy mileage alone.
"""

from dataclasses import dataclass, field

from .strategy_selector import StrategySelection

__all__ = ["StrategyRules", "build_strategy_rules"]


QUALITY_WORKOUTS = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
}

LOW_INTENSITY_WORKOUTS = {
    "easy_run",
    "aerobic_run",
    "recovery_run",
    "lsd",
    "run_walk",
    "strides",
}


@dataclass
class StrategyRules:
    """Concrete planning constraints derived from a selected strategy."""

    workout_pool: list[str]
    required_workouts: list[str]
    forbidden_workouts: list[str]
    max_quality_sessions_per_week: int
    long_run_multiplier: float
    max_long_run_ratio: float
    easy_ratio_target: float
    notes: list[str] = field(default_factory=list)


def build_strategy_rules(selection: StrategySelection) -> StrategyRules:
    """Build rule-layer planning constraints from strategy metadata."""

    rules = _base_rules_for_strategy(selection.strategy_name)

    rules.notes.append(
        "Strategy rules operate at the metadata layer and do not build workouts directly."
    )
    rules.notes.append(
        "Placeholder workout labels such as run_walk, strides, and progression_run "
        "are allowed here for future plan-builder support."
    )

    _apply_intensity_policy(rules, selection.intensity_policy)
    _apply_long_run_policy(rules, selection.long_run_policy)
    _apply_progression_policy(rules, selection.progression_policy)
    _normalize_rules(rules)

    return rules


def _base_rules_for_strategy(strategy_name: str) -> StrategyRules:
    builders = {
        "five_k_completion": _rules_for_five_k_completion,
        "five_k_performance": _rules_for_five_k_performance,
        "ten_k_completion": _rules_for_ten_k_completion,
        "ten_k_performance": _rules_for_ten_k_performance,
        "endurance_event": _rules_for_endurance_event,
        "marathon_event": _rules_for_marathon_event,
        "volume_building": _rules_for_volume_building,
        "general_fitness": _rules_for_general_fitness,
    }
    return builders.get(strategy_name, _rules_for_general_fitness)()


def _rules_for_five_k_completion() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "run_walk", "strides"],
        required_workouts=["easy_run"],
        forbidden_workouts=["interval_run", "sprint", "marathon_pace"],
        max_quality_sessions_per_week=0,
        long_run_multiplier=1.0,
        max_long_run_ratio=0.35,
        easy_ratio_target=0.90,
        notes=[
            "5K completion uses fewer quality sessions because completion-first planning "
            "prioritizes durability, consistency, and total-load tolerance.",
        ],
    )


def _rules_for_five_k_performance() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "tempo_run", "interval_run", "strides"],
        required_workouts=["easy_run"],
        forbidden_workouts=["marathon_pace"],
        max_quality_sessions_per_week=2,
        long_run_multiplier=1.1,
        max_long_run_ratio=0.35,
        easy_ratio_target=0.80,
        notes=[
            "5K performance allows more intensity because pace development, threshold work, "
            "and interval support are goal-critical.",
        ],
    )


def _rules_for_ten_k_completion() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "lsd", "run_walk", "strides"],
        required_workouts=["easy_run", "lsd"],
        forbidden_workouts=["sprint"],
        max_quality_sessions_per_week=0,
        long_run_multiplier=1.2,
        max_long_run_ratio=0.40,
        easy_ratio_target=0.85,
        notes=[
            "10K completion still emphasizes completion durability, so quality is limited "
            "and long-run support is introduced in a controlled way.",
            "Completion-focused 10K plans stay intentionally simple to minimize injury risk and avoid unnecessary pace pressure.",
        ],
    )


def _rules_for_ten_k_performance() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "aerobic_run", "lsd", "tempo_run", "interval_run", "strides"],
        required_workouts=["easy_run", "aerobic_run", "lsd"],
        forbidden_workouts=["marathon_pace"],
        max_quality_sessions_per_week=2,
        long_run_multiplier=1.3,
        max_long_run_ratio=0.40,
        easy_ratio_target=0.75,
        notes=[
            "10K performance supports more intensity because threshold and interval work "
            "directly improve pace-specific performance.",
            "Performance-focused 10K plans should preserve tempo, interval, and aerobic-support structure rather than defaulting to easy running only.",
        ],
    )


def _rules_for_endurance_event() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "aerobic_run", "lsd", "tempo_run", "progression_run"],
        required_workouts=["lsd"],
        forbidden_workouts=["sprint"],
        max_quality_sessions_per_week=2,
        long_run_multiplier=1.5,
        max_long_run_ratio=0.45,
        easy_ratio_target=0.80,
        notes=[
            "Endurance-event strategies require larger long-run support because the event "
            "depends on sustained aerobic durability and long-run tolerance.",
        ],
    )


def _rules_for_marathon_event() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "aerobic_run", "lsd", "marathon_pace", "tempo_run"],
        required_workouts=["lsd", "marathon_pace"],
        forbidden_workouts=["sprint"],
        max_quality_sessions_per_week=2,
        long_run_multiplier=1.8,
        max_long_run_ratio=0.50,
        easy_ratio_target=0.85,
        notes=[
            "Marathon strategies require the largest long-run support because the event "
            "places the highest demand on long-duration aerobic durability and specific pacing.",
        ],
    )


def _rules_for_volume_building() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "lsd"],
        required_workouts=["easy_run"],
        forbidden_workouts=["sprint", "interval_run"],
        max_quality_sessions_per_week=0,
        long_run_multiplier=1.3,
        max_long_run_ratio=0.40,
        easy_ratio_target=0.95,
        notes=[
            "Volume-building prioritizes easy running and protects against intensity-driven disruption.",
        ],
    )


def _rules_for_general_fitness() -> StrategyRules:
    return StrategyRules(
        workout_pool=["easy_run", "recovery_run", "strides"],
        required_workouts=["easy_run"],
        forbidden_workouts=[],
        max_quality_sessions_per_week=1,
        long_run_multiplier=1.0,
        max_long_run_ratio=0.35,
        easy_ratio_target=0.90,
        notes=[
            "General fitness stays conservative by default and keeps the rule set broadly applicable.",
        ],
    )


def _apply_intensity_policy(rules: StrategyRules, intensity_policy: str) -> None:
    if intensity_policy == "low_intensity_only":
        rules.max_quality_sessions_per_week = 0
        rules.forbidden_workouts.extend(sorted(QUALITY_WORKOUTS))
        rules.workout_pool = [
            workout for workout in rules.workout_pool if workout in LOW_INTENSITY_WORKOUTS
        ]
        rules.notes.append(
            "Low-intensity-only policy removes quality workouts and forces zero quality sessions."
        )
        if "strides" in rules.workout_pool:
            rules.notes.append(
                "Strides are preserved under low-intensity-only handling because they act as short neuromuscular accelerations rather than full quality sessions."
            )
        return

    if intensity_policy == "performance_quality":
        rules.notes.append(
            "Performance-quality policy preserves higher-intensity options because pace and event performance matter."
        )
        return

    if intensity_policy == "controlled_quality":
        rules.notes.append(
            "Controlled-quality policy preserves the base mapping and keeps quality conservative."
        )


def _apply_long_run_policy(rules: StrategyRules, long_run_policy: str) -> None:
    if long_run_policy == "none":
        rules.long_run_multiplier = 1.0
        rules.max_long_run_ratio = min(rules.max_long_run_ratio, 0.35)
        rules.required_workouts = [workout for workout in rules.required_workouts if workout != "lsd"]
        rules.forbidden_workouts.append("lsd")
        rules.workout_pool = [workout for workout in rules.workout_pool if workout != "lsd"]
        rules.notes.append(
            "No-long-run policy disables LSD and caps long-run support at a minimal level."
        )
        return

    if long_run_policy == "minimal":
        rules.max_long_run_ratio = min(rules.max_long_run_ratio, 0.35)
        rules.long_run_multiplier = min(rules.long_run_multiplier, 1.1)
        rules.notes.append(
            "Minimal long-run policy keeps long-run support present but tightly capped."
        )
        return

    if long_run_policy == "extended":
        rules.notes.append(
            "Extended long-run policy preserves larger long-run support for endurance and marathon demands."
        )
        return

    if long_run_policy == "standard":
        rules.notes.append("Standard long-run policy preserves the base long-run configuration.")


def _apply_progression_policy(rules: StrategyRules, progression_policy: str) -> None:
    if progression_policy == "conservative":
        rules.notes.append(
            "Conservative progression means later planners should use slower weekly load growth and stricter progression control."
        )
        return

    if progression_policy == "aggressive":
        rules.notes.append(
            "Aggressive progression means later planners may use more assertive volume progression without changing Step 5 rule caps."
        )
        return

    rules.notes.append("Standard progression preserves default load-growth assumptions.")


def _normalize_rules(rules: StrategyRules) -> None:
    rules.workout_pool = _dedupe_preserve_order(rules.workout_pool)
    rules.required_workouts = _dedupe_preserve_order(rules.required_workouts)
    rules.forbidden_workouts = _dedupe_preserve_order(rules.forbidden_workouts)
    rules.notes = _dedupe_preserve_order(rules.notes)

    # If a workout is forbidden, it should not remain available in the pool.
    forbidden = set(rules.forbidden_workouts)
    rules.workout_pool = [workout for workout in rules.workout_pool if workout not in forbidden]

    # Required workouts cannot also be forbidden.
    rules.required_workouts = [
        workout for workout in rules.required_workouts if workout not in forbidden
    ]


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
