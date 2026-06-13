from __future__ import annotations

"""Scenario regression checks for Running_Couch V2.

These are lightweight end-to-end checks, not a full test framework. They run
representative profiles through the planning pipeline, preview layer, and
typed response formatter so future constraint changes do not silently break
core behaviors.
"""

from dataclasses import dataclass, field
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from coach.draft_plan_builder import DraftPlan
from coach.models import Goal, Preferences, UserProfile
from coach.periodization import BASE, BUILD, DELOAD, SPECIFIC, TAPER
from coach.plan_preview import build_preview_summary
from coach.planning_pipeline import build_reviewed_draft_plan
from coach.response_formatter import build_preview_response
from coach.response_schema import PreviewResponse


@dataclass
class ScenarioExpectation:
    name: str
    profile: UserProfile
    weeks: int

    expected_status: str | None = None
    expected_statuses: set[str] = field(default_factory=set)
    expected_strategy: str | None = None
    expected_goal_family: str | None = None

    min_review_score: float | None = None
    max_review_score: float | None = None

    expected_warning_keywords: list[str] = field(default_factory=list)
    forbidden_warning_keywords: list[str] = field(default_factory=list)

    expected_workout_types: set[str] = field(default_factory=set)
    forbidden_workout_types: set[str] = field(default_factory=set)
    expected_phases: set[str] = field(default_factory=set)
    forbidden_phases: set[str] = field(default_factory=set)
    expected_final_phase: str | None = None


def main() -> None:
    scenarios = _build_scenarios()
    failed = 0

    for scenario in scenarios:
        failures = _check_scenario(scenario)
        _print_result(scenario.name, failures)
        if failures:
            failed += 1

    if failed:
        print(f"\n{failed} scenario(s) failed.")
        raise SystemExit(1)

    print("\nAll scenarios passed.")


def _build_scenarios() -> list[ScenarioExpectation]:
    return [
        ScenarioExpectation(
            name="Beginner 10K Completion",
            profile=UserProfile(
                name="Beginner Completion Runner",
                current_weekly_km=12,
                longest_run_km=5,
                current_5k_time_sec=None,
                preferences=Preferences(
                    weekly_days=4,
                    long_run_day="Sun",
                    injury_risk="normal",
                    max_minutes_per_session=60,
                ),
                goal=Goal(
                    goal_type="distance_event",
                    target_value=10,
                    unit="km",
                    deadline_weeks=8,
                    target_distance_km=10,
                    note="First 10K, just want to complete it comfortably",
                    performance_focus=False,
                ),
            ),
            weeks=8,
            expected_status="READY_WITH_CONFIRMATION",
            expected_strategy="ten_k_completion",
            expected_goal_family="completion",
            min_review_score=90.0,
            expected_workout_types={"easy_run", "lsd"},
            forbidden_workout_types={"interval_run", "tempo_run"},
        ),
        ScenarioExpectation(
            name="Moderate 10K Performance",
            profile=UserProfile(
                name="Moderate Performance Runner",
                current_weekly_km=30,
                longest_run_km=10,
                current_5k_time_sec=1500,
                preferences=Preferences(
                    weekly_days=5,
                    long_run_day="Sun",
                    injury_risk="normal",
                    max_minutes_per_session=70,
                ),
                goal=Goal(
                    goal_type="distance_event",
                    target_value=10,
                    unit="km",
                    deadline_weeks=8,
                    target_distance_km=10,
                    note="10K race performance test, want to improve pace",
                    performance_focus=True,
                ),
            ),
            weeks=8,
            expected_statuses={"READY_WITH_CONFIRMATION", "NOT_READY"},
            expected_strategy="ten_k_performance",
            expected_goal_family="performance",
            min_review_score=90.0,
            expected_workout_types={"tempo_run", "interval_run", "aerobic_run", "lsd"},
            expected_phases={BASE, BUILD, DELOAD, SPECIFIC, TAPER},
            expected_final_phase=TAPER,
        ),
        ScenarioExpectation(
            name="High-Risk Runner",
            profile=UserProfile(
                name="High Risk Runner",
                current_weekly_km=10,
                longest_run_km=4,
                current_5k_time_sec=1800,
                preferences=Preferences(
                    weekly_days=4,
                    long_run_day="Sun",
                    injury_risk="high",
                    max_minutes_per_session=45,
                ),
                goal=Goal(
                    goal_type="distance_event",
                    target_value=10,
                    unit="km",
                    deadline_weeks=8,
                    target_distance_km=10,
                    note="Want to race a faster 10K despite recent injury risk",
                    performance_focus=True,
                ),
            ),
            weeks=8,
            min_review_score=70.0,
            expected_warning_keywords=["risk"],
            forbidden_workout_types={"sprint", "interval_run"},
        ),
        ScenarioExpectation(
            name="Overaggressive Goal",
            profile=UserProfile(
                name="Aggressive Goal Runner",
                current_weekly_km=20,
                longest_run_km=7,
                current_5k_time_sec=1550,
                preferences=Preferences(
                    weekly_days=5,
                    long_run_day="Sun",
                    injury_risk="normal",
                    max_minutes_per_session=60,
                ),
                goal=Goal(
                    goal_type="distance_event",
                    target_value=10,
                    unit="km",
                    deadline_weeks=4,
                    target_distance_km=10,
                    note="Aggressive 10K performance goal with short timeline",
                    performance_focus=True,
                ),
            ),
            weeks=4,
            min_review_score=80.0,
            expected_warning_keywords=["goal", "time", "aggressive", "confirmation"],
        ),
    ]


def _check_scenario(expectation: ScenarioExpectation) -> list[str]:
    failures: list[str] = []

    pipeline_result = build_reviewed_draft_plan(
        expectation.profile,
        weeks=expectation.weeks,
    )
    preview = build_preview_summary(pipeline_result)
    response = build_preview_response(preview)
    workout_types = _collect_workout_types(
        pipeline_result.adjustment_result.adjusted_plan
    )

    _check_response_expectations(expectation, response, failures)
    _check_pipeline_expectations(expectation, pipeline_result, failures)
    _check_warning_expectations(expectation, response, failures)
    _check_workout_type_expectations(expectation, workout_types, failures)
    _check_phase_expectations(
        expectation,
        pipeline_result.adjustment_result.adjusted_plan,
        failures,
    )

    return failures


def _check_response_expectations(
    expectation: ScenarioExpectation,
    response: PreviewResponse,
    failures: list[str],
) -> None:
    if expectation.expected_statuses and response["status"] not in expectation.expected_statuses:
        allowed = ", ".join(sorted(expectation.expected_statuses))
        failures.append(
            f"Expected status to be one of [{allowed}], got {response['status']}"
        )

    if expectation.expected_status is not None and response["status"] != expectation.expected_status:
        failures.append(
            f"Expected status {expectation.expected_status}, got {response['status']}"
        )

    score = response["readiness"]["review_score"]
    if expectation.min_review_score is not None and score < expectation.min_review_score:
        failures.append(
            f"Expected review score >= {expectation.min_review_score:.1f}, got {score:.1f}"
        )
    if expectation.max_review_score is not None and score > expectation.max_review_score:
        failures.append(
            f"Expected review score <= {expectation.max_review_score:.1f}, got {score:.1f}"
        )


def _check_pipeline_expectations(
    expectation: ScenarioExpectation,
    pipeline_result,
    failures: list[str],
) -> None:
    if (
        expectation.expected_strategy is not None
        and pipeline_result.strategy_selection.strategy_name != expectation.expected_strategy
    ):
        failures.append(
            "Expected strategy "
            f"{expectation.expected_strategy}, got {pipeline_result.strategy_selection.strategy_name}"
        )

    if (
        expectation.expected_goal_family is not None
        and pipeline_result.goal_analysis.goal_family != expectation.expected_goal_family
    ):
        failures.append(
            "Expected goal family "
            f"{expectation.expected_goal_family}, got {pipeline_result.goal_analysis.goal_family}"
        )


def _check_warning_expectations(
    expectation: ScenarioExpectation,
    response: PreviewResponse,
    failures: list[str],
) -> None:
    warning_text = _warnings_text(response)

    for keyword in expectation.expected_warning_keywords:
        if keyword.lower() not in warning_text:
            failures.append(f'Expected warning containing "{keyword}"')

    for keyword in expectation.forbidden_warning_keywords:
        if keyword.lower() in warning_text:
            failures.append(f'Expected no warning containing "{keyword}"')


def _check_workout_type_expectations(
    expectation: ScenarioExpectation,
    workout_types: set[str],
    failures: list[str],
) -> None:
    for workout_type in sorted(expectation.expected_workout_types):
        if workout_type not in workout_types:
            failures.append(
                f"Expected workout type {workout_type}, but it was not found"
            )

    for workout_type in sorted(expectation.forbidden_workout_types):
        if workout_type in workout_types:
            failures.append(
                f"Expected no {workout_type}, but found {workout_type}"
            )


def _check_phase_expectations(
    expectation: ScenarioExpectation,
    plan: DraftPlan,
    failures: list[str],
) -> None:
    phases = _collect_phases(plan)

    for phase in sorted(expectation.expected_phases):
        if phase not in phases:
            failures.append(f"Expected phase {phase}, but it was not found")

    for phase in sorted(expectation.forbidden_phases):
        if phase in phases:
            failures.append(f"Expected no phase {phase}, but found it")

    if expectation.expected_final_phase is not None:
        final_phase = _get_final_phase(plan)
        if final_phase != expectation.expected_final_phase:
            failures.append(
                f"Expected final phase {expectation.expected_final_phase}, got {final_phase}"
            )

    for week in plan.weeks:
        if _phase_for_week(week) != DELOAD:
            continue
        hard_types = {
            workout.workout_type
            for workout in week.workouts
            if workout.workout_type in {"interval_run", "sprint"}
        }
        if hard_types:
            failures.append(
                f"Expected DELOAD week {week.week_number} to avoid hard intensity, found {sorted(hard_types)}"
            )


def _collect_workout_types(plan: DraftPlan) -> set[str]:
    return {
        workout.workout_type
        for week in plan.weeks
        for workout in week.workouts
    }


def _collect_phases(plan: DraftPlan) -> set[str]:
    return {
        phase
        for phase in (_phase_for_week(week) for week in plan.weeks)
        if phase is not None
    }


def _get_final_phase(plan: DraftPlan) -> str | None:
    if not plan.weeks:
        return None
    return _phase_for_week(plan.weeks[-1])


def _phase_for_week(week) -> str | None:
    phase = getattr(week, "phase", None)
    return phase if isinstance(phase, str) else None


def _warnings_text(response: PreviewResponse) -> str:
    return " ".join(response["warnings"]).lower()


def _print_result(name: str, failures: list[str]) -> None:
    if not failures:
        print(f"[PASS] {name}")
        return

    print(f"[FAIL] {name}")
    for failure in failures:
        print(f"  - {failure}")


if __name__ == "__main__":
    main()
