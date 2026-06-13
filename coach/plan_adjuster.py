"""
PlanAdjuster — Rule-Based Draft Plan Adjustment Layer

=============================================================================
ARCHITECTURE PHILOSOPHY
=============================================================================

WHY DETERMINISTIC ADJUSTMENT IS SAFER
-------------------------------------
A deterministic adjuster produces the same output for the same input every
time.  This makes behaviour auditable, testable, and predictable.  When a
coach or user asks "why did week 5 change?", the answer is always a traceable
rule firing — never a probabilistic guess.  Injury-risk scenarios demand this
level of explainability.

WHY REVIEWER AND ADJUSTER ARE SEPARATED
----------------------------------------
The PlanReviewer answers "WHAT is wrong?" — it diagnoses issues and emits
structured PlanIssue objects.  The PlanAdjuster answers "HOW to repair?" — it
reads those issues and applies targeted surgical fixes.  Keeping these as two
distinct modules means:
  - The reviewer never mutates plan state (pure analysis).
  - The adjuster never re-diagnoses (pure transformation).
  - Either module can be upgraded or replaced independently.

WHY LOCALIZED REPAIR OVER REGENERATION
--------------------------------------
Full plan regeneration is expensive, unpredictable, and risks destroying
well-structured sections.  A plan that is 90 % correct should receive a
10 % patch, not a complete rewrite.  Localized repair preserves:
  - weekly continuity
  - progression trends
  - support-aerobic structure
  - the runner's established rhythm

WHY AI REMAINS OPTIONAL AND NON-AUTHORITATIVE
----------------------------------------------
The architecture provides extension points for LLM-based review
(LLMReviewProvider), but the current system never depends on AI output.
AI suggestions are advisory only — the rule-based adjuster always has
final authority.  This ensures the system remains safe, deterministic,
and fully functional without external API dependencies.

WHY RULE-BASED REPAIR IS THE CORE SAFETY MECHANISM
---------------------------------------------------
Rules encode domain expertise (coaching literature, safety thresholds) in a
form that is inspectable, versionable, and unit-testable.  They serve as the
"safety net" that catches every issue, regardless of whether an AI layer is
present.  Future AI layers will *augment* these rules, never replace them.

=============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Protocol
    from .goal_analyzer import GoalAnalysis
    from .strategy_selector import StrategySelection
else:
    class Protocol:  # type: ignore[no-redef]
        """Stub for Python <3.8 where typing.Protocol does not exist."""
        pass

from .constraints import MEDIUM_SUPPORT_RATIO_TARGET
from .constraints import classify_medium_support_distance
from .constraints import resolve_medium_support_bounds
from .draft_plan_builder import DraftPlan, DraftWeek, DraftWorkout
from .plan_reviewer import PlanIssue, PlanReviewResult
from .profile_analyzer import ProfileAnalysis
from .strategy_rules import StrategyRules


# ---------------------------------------------------------------------------
# Maximum iterative repair passes before giving up.
# ---------------------------------------------------------------------------
MAX_ADJUSTMENT_PASSES: int = 3

# Small distance increments used for surgical volume changes (km).
_LSD_REDUCE_STEP: float = 2.0
_LSD_REDUCE_STEP_MINOR: float = 1.0
_VOLUME_TRANSFER_STEP: float = 1.0
_MIN_REMAINING_SESSION_KM: float = 3.0

# Workout type constants (mirrored from models.py to avoid circular imports).
_WORKOUT_EASY = "easy_run"
_WORKOUT_AEROBIC = "aerobic_run"
_WORKOUT_RECOVERY = "recovery_run"
_WORKOUT_LSD = "lsd"
_WORKOUT_TEMPO = "tempo_run"
_WORKOUT_INTERVAL = "interval_run"
_WORKOUT_SPRINT = "sprint"
_WORKOUT_MARATHON_PACE = "marathon_pace"
_WORKOUT_STRIDES = "strides"
_WORKOUT_FARTLEK = "fartlek"
_WORKOUT_CROSS = "cross_training"
_WORKOUT_PROGRESSION = "progression_run"

# Sets for quick membership tests.
_QUALITY_WORKOUTS = {
    _WORKOUT_TEMPO,
    _WORKOUT_INTERVAL,
    _WORKOUT_SPRINT,
    _WORKOUT_MARATHON_PACE,
    _WORKOUT_PROGRESSION,
}
_SUPPORT_AEROBIC_WORKOUTS = {
    _WORKOUT_EASY,
    _WORKOUT_AEROBIC,
    _WORKOUT_RECOVERY,
}

# Preferred replacement mapping for forbidden / high-risk workouts.
_FORBIDDEN_REPLACEMENTS: dict[str, str] = {
    _WORKOUT_SPRINT: _WORKOUT_STRIDES,
    _WORKOUT_INTERVAL: _WORKOUT_AEROBIC,
    _WORKOUT_TEMPO: _WORKOUT_EASY,
    _WORKOUT_MARATHON_PACE: _WORKOUT_AEROBIC,
}

# Intensity label lookup for replacement workouts.
_INTENSITY_MAP: dict[str, str] = {
    _WORKOUT_EASY: "low",
    _WORKOUT_AEROBIC: "low_moderate",
    _WORKOUT_RECOVERY: "low",
    _WORKOUT_LSD: "low",
    _WORKOUT_TEMPO: "moderate",
    _WORKOUT_INTERVAL: "high",
    _WORKOUT_SPRINT: "high",
    _WORKOUT_MARATHON_PACE: "moderate",
    _WORKOUT_STRIDES: "low",
    _WORKOUT_FARTLEK: "moderate",
    _WORKOUT_CROSS: "low",
    _WORKOUT_PROGRESSION: "moderate",
}


# ============================================================================
# RESULT DATACLASSES
# ============================================================================


@dataclass
class AdjustmentAction:
    """Records a single adjustment that was applied to the plan.

    Each action is a traceable, explainable modification — the cornerstone
    of deterministic, auditable plan repair.
    """

    week_number: int
    action_type: str
    description: str


@dataclass
class AdjustedPlanResult:
    """Outcome of the adjustment process.

    Contains the repaired plan, a log of every action taken, and any
    issues that could not be resolved through rule-based repair.
    """

    adjusted_plan: DraftPlan
    actions: list[AdjustmentAction]
    unresolved_issues: list[PlanIssue]


# ============================================================================
# AI EXTENSIBILITY PLACEHOLDERS
# ============================================================================
# These dataclasses and protocols exist so that future AI / LLM review
# layers can be plugged in WITHOUT modifying the core adjuster logic.
# They are deliberately minimal and currently unused.
# ---------------------------------------------------------------------------


@dataclass
class AIReviewSuggestion:
    """Advisory suggestion from an AI review provider.

    This is *never* applied automatically — it must be validated by the
    rule-based adjuster before any mutation occurs.  This preserves the
    deterministic safety guarantee.
    """

    issue_code: str
    message: str
    suggested_action: str
    confidence: float


class PlanReviewProvider(Protocol):
    """Interface for pluggable plan review strategies.

    Implementations may be rule-based (deterministic) or AI-backed
    (probabilistic).  The adjuster treats all providers uniformly.
    """

    def review(
        self,
        draft_plan: DraftPlan,
        review_result: PlanReviewResult,
    ) -> list[AIReviewSuggestion]:
        """Return advisory suggestions for plan improvement."""
        ...


class RuleBasedReviewProvider:
    """Deterministic review provider (current default).

    Placeholder — the rule-based path is already handled inline by the
    adjuster's own logic.  This class exists so that future refactors
    can extract review logic into a separate provider if desired.
    """

    def review(
        self,
        draft_plan: DraftPlan,
        review_result: PlanReviewResult,
    ) -> list[AIReviewSuggestion]:
        return []


class LLMReviewProvider:
    """AI-backed review provider (future extension point).

    NOT YET IMPLEMENTED.  When implemented, it MUST:
      - return suggestions only (never mutate the plan directly)
      - include a confidence score
      - be overridable by the rule-based adjuster
    """

    def review(
        self,
        draft_plan: DraftPlan,
        review_result: PlanReviewResult,
    ) -> list[AIReviewSuggestion]:
        raise NotImplementedError(
            "LLMReviewProvider is a future extension point. "
            "Implementations must never mutate the plan directly."
        )


# ============================================================================
# HELPER UTILITIES
# ============================================================================


def _get_week(plan: DraftPlan, week_number: int) -> Optional[DraftWeek]:
    """Retrieve a week by its 1-based week_number, or None."""
    for w in plan.weeks:
        if w.week_number == week_number:
            return w
    return None


def _workouts_by_type(week: DraftWeek, workout_type: str) -> list[DraftWorkout]:
    """Return all workouts in *week* matching *workout_type*."""
    return [w for w in week.workouts if w.workout_type == workout_type]


def _total_weekly_km(week: DraftWeek) -> float:
    """Sum of planned_km across every workout in the week."""
    return sum(w.planned_km for w in week.workouts)


def _find_support_sessions(week: DraftWeek) -> list[DraftWorkout]:
    """Return all support/aerobic workouts in the week."""
    return [w for w in week.workouts if w.workout_type in _SUPPORT_AEROBIC_WORKOUTS]


def _preferred_role_redistribution_types(
    goal_analysis: GoalAnalysis,
) -> list[str]:
    """Return redistribution order that respects workout roles.

    Performance plans should strengthen aerobic_run first, then protect LSD,
    and only then add back to easy runs. Completion plans stay simpler and let
    easy runs absorb more support volume.
    """
    if goal_analysis.performance_focus:
        return [_WORKOUT_AEROBIC, _WORKOUT_LSD, _WORKOUT_TEMPO, _WORKOUT_EASY, _WORKOUT_RECOVERY]
    return [_WORKOUT_EASY, _WORKOUT_LSD, _WORKOUT_RECOVERY, _WORKOUT_AEROBIC]


def _resolve_primary_aerobic_run(week: DraftWeek) -> DraftWorkout | None:
    aerobic_runs = _workouts_by_type(week, _WORKOUT_AEROBIC)
    if not aerobic_runs:
        return None
    return max(aerobic_runs, key=lambda workout: workout.planned_km)


def _has_primary_medium_support(week: DraftWeek) -> bool:
    primary = _resolve_primary_aerobic_run(week)
    if primary is None:
        return False
    return classify_medium_support_distance(primary.planned_km, _total_weekly_km(week)) in {"acceptable", "strong"}


def _can_create_secondary_large_aerobic(
    week: DraftWeek,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
) -> bool:
    if not goal_analysis.performance_focus:
        return True
    weekly_km = _total_weekly_km(week)
    if weekly_km < 30 or weekly_km > 45:
        return True
    if profile.level == "advanced":
        return True

    threshold = weekly_km * MEDIUM_SUPPORT_RATIO_TARGET[0]
    large_aerobic_runs = [
        workout
        for workout in week.workouts
        if workout.workout_type == _WORKOUT_AEROBIC and workout.planned_km >= threshold
    ]
    return len(large_aerobic_runs) == 0


def _redistribute_role_volume(
    week: DraftWeek,
    amount_km: float,
    source_workout: DraftWorkout,
    goal_analysis: GoalAnalysis,
    profile: ProfileAnalysis,
    action_type: str,
    action_phrase: str,
) -> tuple[list[AdjustmentAction], float]:
    """Redistribute removed volume while preserving workout-role clarity.

    Small weekly-volume drift is preferable to severe structural distortion,
    but silent 3-4 km loss is not acceptable. This helper therefore attempts
    role-aware redistribution first and tolerates only up to about 1 km of
    unresolved drift.
    """
    actions: list[AdjustmentAction] = []
    remaining = round(amount_km, 1)
    weekly_km = _total_weekly_km(week)
    _, _, medium_target_max = resolve_medium_support_bounds(weekly_km)
    tolerance = 1.0

    for workout_type in _preferred_role_redistribution_types(goal_analysis):
        if remaining <= tolerance:
            break
        targets = [
            workout
            for workout in week.workouts
            if workout is not source_workout and workout.workout_type == workout_type
        ]
        if workout_type == _WORKOUT_AEROBIC:
            primary = _resolve_primary_aerobic_run(week)
            targets = [primary] if primary is not None else targets[:1]
        for target in targets:
            if remaining <= tolerance:
                break
            room = float("inf")
            step = _VOLUME_TRANSFER_STEP
            if goal_analysis.performance_focus and workout_type == _WORKOUT_AEROBIC:
                room = max(0.0, medium_target_max - target.planned_km)
            elif goal_analysis.performance_focus and workout_type == _WORKOUT_TEMPO:
                room = 0.5
                step = 0.5
            transfer = min(remaining, step, room)
            if transfer <= 0:
                continue
            old_target_km = target.planned_km
            _smooth_adjustment(week, target, old_target_km, old_target_km + transfer)
            remaining = round(remaining - transfer, 1)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type=action_type,
                    description=(
                        f"{action_phrase} into {target.workout_type} on {target.day} "
                        f"to preserve aerobic hierarchy while avoiding oversized easy-run dominance."
                    ),
                )
            )

    return actions, max(0.0, round(remaining, 1))


def _redistribute_volume(
    week: DraftWeek,
    amount_km: float,
    source_workout: DraftWorkout,
    preferred_types: list[str],
) -> list[AdjustmentAction]:
    """Transfer *amount_km* from *source_workout* to other workouts.

    Distributes the volume across existing workouts of *preferred_types*
    in small increments, preserving weekly totals.

    Returns a list of AdjustmentAction records describing every change.
    """
    actions: list[AdjustmentAction] = []
    remaining = amount_km

    # Try to add to existing support/aerobic workouts first.
    for pref_type in preferred_types:
        if remaining <= 0:
            break
        targets = [
            w
            for w in week.workouts
            if w.workout_type == pref_type and w is not source_workout
        ]
        for target in targets:
            if remaining <= 0:
                break
            transfer = min(_VOLUME_TRANSFER_STEP, remaining)
            target.planned_km = round(target.planned_km + transfer, 1)
            remaining = round(remaining - transfer, 1)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type="increase_support_aerobic",
                    description=(
                        f"Redistributed support volume into {target.workout_type} on {target.day} "
                        f"to preserve aerobic hierarchy and avoid oversized easy-run dominance."
                    ),
                )
            )

    # If there is still remaining volume and no suitable targets,
    # we accept the reduction as-is (better than unbalanced inflation).
    return actions


def _redistribute_volume_under_completion_cap(
    week: DraftWeek,
    amount_km: float,
    source_workout: DraftWorkout,
    goal_distance_km: float,
) -> list[AdjustmentAction]:
    """Redistribute volume without letting any session exceed goal distance."""
    actions: list[AdjustmentAction] = []
    remaining = amount_km
    candidate_types = [
        _WORKOUT_AEROBIC,
        _WORKOUT_EASY,
        _WORKOUT_RECOVERY,
        _WORKOUT_LSD,
        _WORKOUT_TEMPO,
        _WORKOUT_PROGRESSION,
    ]

    for candidate_type in candidate_types:
        if remaining <= 0:
            break
        targets = [
            workout
            for workout in week.workouts
            if workout is not source_workout
            and workout.workout_type == candidate_type
            and workout.planned_km < goal_distance_km
        ]
        for target in targets:
            if remaining <= 0:
                break
            room = max(0.0, goal_distance_km - target.planned_km)
            if room <= 0:
                continue
            transfer = min(_VOLUME_TRANSFER_STEP, remaining, room)
            if transfer <= 0:
                continue
            target.planned_km = round(target.planned_km + transfer, 1)
            remaining = round(remaining - transfer, 1)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type="reduce_completion_overdistance",
                    description=(
                        f"Redistributed {transfer} km to {target.workout_type} "
                        f"({target.day}) without exceeding the completion-goal cap"
                    ),
                )
            )

    return actions


def _smooth_adjustment(
    week: DraftWeek,
    workout: DraftWorkout,
    old_km: float,
    new_km: float,
) -> None:
    """Ensure a workout stays within reasonable bounds after adjustment.

    Guards against negative or zero-distance workouts, and rounds to
    one decimal place for cleanliness.
    """
    workout.planned_km = max(0.5, round(new_km, 1))


def _collapse_actions_by_type(
    actions: list[AdjustmentAction],
) -> list[AdjustmentAction]:
    """Keep at most one action record per week/action_type pair.

    A single repair pass may perform several tiny substeps for one conceptual
    adjustment. Those substeps should not appear as repeated executions of the
    same action type for the same week.
    """
    collapsed: dict[tuple[int, str], AdjustmentAction] = {}
    for action in actions:
        key = (action.week_number, action.action_type)
        existing = collapsed.get(key)
        if existing is None:
            collapsed[key] = AdjustmentAction(
                week_number=action.week_number,
                action_type=action.action_type,
                description=action.description,
            )
            continue
        if action.description and action.description not in existing.description:
            existing.description = f"{existing.description} {action.description}"
    return list(collapsed.values())


def _blocking_unresolved_issues(
    issues: list[PlanIssue],
) -> list[PlanIssue]:
    """Return only unresolved issues that should still block readiness."""
    return [issue for issue in issues if issue.severity in {"warning", "critical"}]


# ============================================================================
# ADJUSTMENT TYPE IMPLEMENTATIONS
# ============================================================================


def _reduce_lsd(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """5A — Reduce LSD distance and redistribute to support sessions.

    Triggered by: lsd_ratio_exceeded, lsd_capacity_exceeded, lsd_day_overload

    Philosophy:
        Remove a small amount from LSD (1–2 km) and redistribute that
        volume to aerobic_run, easy_run, or recovery_run.  This preserves
        total weekly mileage while improving the ratio.
    """
    actions: list[AdjustmentAction] = []
    lsd_workouts = _workouts_by_type(week, _WORKOUT_LSD)
    if not lsd_workouts:
        return actions

    lsd = lsd_workouts[0]  # Typically only one LSD per week.

    # Determine reduction amount — use smaller step for minor issues.
    reduce_km = (
        _LSD_REDUCE_STEP_MINOR
        if issue.severity == "info"
        else _LSD_REDUCE_STEP
    )
    # Don't reduce below a reasonable minimum.
    reduce_km = min(reduce_km, lsd.planned_km - 4.0)
    if reduce_km <= 0:
        return actions

    old_km = lsd.planned_km
    _smooth_adjustment(week, lsd, old_km, old_km - reduce_km)

    actions.append(
        AdjustmentAction(
            week_number=week.week_number,
            action_type="reduce_lsd",
            description=(
                f"Reduced LSD from {old_km} km to {lsd.planned_km} km "
                f"(-{reduce_km} km)"
            ),
        )
    )

    # Redistribute the removed volume to support sessions.
    actions.extend(
        _redistribute_volume(
            week,
            reduce_km,
            lsd,
            preferred_types=_preferred_role_redistribution_types(goal_analysis),
        )
    )

    return actions


def _increase_support_aerobic(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """5B — Create or strengthen a true medium aerobic support session.

    Triggered by: increase_support_aerobic adjustment_hint

    A true medium-support session sits at 10–12 km or 20–28% of weekly
    volume, bridging the gap between standard easy runs and the LSD.
    Without it, the plan relies too heavily on the long run for volume.

    Strategy (in priority order):
        1. Convert the largest easy_run → aerobic_run and increase its
           distance toward the medium-support band.
        2. If no easy_run exists, increase an existing aerobic_run.
        3. As a last resort, slightly reduce LSD and transfer distance
           to a support session.
    """
    actions: list[AdjustmentAction] = []
    total_km = _total_weekly_km(week)
    strong_min, target_min, _ = resolve_medium_support_bounds(total_km)

    # Helper: pull distance from LSD to fund a support increase,
    # keeping weekly total stable.
    def _fund_from_lsd(needed: float) -> float:
        lsd_workouts = _workouts_by_type(week, _WORKOUT_LSD)
        if not lsd_workouts or needed <= 0:
            return 0.0
        lsd = lsd_workouts[0]
        available = max(0.0, lsd.planned_km - 8.0)
        take = min(needed, available, _VOLUME_TRANSFER_STEP)
        if take > 0:
            _smooth_adjustment(week, lsd, lsd.planned_km, lsd.planned_km - take)
        return take

    # Strategy 1: Convert an easy_run → aerobic_run and grow it.
    aerobic_workouts = _workouts_by_type(week, _WORKOUT_AEROBIC)
    if aerobic_workouts:
        target = max(aerobic_workouts, key=lambda workout: workout.planned_km)
        old_km = target.planned_km
        current_status = classify_medium_support_distance(old_km, total_km)
        if current_status != "strong":
            desired_km = strong_min if current_status == "acceptable" else target_min
            add_km = min(max(0.0, desired_km - old_km), 2.0)
            if add_km > 0:
                _smooth_adjustment(week, target, old_km, old_km + add_km)
                _fund_from_lsd(add_km)
                actions.append(
                    AdjustmentAction(
                        week_number=week.week_number,
                        action_type="increase_support_aerobic",
                        description=(
                            "Redistributed support volume to strengthen the primary "
                            f"aerobic_run on {target.day} while preserving long-run balance "
                            f"({old_km} km to {target.planned_km} km)."
                        ),
                    )
                )
        return actions

    easy_workouts = _workouts_by_type(week, _WORKOUT_EASY)
    if easy_workouts and _can_create_secondary_large_aerobic(week, profile, goal_analysis):
        # Pick the largest easy_run as the conversion candidate.
        target = max(easy_workouts, key=lambda workout: workout.planned_km)
        old_type = target.workout_type
        old_km = target.planned_km
        target.workout_type = _WORKOUT_AEROBIC
        target.intensity = _INTENSITY_MAP[_WORKOUT_AEROBIC]

        # Grow toward the medium-support band if below it.
        if old_km < target_min:
            add_km = min(max(0.0, target_min - old_km), 2.0)
            if add_km > 0:
                _smooth_adjustment(week, target, old_km, old_km + add_km)
                _fund_from_lsd(add_km)

        actions.append(
            AdjustmentAction(
                week_number=week.week_number,
                action_type="increase_support_aerobic",
                description=(
                    f"Redistributed aerobic structure: converted {old_type} "
                    f"on {target.day} to aerobic_run "
                    f"({old_km} km → {target.planned_km} km) "
                    f"to create medium aerobic support"
                ),
            )
        )
        return actions

    # Strategy 3: Reduce LSD slightly and transfer to a support session.
    lsd_workouts = _workouts_by_type(week, _WORKOUT_LSD)
    support = _find_support_sessions(week)
    if lsd_workouts and support:
        lsd = lsd_workouts[0]
        transfer = min(_VOLUME_TRANSFER_STEP, lsd.planned_km - 8.0)
        if transfer > 0:
            recipient = max(support, key=lambda w: w.planned_km)
            old_lsd_km = lsd.planned_km
            old_recipient_km = recipient.planned_km
            _smooth_adjustment(week, lsd, old_lsd_km, old_lsd_km - transfer)
            _smooth_adjustment(week, recipient, old_recipient_km, old_recipient_km + transfer)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type="increase_support_aerobic",
                    description=(
                        f"Redistributed long-run volume into aerobic support: "
                        f"LSD {old_lsd_km} → {lsd.planned_km} km, "
                        f"{recipient.workout_type} {old_recipient_km} → {recipient.planned_km} km"
                    ),
                )
            )

    return actions


def _remove_quality_session(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """5C — Remove excess quality session by converting to aerobic.

    Triggered by: remove_quality_session adjustment_hint

    Priority:
        interval_run → aerobic_run  (first choice)
        tempo_run → aerobic_run     (second choice)
        other quality → aerobic_run (fallback)

    We never simply delete a workout — that would break weekly structure.
    The removed distance is redistributed to support sessions to preserve
    total weekly volume.
    """
    actions: list[AdjustmentAction] = []

    # Collect quality workouts in priority order for conversion.
    conversion_priority = [
        _WORKOUT_INTERVAL,
        _WORKOUT_TEMPO,
        _WORKOUT_FARTLEK,
        _WORKOUT_MARATHON_PACE,
        _WORKOUT_PROGRESSION,
    ]

    target: Optional[DraftWorkout] = None
    for qtype in conversion_priority:
        candidates = _workouts_by_type(week, qtype)
        if candidates:
            target = candidates[-1]  # Convert the last one of this type.
            break

    if target is None:
        # Fallback: find any quality workout.
        for w in week.workouts:
            if w.workout_type in _QUALITY_WORKOUTS:
                target = w
                break

    if target is None:
        return actions

    old_type = target.workout_type
    old_km = target.planned_km
    new_km = max(old_km - 1.0, 3.0)
    removed_km = old_km - new_km

    target.workout_type = _WORKOUT_AEROBIC
    target.intensity = _INTENSITY_MAP[_WORKOUT_AEROBIC]
    _smooth_adjustment(week, target, old_km, new_km)

    actions.append(
        AdjustmentAction(
            week_number=week.week_number,
            action_type="remove_quality_session",
            description=(
                f"Reduced high-intensity density by replacing {old_type} "
                f"on {target.day} with aerobic support running "
                f"({old_km} km → {target.planned_km} km)"
            ),
        )
    )

    # Redistribute removed distance to support sessions to preserve weekly volume.
    if removed_km > 0:
        actions.extend(
            _redistribute_volume(
                week,
                removed_km,
                target,
                preferred_types=_preferred_role_redistribution_types(goal_analysis),
            )
        )

    return actions


def _rebalance_weekly_volume(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """5D — Redistribute volume to fix weekly mismatch or day overload.

    Triggered by: weekly_volume_mismatch, single_day_overload

    Strategy:
        - Identify the longest session and the shortest support session.
        - Transfer a small amount from the longest to the shortest.
        - Repeat until balanced or no further transfer is practical.
    """
    actions: list[AdjustmentAction] = []
    support = _find_support_sessions(week)

    if len(support) < 2:
        return actions

    preferred_types = _preferred_role_redistribution_types(goal_analysis)
    shortest = next(
        (
            workout
            for workout_type in preferred_types
            for workout in sorted(support, key=lambda w: w.planned_km)
            if workout.workout_type == workout_type
        ),
        None,
    )
    longest = max(support, key=lambda w: w.planned_km)

    if shortest is None or longest is shortest:
        return actions

    if goal_analysis.performance_focus and not _can_create_secondary_large_aerobic(week, profile, goal_analysis):
        if shortest.workout_type == _WORKOUT_AEROBIC:
            fallback = next(
                (
                    workout
                    for workout in sorted(support, key=lambda w: w.planned_km)
                    if workout.workout_type in {_WORKOUT_EASY, _WORKOUT_RECOVERY}
                ),
                None,
            )
            if fallback is not None:
                shortest = fallback

    # Only rebalance if the gap is significant (> 3 km).
    gap = longest.planned_km - shortest.planned_km
    if gap <= 3.0:
        return actions

    transfer = min(_VOLUME_TRANSFER_STEP, gap / 2.0)
    old_long_km = longest.planned_km
    old_short_km = shortest.planned_km

    _smooth_adjustment(week, longest, old_long_km, old_long_km - transfer)
    _smooth_adjustment(week, shortest, old_short_km, old_short_km + transfer)

    actions.append(
        AdjustmentAction(
            week_number=week.week_number,
            action_type="rebalance_weekly_volume",
            description=(
                f"Rebalanced: {longest.workout_type} ({longest.day}) "
                f"{old_long_km} → {longest.planned_km} km, "
                f"{shortest.workout_type} ({shortest.day}) "
                f"{old_short_km} → {shortest.planned_km} km"
            ),
        )
    )

    return actions


def _rebalance_support_roles(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """Repair oversized easy runs by shifting support volume back into role-aligned sessions."""
    actions: list[AdjustmentAction] = []
    if not goal_analysis.performance_focus:
        return actions

    lsd = next((workout for workout in week.workouts if workout.workout_type == _WORKOUT_LSD), None)
    if lsd is None:
        return actions

    easy_runs = [workout for workout in week.workouts if workout.workout_type == _WORKOUT_EASY]
    if not easy_runs:
        return actions

    easy_cap = min(lsd.planned_km * 0.85, _total_weekly_km(week) * 0.22)
    for easy_run in easy_runs:
        if easy_run.planned_km <= easy_cap:
            continue
        old_km = easy_run.planned_km
        reduced_km = easy_cap
        removed_km = round(old_km - reduced_km, 1)
        if removed_km <= 0:
            continue
        _smooth_adjustment(week, easy_run, old_km, reduced_km)
        actions.append(
            AdjustmentAction(
                week_number=week.week_number,
                action_type="rebalance_support_roles",
                description=(
                    f"Reduced oversized easy_run on {easy_run.day} from {old_km} km to "
                    f"{easy_run.planned_km} km to restore the intended support-role hierarchy."
                ),
            )
        )
        redistributed_actions, unresolved_drift = _redistribute_role_volume(
            week=week,
            amount_km=removed_km,
            source_workout=easy_run,
            goal_analysis=goal_analysis,
            profile=profile,
            action_type="rebalance_support_roles",
            action_phrase="Redistributed support volume",
        )
        actions.extend(redistributed_actions)
        if unresolved_drift > 1.0:
            actions.extend(
                _redistribute_volume(
                    week,
                    unresolved_drift,
                    easy_run,
                    preferred_types=_preferred_role_redistribution_types(goal_analysis),
                )
            )

    _ = issue
    _ = rules
    return actions


def _smooth_progression(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """Increase undersized quality sessions using role-aware source order."""
    actions: list[AdjustmentAction] = []
    target = next(
        (
            workout
            for workout in week.workouts
            if workout.workout_type in {_WORKOUT_TEMPO, _WORKOUT_INTERVAL, _WORKOUT_PROGRESSION}
        ),
        None,
    )
    if target is None:
        return actions

    support_sessions = [workout for workout in week.workouts if workout.workout_type in _SUPPORT_AEROBIC_WORKOUTS]
    if not support_sessions:
        return actions
    support_reference = sum(workout.planned_km for workout in support_sessions) / len(support_sessions)
    ratio = 0.6 if target.workout_type == _WORKOUT_INTERVAL else 0.8
    target_km = round(support_reference * ratio, 1)
    if target.planned_km >= target_km:
        return actions

    source_order = [
        workout_type
        for workout_type in [_WORKOUT_EASY, _WORKOUT_AEROBIC, _WORKOUT_LSD, _WORKOUT_RECOVERY]
        if workout_type in _preferred_role_redistribution_types(goal_analysis) + [_WORKOUT_RECOVERY]
    ]
    remaining = round(target_km - target.planned_km, 1)
    moved = 0.0
    for workout_type in source_order:
        for source in week.workouts:
            if remaining <= 0:
                break
            if source.workout_type != workout_type or source is target:
                continue
            available = round(max(0.0, source.planned_km - _MIN_REMAINING_SESSION_KM), 1)
            if available <= 0:
                continue
            take = min(available, remaining)
            _smooth_adjustment(week, source, source.planned_km, source.planned_km - take)
            _smooth_adjustment(week, target, target.planned_km, target.planned_km + take)
            moved += take
            remaining = round(remaining - take, 1)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type="smooth_progression",
                    description=(
                        f"Increased {target.workout_type} on {target.day} by {take:.1f} km "
                        f"to keep the quality session structurally meaningful"
                    ),
                )
            )
        if remaining <= 0:
            break

    _ = issue
    _ = profile
    _ = rules
    return actions if moved > 0 else []


def _reduce_tempo_role_violation(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """Reduce tempo slightly so it keeps quality identity.

    Tempo should not become a medium-long support session. This repair stays
    conservative: a small trim plus role-aware redistribution is enough.
    """
    actions: list[AdjustmentAction] = []
    if not goal_analysis.performance_focus or _total_weekly_km(week) <= 0:
        return actions

    lsd = next((workout for workout in week.workouts if workout.workout_type == _WORKOUT_LSD), None)
    tempo = next((workout for workout in week.workouts if workout.workout_type == _WORKOUT_TEMPO), None)
    if lsd is None or tempo is None:
        return actions

    tempo_cap = min(lsd.planned_km * 0.80, _total_weekly_km(week) * 0.20)
    if tempo.planned_km <= tempo_cap:
        return actions

    reduce_km = min(1.0, max(0.5, round(tempo.planned_km - tempo_cap, 1)))
    reduce_km = min(reduce_km, max(0.0, tempo.planned_km - _MIN_REMAINING_SESSION_KM))
    if reduce_km <= 0:
        return actions

    old_km = tempo.planned_km
    _smooth_adjustment(week, tempo, old_km, old_km - reduce_km)
    actions.append(
        AdjustmentAction(
            week_number=week.week_number,
            action_type="reduce_tempo_role_violation",
            description=(
                f"Reduced tempo_run on {tempo.day} from {old_km} km to {tempo.planned_km} km "
                "so the session keeps a clearer quality identity."
            ),
        )
    )

    redistributed_actions, _ = _redistribute_role_volume(
        week=week,
        amount_km=reduce_km,
        source_workout=tempo,
        goal_analysis=goal_analysis,
        profile=profile,
        action_type="reduce_tempo_role_violation",
        action_phrase="Redistributed trimmed tempo volume",
    )
    actions.extend(redistributed_actions)

    _ = issue
    _ = rules
    return actions


def _separate_workout_identity(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """Nudge easy and tempo sessions apart without distorting weekly structure."""
    actions: list[AdjustmentAction] = []
    if not goal_analysis.performance_focus:
        return actions

    easy = next((workout for workout in week.workouts if workout.workout_type == _WORKOUT_EASY), None)
    tempo = next((workout for workout in week.workouts if workout.workout_type == _WORKOUT_TEMPO), None)
    if easy is None or tempo is None:
        return actions
    if abs(easy.planned_km - tempo.planned_km) > 0.3:
        return actions

    move_km = min(0.3, max(0.0, easy.planned_km - _MIN_REMAINING_SESSION_KM))
    if move_km <= 0:
        return actions

    old_km = easy.planned_km
    _smooth_adjustment(week, easy, old_km, old_km - move_km)
    actions.append(
        AdjustmentAction(
            week_number=week.week_number,
            action_type="separate_workout_identity",
            description=(
                f"Reduced easy_run on {easy.day} from {old_km} km to {easy.planned_km} km "
                "to keep it more distinct from the tempo session."
            ),
        )
    )
    redistributed_actions, _ = _redistribute_role_volume(
        week=week,
        amount_km=move_km,
        source_workout=easy,
        goal_analysis=goal_analysis,
        profile=profile,
        action_type="separate_workout_identity",
        action_phrase="Redistributed identity-separation volume",
    )
    actions.extend(redistributed_actions)

    _ = issue
    _ = rules
    return actions


def _replace_forbidden_workout(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """5E — Replace a forbidden or high-risk workout with a safe alternative.

    Triggered by: replace_forbidden_workout adjustment_hint

    Issue-aware: uses issue.code to determine which workouts to replace.
      - high_risk_intensity_violation → replaces interval_run, sprint
      - intensity_policy_violation → replaces all quality types
      - fallback → uses rules.forbidden_workouts
    """
    actions: list[AdjustmentAction] = []

    # Determine which workout types to target based on the issue code.
    if issue.code == "high_risk_intensity_violation":
        target_types = {_WORKOUT_INTERVAL, _WORKOUT_SPRINT}
    elif issue.code == "intensity_policy_violation":
        target_types = set(_QUALITY_WORKOUTS)
    else:
        target_types = set(rules.forbidden_workouts)

    total_removed = 0.0
    converted: list[DraftWorkout] = []

    for workout in week.workouts:
        if workout.workout_type not in target_types:
            continue

        replacement_type = _FORBIDDEN_REPLACEMENTS.get(
            workout.workout_type, _WORKOUT_AEROBIC
        )
        old_type = workout.workout_type
        old_km = workout.planned_km

        workout.workout_type = replacement_type
        workout.intensity = _INTENSITY_MAP.get(replacement_type, "low")

        # Reduce distance to match lower intensity.
        _smooth_adjustment(week, workout, old_km, max(old_km - 2.0, 2.0))
        removed = round(old_km - workout.planned_km, 1)
        if removed > 0:
            total_removed += removed
        converted.append(workout)

        actions.append(
            AdjustmentAction(
                week_number=week.week_number,
                action_type="replace_forbidden_workout",
                description=(
                    f"Reduced high-intensity density by replacing {old_type} "
                    f"on {workout.day} with {replacement_type} "
                    f"({old_km} km → {workout.planned_km} km)"
                ),
            )
        )

    # Redistribute removed distance to support sessions (excluding
    # the just-converted workouts) to preserve weekly volume.
    if total_removed > 0:
        converted_ids = {id(w) for w in converted}

        targets = [
            w
            for w in week.workouts
            if id(w) not in converted_ids
            and w.workout_type in _SUPPORT_AEROBIC_WORKOUTS
        ]
        remaining = total_removed
        for target in targets:
            if remaining <= 0:
                break
            transfer = min(_VOLUME_TRANSFER_STEP, remaining)
            old_target_km = target.planned_km
            _smooth_adjustment(week, target, old_target_km, old_target_km + transfer)
            remaining = round(remaining - transfer, 1)
            actions.append(
                AdjustmentAction(
                    week_number=week.week_number,
                    action_type="replace_forbidden_workout",
                    description=(
                        f"Redistributed freed volume into {target.workout_type} "
                        f"on {target.day} (+{transfer} km)"
                    ),
                )
            )

    _ = goal_analysis
    return actions


def _reduce_completion_overdistance(
    week: DraftWeek,
    issue: PlanIssue,
    profile: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    rules: StrategyRules,
) -> list[AdjustmentAction]:
    """Reduce completion-goal sessions that exceed the goal-distance cap."""
    actions: list[AdjustmentAction] = []
    goal_distance_km = goal_analysis.event_distance_km
    if goal_analysis.goal_family != "completion" or goal_distance_km is None:
        return actions

    for workout in week.workouts:
        if workout.planned_km <= goal_distance_km:
            continue
        old_km = workout.planned_km
        workout.planned_km = round(goal_distance_km, 1)
        removed_km = round(old_km - workout.planned_km, 1)
        actions.append(
            AdjustmentAction(
                week_number=week.week_number,
                action_type="reduce_completion_overdistance",
                description=(
                    f"Reduced {workout.workout_type} on {workout.day} "
                    f"from {old_km} km to {workout.planned_km} km "
                    f"to respect the completion-goal distance cap"
                ),
            )
        )
        if removed_km > 0:
            actions.extend(
                _redistribute_volume_under_completion_cap(
                    week=week,
                    amount_km=removed_km,
                    source_workout=workout,
                    goal_distance_km=goal_distance_km,
                )
            )

    _ = issue
    _ = profile
    _ = rules
    return actions


# ============================================================================
# ADJUSTMENT DISPATCH TABLE
# ============================================================================
# Maps adjustment_hint values to their handler functions.
# Ordering reflects priority: safety first, then quality, then volume.
# ---------------------------------------------------------------------------

# Dispatch table keyed by adjustment_hint values (emitted by PlanReviewer).
# PlanReviewer decides WHAT category of repair is needed via adjustment_hint;
# PlanAdjuster follows that hint as the authoritative repair instruction.
_HINT_HANDLERS: list[
    tuple[
        set[str],
        callable,  # type: ignore[valid-type]
    ]
] = [
    # Priority 1 — Forbidden / high-risk (safety critical).
    ({"replace_forbidden_workout"}, _replace_forbidden_workout),
    ({"reduce_completion_overdistance"}, _reduce_completion_overdistance),
    # Priority 2 — Quality overflow.
    ({"remove_quality_session"}, _remove_quality_session),
    ({"smooth_progression"}, _smooth_progression),
    ({"reduce_tempo_role_violation"}, _reduce_tempo_role_violation),
    ({"separate_workout_identity"}, _separate_workout_identity),
    # Priority 3 — LSD overload.
    ({"reduce_lsd"}, _reduce_lsd),
    # Priority 4 — Support imbalance.
    ({"increase_support_aerobic"}, _increase_support_aerobic),
    ({"rebalance_support_roles"}, _rebalance_support_roles),
    # Priority 5 — Weekly volume rebalance.
    ({"rebalance_weekly_volume"}, _rebalance_weekly_volume),
]


# ============================================================================
# MAIN ADJUSTMENT FUNCTION
# ============================================================================


def adjust_draft_plan(
    draft_plan: DraftPlan,
    review_result: PlanReviewResult,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    selection: StrategySelection,
    rules: StrategyRules,
) -> AdjustedPlanResult:
    """Apply targeted structural repairs to a DraftPlan based on review issues.

    This is the main entry point for the PlanAdjuster.  It implements an
    iterative repair loop:

        review → adjust → review → adjust → ...

    The loop runs up to MAX_ADJUSTMENT_PASSES times, stopping early if
    all issues are resolved.

    Re-review uses the real validation pipeline (validate_workout_structure
    and review_draft_plan) rather than lightweight inline checks, so
    structural issues that the adjuster cannot fix are correctly reported
    as unresolved.

    Oscillation protection prevents the same issue from being re-adjusted
    indefinitely: if an (issue.code, week_number) pair persists unchanged
    across two consecutive passes, it is marked unresolved and skipped.

    Parameters
    ----------
    draft_plan:
        The plan to repair.  Modified in-place and also returned in the
        result for convenience.
    review_result:
        Output from PlanReviewer describing what is wrong.
    profile_analysis:
        Runner profile (level, risk, limits).
    goal_analysis:
        Goal analysis (needed for full re-review).
    selection:
        Strategy selection (needed for full re-review).
    rules:
        Strategy constraints (forbidden workouts, quality limits, etc.).

    Returns
    -------
    AdjustedPlanResult
        Contains the (possibly modified) plan, a log of all actions taken,
        and any issues that remain unresolved after all passes.
    """

    # Lazy imports to avoid circular dependency.
    from .workout_structure import validate_workout_structure
    from .plan_reviewer import review_draft_plan

    all_actions: list[AdjustmentAction] = []
    current_issues: list[PlanIssue] = list(review_result.issues)
    unresolved: list[PlanIssue] = []
    executed_action_keys: set[tuple[int, str]] = set()

    # Oscillation tracking: maps (issue.code, week_number) to the pass
    # number when it was first observed unchanged.  If the same key
    # appears again after being tracked, we stop adjusting it.
    _seen_unchanged: dict[tuple[str, int | None], int] = {}

    for pass_num in range(1, MAX_ADJUSTMENT_PASSES + 1):
        # Filter to actionable issues (those with an adjustment_hint).
        actionable = [i for i in current_issues if i.adjustment_hint]
        non_actionable = [i for i in current_issues if not i.adjustment_hint]

        if not actionable:
            # No repairable issues remain.
            unresolved = _blocking_unresolved_issues(current_issues)
            break

        # Oscillation filter: skip issues that have been seen unchanged
        # in a previous pass.
        stalled_keys = {
            key for key, first_pass in _seen_unchanged.items()
            if pass_num - first_pass >= 2
        }
        actionable_filtered: list[PlanIssue] = []
        for issue in actionable:
            key = (issue.code, issue.week_number)
            if key in stalled_keys:
                # This issue has been unchanged for 2+ passes — stop trying.
                non_actionable.append(issue)
            else:
                actionable_filtered.append(issue)
        actionable = actionable_filtered

        if not actionable:
            unresolved = _blocking_unresolved_issues(non_actionable)
            break

        pass_actions: list[AdjustmentAction] = []

        # Apply adjustments in priority order.
        for hint_set, handler in _HINT_HANDLERS:
            for issue in actionable:
                if issue.adjustment_hint in hint_set:
                    # Determine which week(s) to adjust.
                    target_weeks = _resolve_target_weeks(
                        draft_plan, issue
                    )
                    for week in target_weeks:
                        if issue.adjustment_hint is not None:
                            action_key = (week.week_number, issue.adjustment_hint)
                            if action_key in executed_action_keys:
                                continue
                        actions = handler(
                            week,
                            issue,
                            profile_analysis,
                            goal_analysis,
                            rules,
                        )
                        collapsed_actions = _collapse_actions_by_type(actions)
                        if collapsed_actions and issue.adjustment_hint is not None:
                            executed_action_keys.add((week.week_number, issue.adjustment_hint))
                        pass_actions.extend(collapsed_actions)

        all_actions.extend(pass_actions)

        if not pass_actions:
            # No adjustments were made — we cannot make further progress.
            unresolved = _blocking_unresolved_issues(current_issues)
            break

        # Full re-review using the real validation pipeline.
        structure_result = validate_workout_structure(
            draft_plan, profile_analysis, goal_analysis, rules
        )
        new_review = review_draft_plan(
            draft_plan, profile_analysis, goal_analysis,
            selection, rules, structure_result,
        )
        current_issues = new_review.issues

        # Update oscillation tracking: record any issue keys that
        # survived this pass unchanged.
        new_keys = {(i.code, i.week_number) for i in current_issues}
        for key in new_keys:
            if key not in _seen_unchanged:
                _seen_unchanged[key] = pass_num

        if not current_issues:
            # All clear.
            unresolved = []
            break
    else:
        # Max passes exhausted — remaining issues are unresolved.
        unresolved = _blocking_unresolved_issues(current_issues)

    return AdjustedPlanResult(
        adjusted_plan=draft_plan,
        actions=all_actions,
        unresolved_issues=unresolved,
    )


def _resolve_target_weeks(
    plan: DraftPlan, issue: PlanIssue
) -> list[DraftWeek]:
    """Determine which week(s) an issue applies to.

    If the issue specifies a week_number, target that week.
    Otherwise, target all weeks (global issue).
    """
    if issue.week_number is not None:
        week = _get_week(plan, issue.week_number)
        return [week] if week is not None else []
    return list(plan.weeks)
