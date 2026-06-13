from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from coach.models import Goal
from web.formatting import format_time_seconds, goal_summary


def main() -> None:
    goal = Goal(
        goal_type="time_event",
        target_value=20 * 60,
        unit="sec",
        deadline_weeks=8,
        note="target time 0:20:00 | 5km",
        target_distance_km=5.0,
    )

    assert goal.target_value == 1200
    assert goal.target_distance_km == 5.0
    assert format_time_seconds(goal.target_value) == "20:00"

    summary = goal_summary(goal)
    assert "5 sec" not in summary
    assert "20:00" in summary
    assert "5 km" in summary

    assert format_time_seconds(1380) == "23:00"
    assert format_time_seconds(5400) == "1:30:00"
    assert format_time_seconds(None) == "Not provided"

    print("Legacy time goal checks passed.")


if __name__ == "__main__":
    main()
