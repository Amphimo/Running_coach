#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Minimal checks for time-goal distance generalization and backward compatibility."""

import datetime as dt

from coach.models import Goal, Preferences, UserProfile, WearableHR
from coach.plan_engine import SmartCoach


def _make_profile(goal: Goal) -> UserProfile:
    return UserProfile(
        name="Tester",
        current_weekly_km=40.0,
        longest_run_km=12.5,
        current_5k_time_sec=23 * 60,
        preferences=Preferences(weekly_days=4, long_run_day="Sun"),
        goal=goal,
        wearable_hr=WearableHR(hr_max=200, hr_rest=47, hr_lthr=175),
    )


def test_resolve_goal_distance_km() -> None:
    cases = [
        (5.0, 5.0),
        (10.0, 10.0),
        (21.0975, 21.0975),
        (42.195, 42.195),
    ]
    for input_distance, expected in cases:
        goal = Goal(
            goal_type="time_event",
            target_value=20 * 60,
            unit="sec",
            deadline_weeks=12,
            target_distance_km=input_distance,
        )
        coach = SmartCoach(_make_profile(goal))
        resolved = coach._resolve_goal_distance_km(goal)
        assert resolved is not None
        assert abs(resolved - expected) < 1e-6, f"expected {expected}, got {resolved}"

    legacy_goal = Goal(goal_type="time_5k", target_value=20 * 60, unit="sec", deadline_weeks=12)
    legacy_coach = SmartCoach(_make_profile(legacy_goal))
    assert legacy_coach._resolve_goal_distance_km(legacy_goal) == 5.0


def test_profile_json_backward_compatibility() -> None:
    # Equivalent to app.profile_from_db_format Goal construction.
    def goal_from_goal_dict(goal_dict: dict) -> Goal:
        return Goal(
            goal_type=goal_dict["goal_type"],
            target_value=goal_dict["target_value"],
            unit=goal_dict["unit"],
            deadline_weeks=goal_dict["deadline_weeks"],
            note=goal_dict.get("note", ""),
            target_distance_km=goal_dict.get("target_distance_km"),
        )

    new_goal = goal_from_goal_dict(
        {
            "goal_type": "time_event",
            "target_value": 2700,
            "unit": "sec",
            "deadline_weeks": 12,
            "note": "10k time goal",
            "target_distance_km": 10.0,
        }
    )
    assert new_goal.goal_type == "time_event"
    assert new_goal.target_distance_km == 10.0

    legacy_goal = goal_from_goal_dict(
        {
            "goal_type": "time_5k",
            "target_value": 1200,
            "unit": "sec",
            "deadline_weeks": 8,
            "note": "legacy",
        }
    )
    assert legacy_goal.goal_type == "time_5k"
    assert legacy_goal.target_distance_km is None


if __name__ == "__main__":
    test_resolve_goal_distance_km()
    test_profile_json_backward_compatibility()
    print(f"[OK] time goal generalization checks passed @ {dt.datetime.now().isoformat(timespec='seconds')}")
