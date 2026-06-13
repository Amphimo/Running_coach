from __future__ import annotations

"""User-facing preview summaries for V2 planning results.

The planning pipeline is intentionally detailed because it serves validators,
reviewers, adjusters, and development diagnostics. A preview layer has a
different job: translate that internal state into clear, coach-like language
for future UI cards and weekly overview screens.

This module is presentation-only. It does not generate, validate, adjust,
persist, export, call APIs, or call AI. It reads an existing
PlanningPipelineResult and returns a compact structure that future `app.py` or
frontend code can display directly.
"""

from dataclasses import dataclass, field

from .draft_plan_builder import DraftPlan, DraftWeek
from .periodization import BASE, BUILD, DELOAD, SPECIFIC, TAPER
from .planning_pipeline import PlanningPipelineResult

__all__ = [
    "PreviewTrainingWeek",
    "PreviewOverviewCard",
    "PreviewPlanSummary",
    "build_preview_summary",
]


QUALITY_TYPES = {
    "tempo_run",
    "interval_run",
    "sprint",
    "marathon_pace",
    "progression_run",
    "strides",
}

PREVIEW_READY = "READY"
PREVIEW_READY_WITH_CONFIRMATION = "READY_WITH_CONFIRMATION"
PREVIEW_NOT_READY = "NOT_READY"

WORKOUT_LABELS = {
    "easy_run": "Easy Run",
    "lsd": "Long Run",
    "tempo_run": "Tempo Session",
    "interval_run": "Interval Session",
    "aerobic_run": "Aerobic Support",
    "strides": "Strides",
    "recovery_run": "Recovery Run",
    "run_walk": "Run-Walk",
    "progression_run": "Progression Run",
    "marathon_pace": "Marathon-Pace Run",
    "sprint": "Sprint Session",
    "fartlek": "Fartlek",
    "cross_training": "Cross Training",
}


@dataclass
class PreviewTrainingWeek:
    week_number: int
    target_weekly_km: float
    longest_run_km: float
    quality_sessions: list[str]
    workout_types: list[str]
    summary: str


@dataclass
class PreviewOverviewCard:
    plan_style: str
    weekly_structure: str
    peak_weekly_km: float
    peak_long_run_km: float
    training_density: str
    coaching_focus: str


@dataclass
class PreviewPlanSummary:
    strategy_name: str
    goal_family: str
    performance_focus: bool

    feasible: bool
    risk_level: str

    preview_status: str
    overview: PreviewOverviewCard

    recommended_weeks: int
    estimated_peak_weekly_km: float
    estimated_peak_long_run_km: float

    final_review_score: float

    key_messages: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    weekly_previews: list[PreviewTrainingWeek] = field(default_factory=list)


def build_preview_summary(
    result: PlanningPipelineResult,
) -> PreviewPlanSummary:
    """Build a user-facing summary from an existing planning pipeline result.

    `preview_status` is clearer than exposing multiple booleans. A single
    status lets future UI distinguish a plan that is ready, ready but still
    needs user confirmation, or not ready because unresolved issues remain.
    The underlying structural and confirmation checks stay separate inside
    this function so the presentation state remains explainable.
    """

    unresolved_count = len(result.adjustment_result.unresolved_issues)
    structurally_ready = (
        result.final_review_result.passed
        and unresolved_count == 0
    )
    requires_confirmation = (
        not result.negotiation_summary.accepted
        or not result.feasibility_analysis.feasible
        or result.feasibility_analysis.risk_level == "high"
    )
    preview_status = _resolve_preview_status(
        structurally_ready=structurally_ready,
        requires_confirmation=requires_confirmation,
    )

    final_plan = result.adjustment_result.adjusted_plan

    return PreviewPlanSummary(
        strategy_name=result.strategy_selection.strategy_name,
        goal_family=result.goal_analysis.goal_family,
        performance_focus=result.goal_analysis.performance_focus,
        feasible=result.feasibility_analysis.feasible,
        risk_level=result.feasibility_analysis.risk_level,
        preview_status=preview_status,
        overview=_build_overview_card(result, final_plan),
        recommended_weeks=result.feasibility_analysis.recommended_weeks or len(final_plan.weeks),
        estimated_peak_weekly_km=result.feasibility_analysis.estimated_peak_weekly_km,
        estimated_peak_long_run_km=result.feasibility_analysis.estimated_peak_long_run_km,
        final_review_score=result.final_review_result.review_score,
        key_messages=_build_key_messages(
            result=result,
            preview_status=preview_status,
        ),
        warnings=_build_warnings(
            result=result,
            preview_status=preview_status,
        ),
        weekly_previews=_build_weekly_previews(final_plan),
    )


def _resolve_preview_status(
    *,
    structurally_ready: bool,
    requires_confirmation: bool,
) -> str:
    if not structurally_ready:
        return PREVIEW_NOT_READY
    if requires_confirmation:
        return PREVIEW_READY_WITH_CONFIRMATION
    return PREVIEW_READY


def _build_overview_card(
    result: PlanningPipelineResult,
    final_plan: DraftPlan,
) -> PreviewOverviewCard:
    """Build the first-glance summary future UI can show before warnings.

    Overview cards matter because users need a quick answer to what kind of
    plan this is, how demanding it is, and what the coaching emphasis will be
    before they inspect week-level detail.
    """

    peak_weekly_km = max(
        (week.target_weekly_km for week in final_plan.weeks),
        default=result.feasibility_analysis.estimated_peak_weekly_km,
    )
    peak_long_run_km = max(
        (
            max((workout.planned_km for workout in week.workouts), default=0.0)
            for week in final_plan.weeks
        ),
        default=result.feasibility_analysis.estimated_peak_long_run_km,
    )

    return PreviewOverviewCard(
        plan_style=_build_plan_style(result),
        weekly_structure=_build_weekly_structure(final_plan),
        peak_weekly_km=round(peak_weekly_km, 1),
        peak_long_run_km=round(peak_long_run_km, 1),
        training_density=_training_density_label(peak_weekly_km),
        coaching_focus=_coaching_focus(result),
    )


def _build_plan_style(result: PlanningPipelineResult) -> str:
    distance_label = _distance_label(result.goal_analysis.event_distance_km)
    if result.goal_analysis.performance_focus:
        return f"Balanced {distance_label} Performance Build"
    if result.goal_analysis.goal_family == "completion":
        return f"Conservative {distance_label} Completion Build"
    return f"Balanced {distance_label} Training Build"


def _build_weekly_structure(plan: DraftPlan) -> str:
    if not plan.weeks:
        return "No weekly structure available yet"

    days = max(len(week.workouts) for week in plan.weeks)
    workout_types = {
        workout.workout_type
        for week in plan.weeks
        for workout in week.workouts
    }
    quality_count = max(
        sum(1 for workout in week.workouts if workout.workout_type in QUALITY_TYPES)
        for week in plan.weeks
    )

    if quality_count >= 2 and "lsd" in workout_types and "aerobic_run" in workout_types:
        return f"{quality_count} quality sessions, 1 long run, and aerobic support work"
    if "lsd" in workout_types:
        return f"{days} running days with gradual endurance progression"
    return f"{days} running days with controlled aerobic progression"


def _training_density_label(peak_weekly_km: float) -> str:
    if peak_weekly_km < 25:
        return "Low"
    if peak_weekly_km < 45:
        return "Moderate"
    if peak_weekly_km < 65:
        return "Moderate to High"
    return "High"


def _coaching_focus(result: PlanningPipelineResult) -> str:
    if result.goal_analysis.performance_focus:
        return "Race-specific fitness and aerobic development"
    if result.goal_analysis.goal_family == "completion":
        return "Consistency and endurance development"
    return "Sustainable progression and aerobic consistency"


def _distance_label(distance_km: float | None) -> str:
    if distance_km is None:
        return "General"
    if abs(distance_km - 5.0) <= 0.2:
        return "5K"
    if abs(distance_km - 10.0) <= 0.5:
        return "10K"
    if abs(distance_km - 21.1) <= 1.0:
        return "Half Marathon"
    if abs(distance_km - 42.2) <= 1.0:
        return "Marathon"
    return f"{distance_km:g}K"


def _build_key_messages(
    *,
    result: PlanningPipelineResult,
    preview_status: str,
) -> list[str]:
    messages: list[str] = []

    if result.goal_analysis.performance_focus:
        messages.append(
            "This plan includes structured quality sessions to improve race performance while maintaining aerobic development."
        )
    elif result.goal_analysis.goal_family == "completion":
        messages.append(
            "This plan focuses on gradually building consistency and endurance for your target distance."
        )
    else:
        messages.append(
            "This plan balances weekly consistency, endurance support, and manageable progression."
        )

    if preview_status == PREVIEW_READY:
        messages.append("The generated draft is structurally ready for use.")
    elif preview_status == PREVIEW_READY_WITH_CONFIRMATION:
        messages.append(
            "The generated draft is structurally consistent, but goal confirmation is recommended before use."
        )
    else:
        messages.append("The generated draft still contains issues that should be reviewed before use.")

    if result.strategy_selection.strategy_name:
        messages.append(
            f"The selected training approach is {_strategy_label(result.strategy_selection.strategy_name)}."
        )

    return _dedupe_preserve_order(messages)


def _build_warnings(
    *,
    result: PlanningPipelineResult,
    preview_status: str,
) -> list[str]:
    warnings: list[str] = []

    if not result.feasibility_analysis.feasible:
        warnings.append("Your requested goal may require more time than the current timeline allows.")

    if result.feasibility_analysis.risk_level == "high":
        warnings.append(
            "The system detected elevated progression risk. Consider extending the timeline or reducing intensity."
        )

    if not result.negotiation_summary.accepted:
        warnings.append(
            "Your requested goal may require higher training volume than currently recommended."
        )

    warnings.extend(_coachify_warning_text(result.feasibility_analysis.warnings))
    warnings.extend(_coachify_warning_text(result.negotiation_summary.warnings))

    for issue in result.adjustment_result.unresolved_issues:
        if issue.severity == "info":
            continue
        week_text = f" in week {issue.week_number}" if issue.week_number is not None else ""
        warnings.append(f"{issue.message}{week_text}")

    if preview_status == PREVIEW_READY_WITH_CONFIRMATION:
        warnings.append("Additional user confirmation is recommended before starting this plan.")

    return _dedupe_preserve_order(warnings)


def _build_weekly_previews(plan: DraftPlan) -> list[PreviewTrainingWeek]:
    return [
        _build_week_preview(
            week=week,
            week_index=idx,
            total_weeks=len(plan.weeks),
            previous_week=plan.weeks[idx - 1] if idx > 0 else None,
        )
        for idx, week in enumerate(plan.weeks)
    ]


def _build_week_preview(
    *,
    week: DraftWeek,
    week_index: int,
    total_weeks: int,
    previous_week: DraftWeek | None,
) -> PreviewTrainingWeek:
    longest_run_km = max((workout.planned_km for workout in week.workouts), default=0.0)
    quality_sessions = [
        _label_workout(workout.workout_type)
        for workout in week.workouts
        if workout.workout_type in QUALITY_TYPES
    ]
    workout_types = _dedupe_preserve_order(
        [_label_workout(workout.workout_type) for workout in week.workouts]
    )

    return PreviewTrainingWeek(
        week_number=week.week_number,
        target_weekly_km=round(week.target_weekly_km, 1),
        longest_run_km=round(longest_run_km, 1),
        quality_sessions=quality_sessions,
        workout_types=workout_types,
        summary=_summarize_week(
            week=week,
            week_index=week_index,
            total_weeks=total_weeks,
            previous_week=previous_week,
            longest_run_km=longest_run_km,
        ),
    )


def _summarize_week(
    *,
    week: DraftWeek,
    week_index: int,
    total_weeks: int,
    previous_week: DraftWeek | None,
    longest_run_km: float,
) -> str:
    """Create a compact weekly summary suitable for UI cards.

    Summary diversity improves readability because users scan week cards in a
    sequence. The wording is deterministic and derived from workout roles,
    recovery weeks, progression phase, and quality-session type.
    """

    is_recovery_week = (
        any("deload" in note.lower() for note in week.notes)
        or (
            previous_week is not None
            and week.target_weekly_km < previous_week.target_weekly_km * 0.9
        )
    )
    workout_types = {workout.workout_type for workout in week.workouts}
    quality_sessions = [
        workout.workout_type
        for workout in week.workouts
        if workout.workout_type in QUALITY_TYPES
    ]
    quality_count = len(quality_sessions)
    # Percentage-only long-run emphasis over-triggers in very low-volume weeks.
    long_run_emphasis = longest_run_km >= max(week.target_weekly_km * 0.30, 8.0)
    phase = getattr(week, "phase", None) or ""

    # Actual periodization phases carry clearer coaching meaning than inferred
    # volume drops. This keeps DELOAD recovery and TAPER readiness language
    # distinct while still allowing quality-session context.
    phase_summary = _phase_summary(
        phase=phase,
        workout_types=workout_types,
        quality_sessions=quality_sessions,
        week_index=week_index,
        total_weeks=total_weeks,
    )
    if phase_summary is not None:
        return phase_summary

    inferred_phase = _phase_label(week_index=week_index, total_weeks=total_weeks)

    if is_recovery_week:
        return "Reduced-volume recovery week designed to absorb previous training load."

    if "tempo_run" in workout_types and "interval_run" in workout_types:
        if inferred_phase == "early":
            if week_index == 0:
                return "Opening build week introducing threshold work and controlled speed support."
            return "Early build week reinforcing threshold rhythm with light speed support."
        if inferred_phase == "late":
            if week_index >= total_weeks - 2:
                return "Peak-specific week sharpening race fitness while preserving aerobic support."
            return "Race-preparation week combining sustained quality with sharper speed support."
        if week_index >= total_weeks // 2:
            return "Specific build week linking aerobic support with controlled race-oriented intensity."
        return "Balanced development week combining aerobic support and controlled intensity."

    if "interval_run" in workout_types:
        return "Sharper intensity week focused on speed and VO2 support."

    if "tempo_run" in workout_types:
        return "Threshold-oriented week emphasizing sustained aerobic quality."

    if "aerobic_run" in workout_types and long_run_emphasis:
        return "Endurance-oriented week anchored by a longer aerobic session."

    if long_run_emphasis:
        return "Endurance-focused week built around a longer aerobic outing."

    if quality_count == 0 and "aerobic_run" in workout_types:
        return "Aerobic emphasis week focused on support volume and consistency."

    return "Consistency-focused week with controlled aerobic volume."


def _phase_summary(
    *,
    phase: str,
    workout_types: set[str],
    quality_sessions: list[str],
    week_index: int,
    total_weeks: int,
) -> str | None:
    """Return deterministic, phase-aware wording when a DraftWeek has a phase.

    Phase labels are the preview-friendly output of the periodization policy
    engine. Using them here prevents taper weeks from being described as
    generic recovery weeks, while still keeping summaries presentation-only.
    """

    normalized_phase = phase.upper()
    has_tempo = "tempo_run" in workout_types
    has_interval = "interval_run" in workout_types
    has_strides = "strides" in workout_types
    has_dual_quality = has_tempo and has_interval
    is_peak_specific = normalized_phase == SPECIFIC and week_index >= max(0, total_weeks - 2)

    if normalized_phase == BASE:
        if has_tempo:
            return "Foundation-focused week introducing threshold rhythm while emphasizing aerobic consistency."
        return "Foundation-focused week emphasizing aerobic consistency and controlled progression."

    if normalized_phase == BUILD:
        if has_dual_quality:
            return "Progressive workload week combining aerobic support with structured quality training."
        if has_tempo:
            return "Progressive workload week emphasizing threshold work within controlled aerobic support."
        if has_interval:
            return "Progressive workload week adding sharper speed support to the aerobic build."
        return "Progressive workload week combining aerobic support with structured training."

    if normalized_phase == DELOAD:
        return "Reduced-load recovery week designed to consolidate adaptation."

    if normalized_phase == SPECIFIC:
        if has_dual_quality or has_interval or is_peak_specific:
            return "Race-oriented development week sharpening event-specific fitness."
        if has_tempo:
            return "Race-oriented development week emphasizing sustained event-specific quality."
        return "Race-oriented development week emphasizing event-specific fitness."

    if normalized_phase == TAPER:
        if has_strides and not has_interval:
            return "Reduced-volume taper week preserving light sharpness for freshness and race readiness."
        return "Reduced-volume taper week focused on freshness and race readiness."

    if quality_sessions:
        return None
    return None


def _phase_label(*, week_index: int, total_weeks: int) -> str:
    if total_weeks <= 0:
        return "middle"
    progress = (week_index + 1) / total_weeks
    if progress <= 0.35:
        return "early"
    if progress >= 0.75:
        return "late"
    return "middle"


def _label_workout(workout_type: str) -> str:
    return WORKOUT_LABELS.get(workout_type, workout_type.replace("_", " ").title())


def _strategy_label(strategy_name: str) -> str:
    known = {
        "ten_k_completion": "10K Completion",
        "ten_k_performance": "10K Performance",
    }
    return known.get(strategy_name, strategy_name.replace("_", " ").title())


def _coachify_warning_text(warnings: list[str]) -> list[str]:
    """Keep existing warning meaning while trimming engineering tone."""

    cleaned: list[str] = []
    for warning in warnings:
        if not warning:
            continue
        text = warning.strip()
        replacements = {
            "Estimated peak weekly distance is more than double the current weekly distance.": (
                "The peak training load may be a large jump from your current weekly distance."
            ),
            "Original goal request appears more aggressive than the current feasibility estimate supports.": (
                "The original goal request appears aggressive for the current readiness estimate."
            ),
            "Progression risk is high for the current training background.": (
                "Progression risk is high for the current training background."
            ),
        }
        cleaned.append(replacements.get(text, text))
    return cleaned


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
