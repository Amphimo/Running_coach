from __future__ import annotations

from typing import Any

from coach.plan_engine import UserProfile


def profile_to_db_format(profile: UserProfile) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    capacity_json = {
        "current_weekly_km": profile.current_weekly_km,
        "longest_run_km": profile.longest_run_km,
        "current_5k_time_sec": profile.current_5k_time_sec,
    }
    data_json = {
        "has_hr_device": profile.wearable_hr.hr_max is not None or profile.wearable_hr.hr_rest is not None,
        "has_hr_max": profile.wearable_hr.hr_max is not None,
        "has_hr_rest": profile.wearable_hr.hr_rest is not None,
        "has_lthr": profile.wearable_hr.hr_lthr is not None,
        "hr_max": profile.wearable_hr.hr_max,
        "hr_rest": profile.wearable_hr.hr_rest,
        "hr_lthr": profile.wearable_hr.hr_lthr,
    }
    prefs_json = {
        "name": profile.name,
        "weekly_days": profile.preferences.weekly_days,
        "long_run_day": profile.preferences.long_run_day,
        "dislike_long_intervals": profile.preferences.dislike_long_intervals,
        "preferred_interval_seconds": profile.preferences.preferred_interval_seconds,
        "injury_risk": profile.preferences.injury_risk,
        "max_minutes_per_session": profile.preferences.max_minutes_per_session,
        "goal": {
            "goal_type": profile.goal.goal_type,
            "target_value": profile.goal.target_value,
            "unit": profile.goal.unit,
            "deadline_weeks": profile.goal.deadline_weeks,
            "note": profile.goal.note,
            "target_distance_km": profile.goal.target_distance_km,
            "performance_focus": profile.goal.performance_focus,
        },
    }
    return capacity_json, data_json, prefs_json
