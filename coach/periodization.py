from __future__ import annotations

"""Lightweight periodization policy engine for V2 draft planning.

Phase labels alone are useful for preview text, but they are not enough for
generation. If the builder repeatedly checks `phase == TAPER` or
`phase == DELOAD`, phase behavior becomes scattered and hard to change. This
module centralizes phase behavior into small policy objects so the builder can
consume explicit instructions instead of hard-coding phase-specific rules.

This remains intentionally lightweight: no fatigue simulation, athlete-state
model, or optimizer. The policy only describes deterministic week-level
generation preferences.
"""

from dataclasses import dataclass, field

__all__ = [
    "BASE",
    "BUILD",
    "DELOAD",
    "SPECIFIC",
    "TAPER",
    "PeriodizationWeekPolicy",
    "build_periodization_policy_schedule",
    "build_periodization_schedule",
    "policy_for_phase",
]


BASE = "BASE"
BUILD = "BUILD"
DELOAD = "DELOAD"
SPECIFIC = "SPECIFIC"
TAPER = "TAPER"


@dataclass
class PeriodizationWeekPolicy:
    """Behavior contract for one week of lightweight periodization.

    The builder should consume these fields directly. Keeping the phase-to-
    behavior mapping here prevents phase-spaghetti as more planning behavior
    becomes phase-aware.
    """

    week_number: int
    phase: str

    volume_multiplier: float
    max_quality_modifier: int

    reduce_long_run_stress: bool
    allow_high_intensity: bool
    preserve_sharpness: bool
    prioritize_specificity: bool
    is_recovery_phase: bool

    notes: list[str] = field(default_factory=list)


def build_periodization_policy_schedule(
    *,
    total_weeks: int,
    performance_focus: bool,
) -> list[PeriodizationWeekPolicy]:
    """Return one generation policy per week.

    Performance blocks move toward specificity and taper sooner. Completion
    blocks spend more time in base development and use softer build phases.
    The returned policies are the generation contract; preview layers should
    still only need the simple `phase` label.
    """

    phases = _build_phase_schedule(
        total_weeks=total_weeks,
        performance_focus=performance_focus,
    )
    return [
        policy_for_phase(week_number=week_number, phase=phase)
        for week_number, phase in enumerate(phases, start=1)
    ]


def build_periodization_schedule(
    *,
    total_weeks: int,
    performance_focus: bool,
) -> list[str]:
    """Compatibility wrapper returning only phase labels."""

    return [
        policy.phase
        for policy in build_periodization_policy_schedule(
            total_weeks=total_weeks,
            performance_focus=performance_focus,
        )
    ]


def policy_for_phase(
    *,
    week_number: int,
    phase: str,
) -> PeriodizationWeekPolicy:
    """Resolve a phase label into explicit builder behavior."""

    if phase == BASE:
        return PeriodizationWeekPolicy(
            week_number=week_number,
            phase=BASE,
            volume_multiplier=0.98,
            max_quality_modifier=-1,
            reduce_long_run_stress=False,
            allow_high_intensity=True,
            preserve_sharpness=False,
            prioritize_specificity=False,
            is_recovery_phase=False,
            notes=[
                "Periodization phase: BASE - aerobic foundation and controlled progression."
            ],
        )
    if phase == DELOAD:
        return PeriodizationWeekPolicy(
            week_number=week_number,
            phase=DELOAD,
            volume_multiplier=0.85,
            max_quality_modifier=-1,
            reduce_long_run_stress=True,
            allow_high_intensity=False,
            preserve_sharpness=False,
            prioritize_specificity=False,
            is_recovery_phase=True,
            notes=[
                "Periodization phase: DELOAD - reduced load to consolidate adaptation."
            ],
        )
    if phase == SPECIFIC:
        return PeriodizationWeekPolicy(
            week_number=week_number,
            phase=SPECIFIC,
            volume_multiplier=0.96,
            max_quality_modifier=0,
            reduce_long_run_stress=False,
            allow_high_intensity=True,
            preserve_sharpness=True,
            prioritize_specificity=True,
            is_recovery_phase=False,
            notes=[
                "Periodization phase: SPECIFIC - race-oriented structure with preserved sharpness."
            ],
        )
    if phase == TAPER:
        return PeriodizationWeekPolicy(
            week_number=week_number,
            phase=TAPER,
            volume_multiplier=0.75,
            max_quality_modifier=-1,
            reduce_long_run_stress=True,
            allow_high_intensity=True,
            preserve_sharpness=True,
            prioritize_specificity=False,
            is_recovery_phase=True,
            notes=[
                "Periodization phase: TAPER - reduced volume while preserving light sharpness."
            ],
        )
    return PeriodizationWeekPolicy(
        week_number=week_number,
        phase=BUILD,
        volume_multiplier=1.0,
        max_quality_modifier=0,
        reduce_long_run_stress=False,
        allow_high_intensity=True,
        preserve_sharpness=False,
        prioritize_specificity=False,
        is_recovery_phase=False,
        notes=[
            "Periodization phase: BUILD - progressive workload with normal quality density."
        ],
    )


def _build_phase_schedule(
    *,
    total_weeks: int,
    performance_focus: bool,
) -> list[str]:
    if total_weeks <= 0:
        return []
    if total_weeks == 1:
        return [TAPER if performance_focus else BASE]
    if total_weeks == 2:
        return [BASE, TAPER if performance_focus else BUILD]
    if total_weeks <= 4:
        return _short_schedule(total_weeks, performance_focus)

    return (
        _performance_schedule(total_weeks)
        if performance_focus
        else _completion_schedule(total_weeks)
    )


def _short_schedule(total_weeks: int, performance_focus: bool) -> list[str]:
    if performance_focus:
        pattern = [BASE, BUILD, SPECIFIC, TAPER]
    else:
        pattern = [BASE, BASE, BUILD, DELOAD]
    return pattern[:total_weeks]


def _performance_schedule(total_weeks: int) -> list[str]:
    schedule = [BUILD for _ in range(total_weeks)]
    schedule[0] = BASE
    if total_weeks >= 6:
        schedule[1] = BASE
    schedule[-1] = TAPER
    if total_weeks >= 5:
        schedule[-2] = SPECIFIC
    if total_weeks >= 6:
        schedule[-3] = DELOAD
    return schedule


def _completion_schedule(total_weeks: int) -> list[str]:
    schedule = [BASE for _ in range(total_weeks)]
    build_start = max(2, int(total_weeks * 0.45))
    specific_start = max(build_start + 1, int(total_weeks * 0.80))

    for idx in range(build_start, total_weeks):
        schedule[idx] = BUILD
    for idx in range(specific_start, total_weeks):
        schedule[idx] = SPECIFIC

    if total_weeks >= 6:
        schedule[-2] = DELOAD
    if total_weeks >= 8:
        schedule[-1] = TAPER

    return schedule
