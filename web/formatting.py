from __future__ import annotations

from typing import Optional

from coach.plan_engine import Goal, UserProfile


def format_km_value(value: float | int | None) -> str:
    if value is None:
        return "Not provided"
    text = f"{float(value):.1f}".rstrip("0").rstrip(".")
    return f"{text} km"


def format_optional_int(value: int | None, suffix: str) -> str:
    return "Not provided" if value is None else f"{value} {suffix}"


def format_time_seconds(seconds: int | float | None) -> str:
    if seconds is None or seconds <= 0:
        return "Not provided"
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def format_5k_time(seconds: int | None) -> str:
    return format_time_seconds(seconds)


def performance_focus_label(value: bool | None) -> str:
    if value is True:
        return "Performance focus"
    if value is False:
        return "Completion focus"
    return "Auto"


def goal_type_label(goal_type: str) -> str:
    labels = {
        "distance_event": "Distance goal",
        "time_goal": "Time goal",
        "time_event": "Time goal",
        "weekly_km": "Weekly volume goal",
        "race_plan": "Race plan",
    }
    return labels.get(goal_type, goal_type or "Not provided")


def goal_summary(goal: Goal) -> str:
    label = goal_type_label(goal.goal_type)
    if goal.goal_type in {"time_5k", "time_event"}:
        target_time = format_time_seconds(goal.target_value)
        distance = goal.target_distance_km
        if distance is None:
            distance = 5.0 if goal.goal_type == "time_5k" else None
        if distance is not None:
            return f"{label} / {format_km_value(distance)} in {target_time}"
        return f"{label} / {target_time}"

    target = goal.target_distance_km if goal.target_distance_km is not None else goal.target_value
    if goal.unit:
        target_text = f"{target:g} {goal.unit}" if isinstance(target, (int, float)) else f"{target} {goal.unit}"
    else:
        target_text = str(target)
    return f"{label} / {target_text}"


def build_profile_summary(profile: UserProfile | None, plan_meta: Optional[dict] = None) -> list[dict[str, str]]:
    rows = [{"label": "Plan Name", "value": str((plan_meta or {}).get("plan_name") or "running_plan").strip()}]
    if profile is None:
        return rows

    prefs = profile.preferences
    g = profile.goal
    rows.extend([
        {"label": "Runner", "value": profile.name or "Not provided"},
        {"label": "Current Weekly Km", "value": format_km_value(profile.current_weekly_km)},
        {"label": "Longest Run", "value": format_km_value(profile.longest_run_km)},
        {"label": "Current 5K", "value": format_5k_time(profile.current_5k_time_sec)},
        {"label": "Weekly Days", "value": format_optional_int(prefs.weekly_days, "days/week")},
        {"label": "Long Run Day", "value": prefs.long_run_day or "Not provided"},
        {"label": "Injury Risk", "value": prefs.injury_risk or "Not provided"},
        {"label": "Max Session", "value": format_optional_int(prefs.max_minutes_per_session, "min")},
        {"label": "Goal", "value": goal_summary(g)},
        {"label": "Deadline", "value": format_optional_int(g.deadline_weeks, "weeks")},
        {"label": "Training Focus", "value": performance_focus_label(g.performance_focus)},
    ])
    return rows
