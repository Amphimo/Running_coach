from __future__ import annotations

"""Local end-to-end smoke test for the V2 planning pipeline.

This script validates that the coach-layer planning pipeline can run
independently from `app.py`. It compares a completion-oriented 10K scenario
against a performance-oriented 10K scenario so intent classification and
strategy selection can be inspected locally.
"""

import glob as glob_mod
import io
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from coach.models import Goal, Preferences, UserProfile
from coach.planning_pipeline import build_reviewed_draft_plan


def main() -> None:
    scenarios = [
        (
            "Scenario A - 10K Completion",
            UserProfile(
                name="Completion Runner",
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
        ),
        (
            "Scenario B - 10K Performance",
            UserProfile(
                name="Performance Runner",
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
        ),
    ]

    for label, profile in scenarios:
        print(f"\n{'=' * 18} {label} {'=' * 18}")
        result = build_reviewed_draft_plan(profile, weeks=8)
        final_plan = result.adjustment_result.adjusted_plan
        workout_types = sorted(
            {workout.workout_type for week in final_plan.weeks for workout in week.workouts}
        )

        print("=== Pipeline Notes ===")
        for note in result.notes:
            print(f"- {note}")

        print("\n=== Goal and Strategy Summary ===")
        print(f"goal_family: {result.goal_analysis.goal_family}")
        print(f"performance_focus: {result.goal_analysis.performance_focus}")
        print(f"strategy_name: {result.strategy_selection.strategy_name}")
        print(f"workout_types_present: {', '.join(workout_types)}")

        print("\n=== Feasibility Result ===")
        print(f"feasible: {result.feasibility_analysis.feasible}")
        print(f"risk_level: {result.feasibility_analysis.risk_level}")
        print(f"recommended_weeks: {result.feasibility_analysis.recommended_weeks}")
        print(
            "estimated_peak_weekly_km: "
            f"{result.feasibility_analysis.estimated_peak_weekly_km:.1f}"
        )
        print(
            "estimated_peak_long_run_km: "
            f"{result.feasibility_analysis.estimated_peak_long_run_km:.1f}"
        )

        print("\n=== Negotiation Result ===")
        print(f"accepted: {result.negotiation_summary.accepted}")
        print(
            "negotiated_peak_weekly_km: "
            f"{result.negotiation_summary.negotiated_peak_weekly_km:.1f}"
        )
        print(
            "negotiated_max_long_run_km: "
            f"{result.negotiation_summary.negotiated_max_long_run_km:.1f}"
        )
        print(
            "negotiated_training_days: "
            f"{result.negotiation_summary.negotiated_training_days}"
        )

        print("\n=== Review Summary ===")
        print(f"initial_review_score: {result.initial_review_result.review_score:.1f}")
        print(f"final_review_score: {result.final_review_result.review_score:.1f}")
        print(f"final_review_passed: {result.final_review_result.passed}")
        print(f"adjustment_action_count: {len(result.adjustment_result.actions)}")
        print(
            "unresolved_issue_count: "
            f"{len(result.adjustment_result.unresolved_issues)}"
        )

        print("\n=== Final Weekly Plan Summary ===")
        for week in final_plan.weeks:
            print(f"\nWeek {week.week_number} - target_weekly_km={week.target_weekly_km:.1f}")
            for workout in week.workouts:
                print(
                    f"  {workout.day}: "
                    f"type={workout.workout_type}, "
                    f"planned_km={workout.planned_km:.1f}, "
                    f"intensity={workout.intensity}"
                )

        print("\n=== Adjustment Actions ===")
        if result.adjustment_result.actions:
            for action in result.adjustment_result.actions:
                print(
                    f"- week={action.week_number}, "
                    f"type={action.action_type}, "
                    f"description={action.description}"
                )
        else:
            print("No adjustment actions.")

        print("\n=== Unresolved Issues ===")
        if result.adjustment_result.unresolved_issues:
            for issue in result.adjustment_result.unresolved_issues:
                print(
                    f"- severity={issue.severity}, "
                    f"week={issue.week_number}, "
                    f"code={issue.code}"
                )
                print(f"  message={issue.message}")
                print(f"  suggestion={issue.suggestion}")
        else:
            print("No unresolved issues.")


def _next_result_path() -> Path:
    existing = glob_mod.glob(str(PROJECT_ROOT / "result_v*.txt"))
    versions = []
    for p in existing:
        stem = Path(p).stem
        try:
            versions.append(int(stem.split("v")[1]))
        except (IndexError, ValueError):
            pass
    nxt = max(versions, default=0) + 1
    return PROJECT_ROOT / f"result_v{nxt}.txt"


if __name__ == "__main__":
    buf = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = buf
    try:
        main()
    finally:
        sys.stdout = old_stdout
    output = buf.getvalue()
    out_path = _next_result_path()
    out_path.write_text(output, encoding="utf-8")
    print(f"Result saved to {out_path.name}")
    print(output, end="")
