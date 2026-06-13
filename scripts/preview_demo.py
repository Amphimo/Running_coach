from __future__ import annotations

"""Developer CLI demo for the Running_Couch V2 preview pipeline.

This is not production API code. It keeps hardcoded demo input and console
printing outside `app.py` so the Flask app does not become a dumping ground.
Future FastAPI or frontend integration should call the same pipeline, preview
builder, and response formatter used here.
"""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from coach.models import Goal, Preferences, UserProfile
from coach.preview_service import build_preview_response_for_profile
from coach.response_schema import PreviewResponse


def main() -> None:
    profile = _build_sample_profile()
    response = build_preview_response_for_profile(profile, weeks=8)

    _print_overview(response)
    _print_key_messages(response)
    _print_weekly_preview(response)
    _print_warnings(response)


def _build_sample_profile() -> UserProfile:
    return UserProfile(
        name="Test Runner",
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
            note="10K performance demo",
            performance_focus=True,
        ),
    )


def _print_overview(response: PreviewResponse) -> None:
    overview = response["overview"]
    readiness = response["readiness"]

    print("=== PLAN OVERVIEW ===")
    print(f"Status: {response['status']}")
    print(f"Plan Style: {overview['plan_style']}")
    print(f"Weekly Structure: {overview['weekly_structure']}")
    print(f"Training Density: {overview['training_density']}")
    print(f"Coaching Focus: {overview['coaching_focus']}")
    print(f"Peak Weekly Volume: {overview['peak_weekly_km']:.1f} km")
    print(f"Peak Long Run: {overview['peak_long_run_km']:.1f} km")
    print(f"Review Score: {readiness['review_score']:.1f}")
    print()


def _print_key_messages(response: PreviewResponse) -> None:
    print("=== KEY MESSAGES ===")
    for message in response["messages"]:
        print(f"- {message}")
    print()


def _print_weekly_preview(response: PreviewResponse) -> None:
    print("=== WEEKLY PREVIEW ===")
    for week in response["weeks"]:
        print(f"Week {week['week_number']}")
        print(f"Target Volume: {week['target_weekly_km']:.1f} km")
        print(f"Longest Run: {week['longest_run_km']:.1f} km")
        print(f"Quality Sessions: {_format_list(week['quality_sessions'])}")
        print(f"Workout Types: {_format_list(week['workout_types'])}")
        print(f"Summary: {week['summary']}")
        print()


def _print_warnings(response: PreviewResponse) -> None:
    print("=== WARNINGS / CONFIRMATION ===")
    if not response["warnings"]:
        print("No major warnings.")
        return

    for warning in response["warnings"]:
        print(f"- {warning}")


def _format_list(values: list[str]) -> str:
    return ", ".join(values) if values else "None"


if __name__ == "__main__":
    main()
