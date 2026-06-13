from __future__ import annotations

"""Final high-level review layer for draft training plans.

This module sits after draft generation and structural validation.
It does not generate workouts, does not modify plans, and does not perform
adjustment logic. Instead, it evaluates whether a draft plan is stable enough
to proceed into adjustment, preview, export, or future formal plan generation.

The review remains deterministic, explainable, and rule-based so future
extensions such as fatigue scoring, recovery scoring, ACWR, adaptive planning,
wearable integration, weather-aware review, and terrain stress analysis can
build on the same gate.

Not all review findings are equally important. Hard safety findings protect
the runner and should strongly affect readiness. Structural findings improve
quality and should trigger repair, but they should not be treated as absolute
show-stoppers. Coaching preferences are intentionally flexible so the system
can tolerate reasonable trade-offs instead of over-correcting every draft.
"""

from dataclasses import dataclass, field

from .constraint_levels import ConstraintCategory
from .constraint_levels import get_constraint_category
from .constraint_levels import get_default_severity_for_category
from .draft_plan_builder import DraftPlan, DraftWeek
from .goal_analyzer import GoalAnalysis
from .profile_analyzer import ProfileAnalysis
from .strategy_rules import StrategyRules
from .strategy_selector import StrategySelection
from .workout_structure import StructureValidationResult

__all__ = [
    "PlanIssue",
    "PlanReviewResult",
    "review_draft_plan",
]

QUALITY_TYPES = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
}

SEVERITY_ORDER = {
    "info": 0,
    "warning": 1,
    "critical": 2,
}

HIGH_RISK_FORBIDDEN_TYPES = {
    "interval_run",
    "sprint",
}

LOW_INTENSITY_ONLY_FORBIDDEN_TYPES = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
}

DELOAD_NOTE_MARKER = "This is a deload week:"
NORMAL_VOLUME_WARNING_RATIO = 0.05
NORMAL_VOLUME_CRITICAL_RATIO = 0.10
DELOAD_VOLUME_WARNING_RATIO = 0.10
DELOAD_VOLUME_CRITICAL_RATIO = 0.18
WARNING_SCORE_THRESHOLD = 7


@dataclass
class PlanIssue:
    """Normalized review issue with shared category/severity semantics."""

    category: str
    severity: str | None
    week_number: int | None
    code: str
    message: str
    suggestion: str
    adjustment_hint: str | None = None

    def __post_init__(self) -> None:
        if self.severity is None:
            self.severity = get_default_severity_for_category(self.category)


@dataclass
class PlanReviewResult:
    passed: bool
    issues: list[PlanIssue]
    review_score: float
    adjustment_action_count: int = 0
    notes: list[str] = field(default_factory=list)


def review_draft_plan(
    draft_plan: DraftPlan,
    profile_analysis: ProfileAnalysis,
    goal_analysis: GoalAnalysis,
    selection: StrategySelection,
    rules: StrategyRules,
    structure_result: StructureValidationResult,
    adjustment_action_count: int = 0,
) -> PlanReviewResult:
    """Review overall draft-plan safety, consistency, and rule compliance.

    The reviewer stays intentionally separate from plan adjustment. It provides
    a stable final gate after structural validation so downstream systems can
    consume a cleaner, more coach-like assessment.
    """

    issues: list[PlanIssue] = []
    notes: list[str] = []

    _validate_empty_weeks(draft_plan, issues)
    _validate_weekly_volume_consistency(draft_plan, issues)
    _validate_forbidden_workouts(draft_plan, rules, issues)
    _validate_quality_session_limits(draft_plan, rules, issues)
    _validate_high_risk_intensity(draft_plan, profile_analysis, issues)
    _validate_intensity_policy(draft_plan, selection, issues)
    _merge_structure_issues(structure_result, issues)
    issues = _deduplicate_issues(issues)

    if not any(issue.code == "empty_week" for issue in issues):
        notes.append("Each training week contains enough planned sessions to preserve continuity.")
    if not any(issue.code == "weekly_volume_mismatch" for issue in issues):
        notes.append("The plan maintains reasonably stable weekly training volume.")
    if not any(issue.code == "forbidden_workout_detected" for issue in issues):
        notes.append("Workout selection stays aligned with the chosen strategy constraints.")
    if not any(issue.code == "quality_session_limit_exceeded" for issue in issues):
        notes.append("High-intensity density remains within the selected strategy constraints.")
    if profile_analysis.risk_level == "high":
        if not any(issue.code == "high_risk_intensity_violation" for issue in issues):
            notes.append("The draft respects the extra safety guardrails required for a high-risk runner.")
    else:
        notes.append("Risk handling matches the current athlete profile without unnecessary restriction.")
    if selection.intensity_policy == "low_intensity_only":
        if not any(issue.code == "intensity_policy_violation" for issue in issues):
            notes.append("The low-intensity policy is preserved across the draft.")
    else:
        notes.append(f"The draft follows the {selection.intensity_policy} intensity policy.")

    if structure_result.passed:
        notes.append("The draft maintains acceptable structural balance across training weeks.")
    else:
        notes.append("Structural inconsistencies still need cleanup before the plan is ready.")

    has_hard_safety_issue = any(
        issue.category == ConstraintCategory.HARD_SAFETY.value
        and issue.severity in {"critical", "warning"}
        for issue in issues
    )
    total_warning_score = sum(
        _issue_impact_score(issue)
        for issue in issues
        if issue.severity == "warning"
    )
    passed = not has_hard_safety_issue
    review_score = _calculate_review_score(
        issues,
        structure_result,
        adjustment_action_count=adjustment_action_count,
    )

    if passed:
        notes.append("The draft is stable enough to move forward into preview or downstream adjustment.")
    else:
        notes.append("The draft should be adjusted before preview so the coaching signal stays clean.")

    # Goal analysis is intentionally accepted as input even when no current
    # rule uses it directly so future high-level review checks can extend here
    # without changing the public interface.
    _ = goal_analysis

    return PlanReviewResult(
        passed=passed,
        issues=issues,
        review_score=review_score,
        adjustment_action_count=adjustment_action_count,
        notes=notes,
    )


def _validate_empty_weeks(draft_plan: DraftPlan, issues: list[PlanIssue]) -> None:
    for week in draft_plan.weeks:
        if week.workouts:
            continue
        issues.append(
            PlanIssue(
                category=ConstraintCategory.HARD_SAFETY.value,
                severity="critical",
                week_number=week.week_number,
                code="empty_week",
                message="Week contains zero workouts.",
                suggestion="Rebuild or repair the draft because an empty week indicates planner failure or corruption.",
                adjustment_hint="rebuild_week",
            )
        )


def _validate_weekly_volume_consistency(
    draft_plan: DraftPlan,
    issues: list[PlanIssue],
) -> None:
    for week in draft_plan.weeks:
        target = float(week.target_weekly_km)
        actual = sum(workout.planned_km for workout in week.workouts)
        if target <= 0:
            continue
        is_deload_week = _is_deload_week(week)
        difference_ratio = abs(actual - target) / target
        warning_ratio = DELOAD_VOLUME_WARNING_RATIO if is_deload_week else NORMAL_VOLUME_WARNING_RATIO
        critical_ratio = DELOAD_VOLUME_CRITICAL_RATIO if is_deload_week else NORMAL_VOLUME_CRITICAL_RATIO
        if difference_ratio <= warning_ratio:
            continue
        severity = "critical" if difference_ratio > critical_ratio else "warning"
        issues.append(
            PlanIssue(
                category=get_constraint_category("weekly_volume_mismatch"),
                severity=severity,
                week_number=week.week_number,
                code="weekly_volume_mismatch",
                message=(
                    "Actual planned volume differs significantly from target weekly volume. "
                    f"Target {target:.1f} km vs actual {actual:.1f} km."
                ),
                suggestion="Rebalance weekly distances so actual planned volume aligns more closely with the target.",
                adjustment_hint="rebalance_weekly_volume",
            )
        )


def _validate_forbidden_workouts(
    draft_plan: DraftPlan,
    rules: StrategyRules,
    issues: list[PlanIssue],
) -> None:
    forbidden = set(rules.forbidden_workouts)
    if not forbidden:
        return
    for week in draft_plan.weeks:
        for workout in week.workouts:
            if workout.workout_type not in forbidden:
                continue
            issues.append(
                PlanIssue(
                    category=ConstraintCategory.HARD_SAFETY.value,
                    severity="critical",
                    week_number=week.week_number,
                    code="forbidden_workout_detected",
                    message=(
                        f"Forbidden workout detected: {workout.workout_type} appears in week {week.week_number}."
                    ),
                    suggestion="Replace the forbidden workout with a type allowed by the selected strategy rules.",
                    adjustment_hint="replace_forbidden_workout",
                )
            )


def _validate_quality_session_limits(
    draft_plan: DraftPlan,
    rules: StrategyRules,
    issues: list[PlanIssue],
) -> None:
    for week in draft_plan.weeks:
        max_quality_sessions = rules.max_quality_sessions_per_week
        if _is_deload_week(week):
            max_quality_sessions = max(1, rules.max_quality_sessions_per_week - 1)
        quality_count = sum(
            1 for workout in week.workouts if workout.workout_type in QUALITY_TYPES
        )
        if quality_count <= max_quality_sessions:
            continue
        excess = quality_count - max_quality_sessions
        severity = "critical" if excess > 1 else "warning"
        issues.append(
            PlanIssue(
                category=get_constraint_category("quality_session_limit_exceeded"),
                severity=severity,
                week_number=week.week_number,
                code="quality_session_limit_exceeded",
                message=(
                    f"Week contains {quality_count} quality sessions, above the strategy limit "
                    f"of {max_quality_sessions}."
                ),
                suggestion="Reduce the number of quality sessions or convert one into an aerobic support run.",
                adjustment_hint="remove_quality_session",
            )
        )


def _validate_high_risk_intensity(
    draft_plan: DraftPlan,
    profile_analysis: ProfileAnalysis,
    issues: list[PlanIssue],
) -> None:
    if profile_analysis.risk_level != "high":
        return
    for week in draft_plan.weeks:
        for workout in week.workouts:
            if workout.workout_type not in HIGH_RISK_FORBIDDEN_TYPES:
                continue
            issues.append(
                PlanIssue(
                    category=ConstraintCategory.HARD_SAFETY.value,
                    severity="critical",
                    week_number=week.week_number,
                    code="high_risk_intensity_violation",
                    message=(
                        f"High-risk profile received disallowed intensity: {workout.workout_type}."
                    ),
                    suggestion="Replace interval and sprint work with lower-risk aerobic or recovery sessions.",
                    adjustment_hint="replace_forbidden_workout",
                )
            )


def _validate_intensity_policy(
    draft_plan: DraftPlan,
    selection: StrategySelection,
    issues: list[PlanIssue],
) -> None:
    if selection.intensity_policy != "low_intensity_only":
        return
    for week in draft_plan.weeks:
        for workout in week.workouts:
            if workout.workout_type not in LOW_INTENSITY_ONLY_FORBIDDEN_TYPES:
                continue
            issues.append(
                PlanIssue(
                    category=ConstraintCategory.HARD_SAFETY.value,
                    severity="critical",
                    week_number=week.week_number,
                    code="intensity_policy_violation",
                    message=(
                        f"Low-intensity-only policy was violated by {workout.workout_type}."
                    ),
                    suggestion="Replace the workout with an easy, recovery, run-walk, or other low-intensity option.",
                    adjustment_hint="replace_forbidden_workout",
                )
            )


def _merge_structure_issues(
    structure_result: StructureValidationResult,
    issues: list[PlanIssue],
) -> None:
    for issue in structure_result.issues:
        issues.append(
            PlanIssue(
                category=get_constraint_category(issue.code),
                severity=issue.severity,
                week_number=issue.week_number,
                code=issue.code,
                message=issue.message,
                suggestion=issue.suggestion,
                adjustment_hint=_infer_adjustment_hint(issue.code),
            )
        )


def _deduplicate_issues(issues: list[PlanIssue]) -> list[PlanIssue]:
    """Deduplicate overlapping findings while keeping the strongest signal.

    The reviewer merges internal checks with structural-validator findings.
    Deduplication keeps review output readable now and leaves space for future
    semantic grouping across related issue families.
    """
    deduped: dict[tuple[int | None, str], PlanIssue] = {}
    for issue in issues:
        key = (issue.week_number, issue.code)
        existing = deduped.get(key)
        issue_severity = issue.severity or get_default_severity_for_category(issue.category)
        existing_severity = (
            existing.severity or get_default_severity_for_category(existing.category)
            if existing is not None
            else None
        )
        if existing is None or SEVERITY_ORDER.get(issue_severity, -1) > SEVERITY_ORDER.get(existing_severity or "info", -1):
            deduped[key] = issue
    return list(deduped.values())


def _issue_impact_score(issue: PlanIssue) -> int:
    """Weight findings by category before issue-specific detail.

    Hard safety findings should have the strongest effect. Structural findings
    should matter, but the system should tolerate unresolved warnings there.
    Coaching preferences should stay light-touch to avoid unnecessary repair
    loops and reviewer/adjuster conflict.
    """
    if issue.category == ConstraintCategory.HARD_SAFETY.value:
        return 5
    if issue.category == ConstraintCategory.COACHING_PREFERENCE.value:
        return 1

    major_codes = {
        "stacked_fatigue",
        "lsd_ratio_exceeded",
        "lsd_capacity_exceeded",
        "quality_session_limit_exceeded",
    }
    moderate_codes = {
        "weekly_volume_mismatch",
        "lsd_easy_imbalance",
        "missing_medium_aerobic_support",
        "single_day_overload",
        "tempo_role_violation",
    }
    if issue.code in major_codes:
        return 3
    if issue.code in moderate_codes:
        return 2
    return 1


def _calculate_review_score(
    issues: list[PlanIssue],
    structure_result: StructureValidationResult,
    adjustment_action_count: int = 0,
) -> float:
    """Produce a deterministic draft-quality score for future ranking/adaptation.

    Scores in the high 90s should represent excellent plans, while a perfect
    100 remains intentionally rare. Plans that need many repair actions may
    still be strong after adjustment, but they should not score the same as a
    plan that was structurally clean from the start.
    """
    score = 100.0
    has_structural_issue = any(
        issue.category == ConstraintCategory.STRUCTURAL.value
        for issue in issues
    )
    repeated_warning_penalty = max(
        0,
        sum(
            1
            for issue in issues
            if issue.severity == "warning"
            and issue.category != ConstraintCategory.COACHING_PREFERENCE.value
        ) - 2
    ) * 1.0
    for issue in issues:
        impact = _issue_impact_score(issue)
        if issue.severity == "critical":
            if issue.category == ConstraintCategory.HARD_SAFETY.value:
                score -= 18.0
            elif issue.category == ConstraintCategory.STRUCTURAL.value:
                score -= 10.0
            else:
                score -= 3.0
        elif issue.severity == "warning":
            if issue.category == ConstraintCategory.HARD_SAFETY.value:
                score -= 10.0
            elif impact == 1:
                score -= 1.0
            elif impact == 2:
                score -= 4.0
            else:
                score -= 6.0
        else:
            score -= 0.5 if issue.category == ConstraintCategory.COACHING_PREFERENCE.value else 1.0
    if not structure_result.passed:
        score -= 4.0
    if 1 <= adjustment_action_count <= 2:
        score -= 1.0
    elif 3 <= adjustment_action_count <= 6:
        score -= 2.0
    elif adjustment_action_count >= 7:
        score -= 4.0
    score -= repeated_warning_penalty
    if adjustment_action_count > 0 and score > 97.0:
        score = 97.0
    elif has_structural_issue and score > 98.0:
        score = 98.0
    elif issues and score > 99.0:
        score = 99.0
    return max(0.0, min(100.0, round(score, 1)))


def _infer_adjustment_hint(code: str) -> str | None:
    hint_map = {
        "weekly_volume_mismatch": "rebalance_weekly_volume",
        "forbidden_workout_detected": "replace_forbidden_workout",
        "quality_session_limit_exceeded": "remove_quality_session",
        "high_risk_intensity_violation": "replace_forbidden_workout",
        "intensity_policy_violation": "replace_forbidden_workout",
        "lsd_day_overload": "reduce_lsd",
        "lsd_ratio_exceeded": "reduce_lsd",
        "lsd_capacity_exceeded": "reduce_lsd",
        "lsd_easy_imbalance": "increase_support_aerobic",
        "easy_run_role_violation": "rebalance_support_roles",
        "tempo_role_violation": "reduce_tempo_role_violation",
        "missing_medium_aerobic_support": "increase_support_aerobic",
        "completion_overdistance": "reduce_completion_overdistance",
        "quality_too_small": "smooth_progression",
        "workout_identity_blur": "separate_workout_identity",
        "stacked_fatigue": "remove_quality_session",
        "single_day_overload": "rebalance_weekly_volume",
        "empty_week": "rebuild_week",
    }
    return hint_map.get(code)


def _is_deload_week(week: DraftWeek) -> bool:
    """Deload-aware review stays lightweight by reading builder-level week notes."""
    return any(note.startswith(DELOAD_NOTE_MARKER) for note in week.notes)
