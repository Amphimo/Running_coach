from __future__ import annotations

from flask import session

from coach.plan_engine import Goal, Preferences, UserProfile, WearableHR
from database import db


def get_user_id() -> int:
    """Return the current session user id, creating the default user if needed."""

    if "user_id" not in session:
        user_id = db.get_or_create_default_user()
        session["user_id"] = user_id
    return session["user_id"]


def parse_bool_value(value) -> bool | None:
    """Parse optional bool-like request values used by preview/profile payloads."""

    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on", "performance", "race", "improve"}:
        return True
    if text in {"0", "false", "no", "off", "completion", "finish"}:
        return False
    return None


def profile_from_v2_payload(data: dict) -> UserProfile:
    """Build a temporary V2-compatible profile from a JSON preview payload."""

    def _as_float(value, default: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _as_int(value, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    preferences_data = data.get("preferences") or {}
    goal_data = data.get("goal") or {}
    wearable_data = data.get("wearable_hr") or {}

    preferences = Preferences(
        weekly_days=_as_int(preferences_data.get("weekly_days"), 4),
        long_run_day=preferences_data.get("long_run_day") or "Sun",
        dislike_long_intervals=bool(preferences_data.get("dislike_long_intervals", False)),
        preferred_interval_seconds=_as_int(preferences_data.get("preferred_interval_seconds"), 15),
        injury_risk=preferences_data.get("injury_risk") or "normal",
        max_minutes_per_session=_as_int(preferences_data.get("max_minutes_per_session"), 50),
    )

    target_distance_km = goal_data.get("target_distance_km")
    goal = Goal(
        goal_type=goal_data.get("goal_type") or "distance_event",
        target_value=_as_float(goal_data.get("target_value"), 10.0),
        unit=goal_data.get("unit") or "km",
        deadline_weeks=_as_int(goal_data.get("deadline_weeks"), 8),
        note=goal_data.get("note") or "",
        target_distance_km=(
            _as_float(target_distance_km, 0.0)
            if target_distance_km is not None
            else None
        ),
        performance_focus=parse_bool_value(goal_data.get("performance_focus")),
    )

    wearable_hr = WearableHR(
        hr_max=wearable_data.get("hr_max"),
        hr_rest=wearable_data.get("hr_rest"),
        hr_lthr=wearable_data.get("hr_lthr"),
    )

    current_5k_time_sec = data.get("current_5k_time_sec")
    return UserProfile(
        name=data.get("name") or "Runner",
        current_weekly_km=_as_float(data.get("current_weekly_km"), 10.0),
        longest_run_km=_as_float(data.get("longest_run_km"), 5.0),
        current_5k_time_sec=(
            _as_int(current_5k_time_sec, 0)
            if current_5k_time_sec is not None
            else None
        ),
        preferences=preferences,
        goal=goal,
        wearable_hr=wearable_hr,
    )


def profile_from_db_format(profile_data: dict) -> UserProfile:
    """Restore a UserProfile from the persisted profile JSON columns."""

    capacity = profile_data["capacity_profile"]
    data = profile_data["data_profile"]
    prefs = profile_data["preferences"]

    preferences = Preferences(
        weekly_days=prefs["weekly_days"],
        long_run_day=prefs["long_run_day"],
        dislike_long_intervals=prefs["dislike_long_intervals"],
        preferred_interval_seconds=prefs["preferred_interval_seconds"],
        injury_risk=prefs["injury_risk"],
        max_minutes_per_session=prefs["max_minutes_per_session"],
    )

    goal_dict = prefs["goal"]
    goal = Goal(
        goal_type=goal_dict["goal_type"],
        target_value=goal_dict["target_value"],
        unit=goal_dict["unit"],
        deadline_weeks=goal_dict["deadline_weeks"],
        note=goal_dict.get("note", ""),
        target_distance_km=goal_dict.get("target_distance_km"),
        performance_focus=goal_dict.get("performance_focus"),
    )

    wearable_hr = WearableHR(
        hr_max=data.get("hr_max"),
        hr_rest=data.get("hr_rest"),
        hr_lthr=data.get("hr_lthr"),
    )

    return UserProfile(
        name=prefs["name"],
        current_weekly_km=float(capacity["current_weekly_km"]),
        longest_run_km=float(capacity["longest_run_km"]),
        current_5k_time_sec=capacity.get("current_5k_time_sec"),
        preferences=preferences,
        goal=goal,
        wearable_hr=wearable_hr,
    )


def load_profile_from_db() -> UserProfile | None:
    """Load the current session user's profile without importing app.py."""

    profile_data = db.get_profile(get_user_id())
    if not profile_data:
        return None
    return profile_from_db_format(profile_data)
