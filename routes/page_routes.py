from __future__ import annotations

import calendar
import csv
import datetime as dt
import io
import math
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote

from flask import (
    Flask,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from coach import adjuster, analytics
from coach.feasibility_gate import review_training_goal
from coach.plan_engine import Goal, Preferences, SmartCoach, TrainingPlan, UserProfile, WearableHR, Workout
from database import db
from web.api_helpers import get_user_id, load_profile_from_db, parse_bool_value
from web.formatting import build_profile_summary, format_time_seconds, goal_summary
from web.profile_serialization import profile_to_db_format


def register_page_routes(app: Flask, frontend_dist_dir: Path) -> None:
    """Register the legacy Jinja routes without changing their endpoint names."""

    def save_profile(profile: UserProfile) -> None:
        db.upsert_profile(get_user_id(), *profile_to_db_format(profile))

    def load_profile() -> UserProfile | None:
        return load_profile_from_db()

    def generate_workout_id(week_start: dt.date, workout_date: dt.date, index: int) -> str:
        return f"{week_start.isoformat()}_{workout_date.isoformat()}_{index}"

    def get_week_start(date: dt.date) -> dt.date:
        return date - dt.timedelta(days=date.weekday())

    def save_plan(
        plan: TrainingPlan,
        plan_id: str = "default",
        plan_name: str = "running_plan",
        goal_type: str = "weekly_km",
        goal_value: Optional[float] = None,
        goal_unit: Optional[str] = None,
        deadline_weeks: Optional[int] = None,
        race_date: Optional[str] = None,
    ) -> None:
        user_id = get_user_id()
        db.delete_plan_by_id(user_id, plan_id)
        db.create_plan_metadata(
            user_id=user_id,
            plan_id=plan_id,
            plan_name=plan_name,
            goal_type=goal_type,
            goal_value=goal_value,
            goal_unit=goal_unit,
            deadline_weeks=deadline_weeks,
            race_date=race_date,
            is_active=True,
        )

        for week_index in range(plan.weeks):
            week_start_date = plan.start_date + dt.timedelta(days=week_index * 7)
            week_end_date = week_start_date + dt.timedelta(days=6)
            week_workouts = [w for w in plan.workouts if week_start_date <= w.date <= week_end_date]
            payload = []
            for index, workout in enumerate(week_workouts):
                if workout.workout_id is None:
                    workout.workout_id = generate_workout_id(week_start_date, workout.date, index)
                payload.append(workout.to_dict())

            db.save_plan(
                user_id,
                week_start_date.isoformat(),
                {
                    "start_date": plan.start_date.isoformat(),
                    "weeks": plan.weeks,
                    "week_index": week_index,
                    "week_start": week_start_date.isoformat(),
                    "workouts": payload,
                },
                plan_id,
            )

    def load_plan(plan_id: Optional[str] = None) -> TrainingPlan | None:
        user_id = get_user_id()
        if plan_id is None:
            plan_id = db.get_active_plan_id(user_id)
        if plan_id is None:
            return None

        rows = db.get_all_plans(user_id, plan_id)
        if not rows:
            return None

        workouts: list[Workout] = []
        start_date = None
        total_weeks = 0
        for row in rows:
            week_plan = row["plan"]
            if start_date is None:
                start_date = dt.date.fromisoformat(week_plan["start_date"])
                total_weeks = week_plan["weeks"]
            for workout_data in week_plan.get("workouts", []):
                workouts.append(Workout.from_dict(workout_data))

        if start_date is None:
            return None
        workouts.sort(key=lambda workout: workout.date)
        return TrainingPlan(start_date=start_date, weeks=total_weeks, workouts=workouts)

    def _plan_metadata_for_id(plan_id: Optional[str]) -> Optional[dict]:
        user_id = get_user_id()
        if plan_id is None:
            plan_id = db.get_active_plan_id(user_id)
        if plan_id is None:
            return None
        for metadata in db.get_all_plan_metadata(user_id):
            if metadata.get("plan_id") == plan_id:
                return metadata
        return None

    def _safe_download_basename(name: str) -> str:
        cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name).strip().strip(".")
        cleaned = re.sub(r"\s+", "_", cleaned)
        return cleaned or "running_plan"

    def _plan_export_basename(plan_id: Optional[str]) -> str:
        metadata = _plan_metadata_for_id(plan_id)
        plan_name = str((metadata or {}).get("plan_name") or "").strip()
        return _safe_download_basename(plan_name or "running_plan")

    def _download_disposition(filename: str) -> str:
        ascii_fallback = filename.encode("ascii", "ignore").decode("ascii") or "running_plan"
        ascii_fallback = re.sub(r'["\\]+', "_", ascii_fallback)
        return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(filename)}"

    def month_range(start: dt.date, end: dt.date):
        months = []
        year, month = start.year, start.month
        while (year, month) <= (end.year, end.month):
            months.append((year, month))
            if month == 12:
                year += 1
                month = 1
            else:
                month += 1
        return months

    def _form_int(name: str, default: int) -> int:
        raw = (request.form.get(name) or "").strip()
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            return default

    def _form_float(name: str, default: float) -> float:
        raw = (request.form.get(name) or "").strip()
        if not raw:
            return default
        try:
            return float(raw)
        except ValueError:
            return default

    def _parse_optional_int(name: str) -> int | None:
        raw = (request.form.get(name) or "").strip()
        if not raw:
            return None
        try:
            value = int(raw)
        except ValueError:
            return None
        return value if value > 0 else None

    def _build_goal_from_form(goal_type: str, goal_note: str) -> Goal | None:
        if goal_type == "monthly_km":
            monthly_km = _form_float("target_monthly_km", 100.0)
            deadline_weeks = _form_int("monthly_deadline_weeks", 8)
            return Goal("weekly_km", monthly_km / 4.33, "km/week", deadline_weeks, goal_note)

        if goal_type == "distance_event":
            distance_type = request.form.get("distance_type", "21.0975")
            deadline_weeks = _form_int("distance_deadline_weeks", 12)
            distance = _form_float("custom_distance_km", 10.0) if distance_type in {"trail", "custom"} else float(distance_type)
            return Goal("distance_event", distance, "km", deadline_weeks, goal_note)

        if goal_type == "time_goal":
            distance_value = request.form.get("time_goal_distance", "10")
            deadline_weeks = _form_int("time_deadline_weeks", 12)
            distance = _form_float("time_custom_distance", 15.0) if distance_value == "custom" else float(distance_value)
            hours = _form_int("target_time_hours", 0)
            minutes = _form_int("target_time_minutes", 50)
            seconds = _form_int("target_time_seconds", 0)
            total_seconds = hours * 3600 + minutes * 60 + seconds
            note = f"{goal_note} | target time {hours}:{minutes:02d}:{seconds:02d} | {distance}km".strip()
            return Goal("time_event", total_seconds, "sec", deadline_weeks, note, target_distance_km=distance)

        if goal_type == "race_plan":
            race_date_text = (request.form.get("race_date") or "").strip()
            if not race_date_text:
                flash("Please choose a race date.")
                return None
            race_date = dt.date.fromisoformat(race_date_text)
            days_left = (race_date - dt.date.today()).days
            if days_left < 7:
                flash("Race date is too close. Choose a more realistic date or start with recovery training.")
                return None
            deadline_weeks = int(math.ceil(days_left / 7.0))
            distance_value = request.form.get("race_distance_type", "21.0975")
            distance = _form_float("race_custom_distance", 30.0) if distance_value == "custom" else float(distance_value)
            hours = (request.form.get("race_target_hours") or "").strip()
            minutes = (request.form.get("race_target_minutes") or "").strip()
            seconds = (request.form.get("race_target_seconds") or "").strip()
            time_note = ""
            if hours or minutes or seconds:
                h = int(hours) if hours else 0
                m = int(minutes) if minutes else 0
                s = int(seconds) if seconds else 0
                time_note = f" target time {h}:{m:02d}:{s:02d}"
            return Goal("distance_event", distance, "km", deadline_weeks, f"{goal_note}{time_note}".strip())

        return Goal("weekly_km", 20.0, "km/week", 8, goal_note)

    def _estimate_current_5k_seconds() -> int | None:
        distance_text = (request.form.get("current_run_distance") or "").strip()
        hours_text = (request.form.get("current_run_hours") or "").strip()
        minutes_text = (request.form.get("current_run_minutes") or "").strip()
        seconds_text = (request.form.get("current_run_seconds") or "").strip()
        if not distance_text or not (hours_text or minutes_text or seconds_text):
            return None
        try:
            distance = float(distance_text)
            total_seconds = (int(hours_text) if hours_text else 0) * 3600
            total_seconds += (int(minutes_text) if minutes_text else 0) * 60
            total_seconds += int(seconds_text) if seconds_text else 0
            if distance <= 0 or total_seconds <= 0:
                return None
            return int(total_seconds * math.pow(5.0 / distance, 1.06))
        except (ValueError, ZeroDivisionError):
            return None

    def _resolve_performance_focus_from_request() -> bool | None:
        return parse_bool_value(
            request.form.get("performance_focus")
            or request.form.get("goal_performance_focus")
            or request.form.get("goal_intent")
        )

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "POST":
            goal = _build_goal_from_form(request.form.get("goal_type", "race_plan"), (request.form.get("goal_note") or "").strip())
            if goal is None:
                return redirect(url_for("index"))

            explicit_focus = _resolve_performance_focus_from_request()
            if explicit_focus is not None:
                goal.performance_focus = explicit_focus

            preferences = Preferences(
                weekly_days=_form_int("weekly_days", 4),
                long_run_day=request.form.get("long_run_day", "Sun"),
                dislike_long_intervals=(request.form.get("dislike_long_intervals") == "on"),
                preferred_interval_seconds=_form_int("preferred_interval_seconds", 15),
                injury_risk=request.form.get("injury_risk", "normal"),
                max_minutes_per_session=_form_int("max_minutes", 50),
            )
            profile = UserProfile(
                name=(request.form.get("name") or "Runner").strip(),
                current_weekly_km=_form_float("current_weekly_km", 10.0),
                longest_run_km=_form_float("longest_run_km", 5.0),
                current_5k_time_sec=_estimate_current_5k_seconds(),
                preferences=preferences,
                goal=goal,
                wearable_hr=WearableHR(
                    hr_max=_parse_optional_int("hr_max"),
                    hr_rest=_parse_optional_int("hr_rest"),
                    hr_lthr=_parse_optional_int("hr_lthr"),
                ),
            )
            save_profile(profile)

            custom_name = (request.form.get("plan_name") or "").strip()
            if custom_name:
                session["custom_plan_name"] = custom_name

            user_id = get_user_id()
            today = dt.date.today().isoformat()
            if any(request.form.get(name) is not None for name in ["sleep_hours", "sleep_quality", "stress_level"]):
                sleep_hours_raw = request.form.get("sleep_hours")
                sleep_quality_raw = request.form.get("sleep_quality")
                stress_level_raw = request.form.get("stress_level")
                db.upsert_daily_recovery(
                    user_id=user_id,
                    date=today,
                    sleep_hours=float(sleep_hours_raw) if sleep_hours_raw else None,
                    sleep_quality=int(sleep_quality_raw) if sleep_quality_raw else None,
                    stress_level=int(stress_level_raw) if stress_level_raw else None,
                )
            db.upsert_profile_constraints(
                user_id=user_id,
                identity_type=request.form.get("identity_type") or None,
                max_session_min=preferences.max_minutes_per_session,
                allow_split=(request.form.get("allow_split") == "on"),
                preferred_days_per_week=preferences.weekly_days,
            )
            weekday = request.form.get("avail_weekday")
            if weekday is not None and str(weekday).strip() != "":
                db.set_weekly_availability(user_id, [{
                    "weekday": int(weekday),
                    "start_time": (request.form.get("avail_start_time") or "").strip() or None,
                    "end_time": (request.form.get("avail_end_time") or "").strip() or None,
                    "max_session_min": preferences.max_minutes_per_session,
                    "is_active": True,
                }])
            return redirect(url_for("generate_plan"))

        user_id = get_user_id()
        today = dt.date.today().isoformat()
        return render_template(
            "index.html",
            DAYS=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            constraints=db.get_profile_constraints(user_id) or {},
            availability_windows=db.get_weekly_availability(user_id) or [],
            today_recovery=db.get_daily_recovery(user_id, today) or {},
            force_feasibility_action=session.pop("show_force_feasibility_action", False),
        )

    def _auto_plan_metadata(goal: Goal) -> tuple[str, float, str, Optional[str]]:
        race_date = None
        if goal.goal_type == "weekly_km":
            name = f"Monthly {goal.target_value * 4.33:.0f}km" if goal.target_value > 100 else f"Weekly {goal.target_value:.0f}km"
            return name, goal.target_value, "km/week", race_date
        if goal.goal_type == "distance_event":
            distance = float(goal.target_value)
            if abs(distance - 21.0975) < 0.1:
                name = "Half Marathon"
            elif abs(distance - 42.195) < 0.1:
                name = "Marathon"
            elif distance >= 50:
                name = f"{distance:.0f}km Trail"
            else:
                name = f"{distance:.0f}km Distance Goal"
            if "target time" in goal.note:
                event_date = dt.date.today() + dt.timedelta(days=goal.deadline_weeks * 7)
                name = f"{name} Event ({event_date.strftime('%m/%d')})"
                race_date = event_date.isoformat()
            return name, goal.target_value, "km", race_date
        if goal.goal_type in {"time_5k", "time_event"}:
            distance = goal.target_distance_km or 5.0
            if abs(distance - 21.0975) < 0.1:
                distance_name = "Half Marathon"
            elif abs(distance - 42.195) < 0.1:
                distance_name = "Marathon"
            elif abs(distance - round(distance)) < 0.01:
                distance_name = f"{int(round(distance))}K"
            else:
                distance_name = f"{distance:g}K"
            name = f"{distance_name} Time Goal {format_time_seconds(goal.target_value)}"
            return name, goal.target_value, "sec", race_date
        return f"{goal.target_value:.0f}km Training Plan", goal.target_value, "km", race_date

    def _segment_minutes(segment) -> float:
        if segment.minutes:
            return float(segment.minutes)
        if segment.reps and segment.work_sec and segment.rest_sec:
            return float(segment.reps * (segment.work_sec + segment.rest_sec)) / 60.0
        return 0.0

    def _total_workout_minutes(workout: Workout) -> int:
        segment_total = sum(_segment_minutes(segment) for segment in workout.segments)
        if segment_total > 0:
            return int(round(segment_total))
        field_total = workout.warmup_minutes + workout.main_minutes + workout.cooldown_minutes
        return int(field_total or workout.planned_minutes)

    @app.route("/generate")
    def generate_plan():
        profile = load_profile()
        if not profile:
            flash("Please fill in your profile first.")
            return redirect(url_for("index"))

        gate_review = review_training_goal(profile)
        force_generation = request.args.get("force_feasibility") == "1"
        if gate_review.blocked:
            for issue in gate_review.blocking_issues:
                flash(issue.message)
            return redirect(url_for("index"))
        if gate_review.requires_confirmation and not force_generation:
            if gate_review.warning_issues:
                flash(gate_review.warning_issues[0].message)
            session["show_force_feasibility_action"] = True
            return redirect(url_for("index"))
        if gate_review.warning_issues:
            session.pop("show_force_feasibility_action", None)
            flash("High-risk override: " + gate_review.warning_issues[0].message)

        coach = SmartCoach(profile)
        ok, msg = coach.feasibility_hint()
        method = coach.zones.method
        hr_messages = {
            "lthr": "Heart-rate zones: using LTHR.",
            "hrr": "Heart-rate zones: using HRR.",
            "hrmax": "Heart-rate zones: using HRmax percentage.",
        }
        flash(("OK " if ok else "WARNING ") + msg)
        flash("HR " + hr_messages.get(method, "Not enough HR data: plan will use RPE/descriptions."))

        user_id = get_user_id()
        today = dt.date.today()
        week_start = get_week_start(today)
        week_logs = db.get_logs_by_week(user_id, week_start.isoformat())
        adjustment_params = None
        tid_context = None
        if week_logs:
            weekly_stats = analytics.aggregate_week(week_logs)
            weekly_loads = []
            for index in range(3, -1, -1):
                prior_week = (week_start - dt.timedelta(days=7 * index)).isoformat()
                weekly_loads.append(analytics.weekly_internal_load(db.get_logs_by_week(user_id, prior_week)))
            acwr_data = analytics.compute_acwr(weekly_loads)
            adjustment_params = adjuster.adjust_next_week_params(
                weekly_stats,
                {"injury_risk": profile.preferences.injury_risk, "weekly_days": profile.preferences.weekly_days},
                acwr_data,
            )
            tid_context = {
                "completion_rate": weekly_stats.get("completion_rate"),
                "avg_pain_score": weekly_stats.get("avg_pain_score"),
                "pain_ge3_count": weekly_stats.get("pain_ge3_count"),
                "acwr": acwr_data.get("acwr"),
            }

        plan = coach.generate_plan(start_date=today, tid_context=tid_context)
        plan_id = str(uuid.uuid4())[:8]
        auto_name, goal_value, goal_unit, race_date = _auto_plan_metadata(profile.goal)
        plan_name = session.pop("custom_plan_name", None) or auto_name

        conflict = db.check_plan_conflict(user_id=user_id, goal_type=profile.goal.goal_type, goal_value=goal_value, race_date=race_date)
        if conflict:
            flash(f"Plan conflict detected: existing plan {conflict['plan_name']}. Delete it before saving a new one.")
            return redirect(url_for("view_plans"))

        save_plan(plan, plan_id, plan_name, profile.goal.goal_type, goal_value, goal_unit, profile.goal.deadline_weeks, race_date)
        db.insert_plan_decision_log(
            user_id=user_id,
            plan_date=today.isoformat(),
            context_json={
                "profile": {
                    "current_weekly_km": profile.current_weekly_km,
                    "longest_run_km": profile.longest_run_km,
                    "weekly_days": profile.preferences.weekly_days,
                    "injury_risk": profile.preferences.injury_risk,
                    "goal_type": profile.goal.goal_type,
                    "deadline_weeks": profile.goal.deadline_weeks,
                },
                "tid_context": tid_context,
            },
            rules_json=adjustment_params or {},
            explanation=None,
        )
        session["new_plan_id"] = plan_id
        session["new_plan_name"] = plan_name
        return redirect(url_for("plan_created"))

    @app.route("/plan_created")
    def plan_created():
        plan_id = session.pop("new_plan_id", None)
        plan_name = session.pop("new_plan_name", None)
        if not plan_id or not plan_name:
            flash("No newly created plan was found.")
            return redirect(url_for("index"))
        return render_template("plan_created.html", plan_id=plan_id, plan_name=plan_name)

    @app.route("/plans")
    def view_plans():
        try:
            return render_template("plans.html", plans=db.get_all_plan_metadata(get_user_id()) or [])
        except Exception as exc:
            print(f"Error loading plans: {exc}")
            flash("Error loading plans. Please try again.")
            return render_template("plans.html", plans=[])

    @app.route("/plans/<plan_id>/activate")
    def activate_plan(plan_id: str):
        if db.set_active_plan(get_user_id(), plan_id):
            flash(f"Activated plan {plan_id}")
        else:
            flash("Activation failed: plan does not exist.")
        return redirect(url_for("view_plans"))

    @app.route("/plans/<plan_id>/delete")
    def delete_plan_route(plan_id: str):
        if db.delete_plan_by_id(get_user_id(), plan_id):
            flash("Plan deleted.")
        else:
            flash("Delete failed: plan does not exist.")
        return redirect(url_for("view_plans"))

    @app.route("/plan")
    @app.route("/plans/<plan_id>")
    def view_plan(plan_id: Optional[str] = None):
        user_id = get_user_id()
        if plan_id is None:
            plan_id = db.get_active_plan_id(user_id)
            if plan_id is None:
                flash("No active plan. Create or activate a plan first.")
                return redirect(url_for("view_plans"))

        current_plan_meta = _plan_metadata_for_id(plan_id)
        if current_plan_meta is None:
            flash("Plan does not exist.")
            return redirect(url_for("view_plans"))

        plan = load_plan(plan_id)
        if not plan:
            flash("Training plan was not found. Create a plan first.")
            return redirect(url_for("view_plans"))
        profile = load_profile()
        if not profile:
            return redirect(url_for("index"))

        log_map = {}
        all_logs_by_week = {}
        for week_index in range(plan.weeks):
            week_start_text = (plan.start_date + dt.timedelta(days=week_index * 7)).isoformat()
            week_logs = db.get_logs_by_week(user_id, week_start_text)
            all_logs_by_week[week_start_text] = week_logs
            for log in week_logs:
                log_map[log["workout_id"]] = log

        workouts_with_logs = [
            {"workout": workout, "log": log_map.get(workout.workout_id) if workout.workout_id else None}
            for workout in plan.workouts
        ]
        current_week_start = get_week_start(dt.date.today()).isoformat()
        current_week_stats = analytics.aggregate_week(all_logs_by_week.get(current_week_start, []))

        months = []
        for year, month in month_range(plan.start_date, plan.start_date + dt.timedelta(days=plan.weeks * 7 - 1)):
            month_start = dt.date(year, month, 1)
            _, days_in_month = calendar.monthrange(year, month)
            last_day = dt.date(year, month, days_in_month)
            day = month_start - dt.timedelta(days=month_start.weekday())
            weeks = []
            while True:
                week = []
                for _ in range(7):
                    day_workouts = [item for item in workouts_with_logs if item["workout"].date == day]
                    week.append({"date": day, "in_month": day.month == month, "workouts": day_workouts})
                    day += dt.timedelta(days=1)
                weeks.append(week)
                if day > last_day and day.weekday() == 0:
                    break
            months.append({"year": year, "month": month, "weeks": weeks})

        return render_template(
            "plan.html",
            plan=plan,
            profile=profile,
            months=months,
            training_stats=plan.get_training_stats(),
            progress_chart=plan.generate_progress_chart(),
            acwr_data=plan.calculate_acwr(),
            current_week_stats=current_week_stats,
            profile_summary=build_profile_summary(profile, current_plan_meta),
            profile_goal_summary=goal_summary(profile.goal),
            current_plan_meta=current_plan_meta,
        )

    @app.route("/reset")
    def reset():
        session.clear()
        flash("Session cleared. To delete plans, use the plans page.")
        return redirect(url_for("view_plans"))

    def find_workout_in_plans(user_id: int, workout_id: str, date: str) -> Optional[Dict[str, Any]]:
        workout_date = dt.date.fromisoformat(date)
        week_plan = db.get_plan(user_id, get_week_start(workout_date).isoformat())
        if not week_plan:
            return None
        for workout in week_plan.get("workouts", []):
            if workout.get("workout_id") == workout_id:
                return workout
        return None

    @app.route("/submit_feedback", methods=["POST"])
    def submit_feedback():
        try:
            if not request.is_json:
                return jsonify({"ok": False, "error": "Request must be JSON"}), 400
            data = request.get_json() or {}
            workout_id = data.get("workout_id")
            date = data.get("date")
            if not workout_id:
                return jsonify({"ok": False, "error": "Missing required field: workout_id"}), 400
            if not date:
                return jsonify({"ok": False, "error": "Missing required field: date"}), 400
            try:
                dt.date.fromisoformat(date)
            except ValueError:
                return jsonify({"ok": False, "error": "date must be ISO format, for example 2025-01-20"}), 400

            user_id = get_user_id()
            planned = find_workout_in_plans(user_id, workout_id, date)
            planned_json = ({key: value for key, value in planned.items() if key != "workout_id"} if planned else {"warning": f"No planned workout found for workout_id={workout_id}"})
            actual_json = {}
            for source, target, caster in [
                ("actual_duration_min", "duration_min", float),
                ("actual_distance_km", "distance_km", float),
                ("avg_hr", "avg_hr", int),
            ]:
                if data.get(source) is not None:
                    try:
                        actual_json[target] = caster(data.get(source))
                    except (ValueError, TypeError):
                        pass
            if data.get("notes"):
                actual_json["notes"] = str(data.get("notes")).strip()

            rpe = None
            rpe_raw = data.get("rpe")
            if rpe_raw is not None:
                try:
                    value = int(rpe_raw)
                    rpe = value if 1 <= value <= 10 else None
                except (ValueError, TypeError):
                    pass

            pain_score = None
            pain_score_raw = data.get("pain_score")
            if pain_score_raw is not None:
                try:
                    value = int(pain_score_raw)
                    pain_score = value if 0 <= value <= 10 else None
                except (ValueError, TypeError):
                    pass
            elif "injury" in data:
                injury_key = data.get("injury")
                pain_score = {"none": 0, "slight": 2, "moderate": 5, "severe": 8}.get(str(injury_key) if injury_key is not None else "")

            status = data.get("status", "completed")
            if status not in ["completed", "skipped", "partial", "missed"]:
                status = "completed"
            db.upsert_workout_log(
                user_id=user_id,
                workout_id=workout_id,
                date=date,
                planned_json=planned_json,
                actual_json=actual_json or None,
                status=status,
                rpe=rpe,
                pain_score=pain_score,
                pain_area=str(data.get("pain_area")).strip() if data.get("pain_area") else None,
            )
            return jsonify({"ok": True})
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return jsonify({"ok": False, "error": f"Server error: {exc}"}), 500

    @app.route("/export.ics")
    def export_ics():
        plan_id = request.args.get("plan_id") or None
        plan = load_plan(plan_id)
        if not plan:
            flash("No plan is available to export. Generate one first.")
            return redirect(url_for("index"))

        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//RunningCouch//EN"]
        now = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        for workout in plan.workouts:
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{workout.date.isoformat()}-{workout.kind}@runningcouch.local",
                f"DTSTAMP:{now}",
                f"DTSTART;VALUE=DATE:{workout.date.strftime('%Y%m%d')}",
                f"SUMMARY:{workout.summary}",
                f"DESCRIPTION:Workout={workout.kind}; Distance={workout.planned_km} km; Minutes={workout.planned_minutes}",
                "END:VEVENT",
            ])
        lines.append("END:VCALENDAR")
        response = make_response("\r\n".join(lines))
        response.headers["Content-Type"] = "text/calendar; charset=utf-8"
        response.headers["Content-Disposition"] = _download_disposition(f"{_plan_export_basename(plan_id)}.ics")
        return response

    @app.route("/export.csv")
    def export_csv():
        plan_id = request.args.get("plan_id") or None
        plan = load_plan(plan_id)
        profile = load_profile()
        if not plan:
            flash("No plan is available to export. Generate one first.")
            return redirect(url_for("index"))

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        for item in build_profile_summary(profile, _plan_metadata_for_id(plan_id)):
            writer.writerow([item["label"], item["value"]])
        writer.writerow([])
        writer.writerow(["date", "kind", "km", "planned_minutes", "total_segment_minutes", "summary", "segments"])
        for workout in plan.workouts:
            segment_texts = []
            for segment in workout.segments:
                parts = [segment.title]
                if segment.minutes:
                    parts.append(f"{segment.minutes}min")
                if segment.reps:
                    parts.append(f"{segment.reps}x{segment.work_sec or ''}/{segment.rest_sec or ''}")
                if segment.zone:
                    parts.append(segment.zone)
                if segment.note:
                    parts.append(segment.note)
                segment_texts.append(" ".join(filter(None, parts)))
            writer.writerow([
                workout.date.isoformat(),
                workout.kind,
                workout.planned_km,
                workout.planned_minutes,
                _total_workout_minutes(workout),
                workout.summary,
                " | ".join(segment_texts),
            ])

        response = make_response("\ufeff" + buffer.getvalue())
        response.headers["Content-Type"] = "text/csv; charset=utf-8-sig"
        response.headers["Content-Disposition"] = _download_disposition(f"{_plan_export_basename(plan_id)}.csv")
        return response

    @app.route("/vue", defaults={"path": ""})
    @app.route("/vue/<path:path>")
    @app.route("/app", defaults={"path": ""})
    @app.route("/app/<path:path>")
    def vue_app(path: str = ""):
        if not frontend_dist_dir.exists():
            return "Vue build not found. Run `cd frontend && npm.cmd run build` first.", 404
        if path and (frontend_dist_dir / path).is_file():
            return send_from_directory(frontend_dist_dir, path)
        if not (frontend_dist_dir / "index.html").is_file():
            return "Vue build index.html not found. Run `cd frontend && npm.cmd run build` first.", 404
        return send_from_directory(frontend_dist_dir, "index.html")
