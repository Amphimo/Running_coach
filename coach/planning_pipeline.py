from __future__ import annotations

"""Central orchestration layer for draft-plan planning.

This module connects the existing coach-layer analysis, negotiation,
strategy-selection, draft-building, validation, review, and adjustment
modules into one deterministic workflow.

It exists to keep `app.py` clean and to provide a single recommended entry
point for future preview and export flows. The module does not contain
training logic itself. It only orchestrates the existing coach modules and
does not perform UI work, persistence, API calls, or AI calls.
"""

from dataclasses import dataclass, field

from .draft_plan_builder import DraftPlan, build_draft_plan
from .feasibility_analyzer import FeasibilityAnalysis, analyse_feasibility
from .goal_analyzer import GoalAnalysis, analyse_goal
from .models import UserProfile
from .plan_adjuster import AdjustedPlanResult, adjust_draft_plan
from .plan_negotiator import NegotiationSummary, negotiate_plan_constraints
from .plan_reviewer import PlanReviewResult, review_draft_plan
from .profile_analyzer import ProfileAnalysis, analyse_profile
from .strategy_rules import StrategyRules, build_strategy_rules
from .strategy_selector import StrategySelection, select_strategy
from .workout_structure import StructureValidationResult, validate_workout_structure

__all__ = ["PlanningPipelineResult", "build_reviewed_draft_plan"]


@dataclass
class PlanningPipelineResult:
    """Complete output of the planning orchestration workflow."""

    profile_analysis: ProfileAnalysis
    goal_analysis: GoalAnalysis
    feasibility_analysis: FeasibilityAnalysis
    negotiation_summary: NegotiationSummary
    strategy_selection: StrategySelection
    strategy_rules: StrategyRules
    initial_draft_plan: DraftPlan
    initial_structure_result: StructureValidationResult
    initial_review_result: PlanReviewResult
    adjustment_result: AdjustedPlanResult
    final_structure_result: StructureValidationResult
    final_review_result: PlanReviewResult
    notes: list[str] = field(default_factory=list)


def build_reviewed_draft_plan(
    profile: UserProfile,
    weeks: int = 8,
) -> PlanningPipelineResult:
    """Run the full coach-layer planning pipeline for a draft plan.

    This function is the orchestration entry point for the planning workflow.
    It connects the existing coach modules in a fixed order so downstream
    callers can build, validate, review, and adjust a draft plan without
    putting orchestration logic inside `app.py`.

    The function does not implement training logic itself. It delegates all
    analysis, strategy, plan-building, validation, review, and adjustment
    behavior to existing coach-layer modules.
    """

    profile_analysis = analyse_profile(profile)
    goal_analysis = analyse_goal(profile.goal, profile=profile)
    feasibility_analysis = analyse_feasibility(
        profile=profile,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        target_weeks=weeks,
    )
    negotiation_summary = negotiate_plan_constraints(
        profile=profile,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        feasibility_analysis=feasibility_analysis,
        target_weeks=weeks,
    )
    strategy_selection = select_strategy(
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
    )
    strategy_rules = build_strategy_rules(strategy_selection)
    initial_draft_plan = build_draft_plan(
        profile=profile,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        selection=strategy_selection,
        rules=strategy_rules,
        weeks=weeks,
    )
    initial_structure_result = validate_workout_structure(
        draft_plan=initial_draft_plan,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        rules=strategy_rules,
    )
    initial_review_result = review_draft_plan(
        draft_plan=initial_draft_plan,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        selection=strategy_selection,
        rules=strategy_rules,
        structure_result=initial_structure_result,
    )
    adjustment_result = adjust_draft_plan(
        draft_plan=initial_draft_plan,
        review_result=initial_review_result,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        selection=strategy_selection,
        rules=strategy_rules,
    )
    final_structure_result = validate_workout_structure(
        draft_plan=adjustment_result.adjusted_plan,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        rules=strategy_rules,
    )
    final_review_result = review_draft_plan(
        draft_plan=adjustment_result.adjusted_plan,
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        selection=strategy_selection,
        rules=strategy_rules,
        structure_result=final_structure_result,
        adjustment_action_count=len(adjustment_result.actions),
    )

    notes = _build_pipeline_notes(
        feasibility_analysis=feasibility_analysis,
        negotiation_summary=negotiation_summary,
        initial_review_result=initial_review_result,
        adjustment_result=adjustment_result,
        final_review_result=final_review_result,
        final_structure_result=final_structure_result,
    )

    return PlanningPipelineResult(
        profile_analysis=profile_analysis,
        goal_analysis=goal_analysis,
        feasibility_analysis=feasibility_analysis,
        negotiation_summary=negotiation_summary,
        strategy_selection=strategy_selection,
        strategy_rules=strategy_rules,
        initial_draft_plan=initial_draft_plan,
        initial_structure_result=initial_structure_result,
        initial_review_result=initial_review_result,
        adjustment_result=adjustment_result,
        final_structure_result=final_structure_result,
        final_review_result=final_review_result,
        notes=notes,
    )


def _build_pipeline_notes(
    *,
    feasibility_analysis: FeasibilityAnalysis,
    negotiation_summary: NegotiationSummary,
    initial_review_result: PlanReviewResult,
    adjustment_result: AdjustedPlanResult,
    final_review_result: PlanReviewResult,
    final_structure_result: StructureValidationResult,
) -> list[str]:
    unresolved_count = len(adjustment_result.unresolved_issues)
    ready_for_preview = (
        final_review_result.passed
        and final_structure_result.passed
        and unresolved_count == 0
    )

    notes = [
        "Profile and goal analyses completed.",
        (
            f"Feasibility status: feasible={feasibility_analysis.feasible}, "
            f"risk={feasibility_analysis.risk_level}."
        ),
        (
            f"Negotiation status: accepted={negotiation_summary.accepted}, "
            f"training_days={negotiation_summary.negotiated_training_days}, "
            f"target_weeks={negotiation_summary.negotiated_target_weeks}."
        ),
        f"Initial draft review score: {initial_review_result.review_score:.1f}.",
        (
            f"PlanAdjuster applied {len(adjustment_result.actions)} "
            f"rule-based repair(s)."
        ),
        f"Final draft review score: {final_review_result.review_score:.1f}.",
        f"Final review passed: {final_review_result.passed}.",
        f"Unresolved issue count after adjustment: {unresolved_count}.",
    ]

    if not feasibility_analysis.feasible:
        notes.append(
            "Feasibility analysis indicates the requested goal should be negotiated before preview."
        )
    elif feasibility_analysis.risk_level == "high":
        notes.append(
            "Feasibility analysis indicates high risk; negotiation summary should be shown before preview."
        )

    if not negotiation_summary.accepted:
        notes.append(
            "Negotiation summary was not accepted; user confirmation is recommended before final preview."
        )

    if ready_for_preview and (
        not feasibility_analysis.feasible or not negotiation_summary.accepted
    ):
        notes.append(
            "The draft is structurally previewable, but goal confirmation is still recommended before use."
        )

    if ready_for_preview:
        notes.append("Final draft is ready for user preview.")
    else:
        notes.append("Final draft is not ready for preview without warning.")

    return notes
