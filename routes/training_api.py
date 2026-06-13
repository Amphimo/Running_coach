from __future__ import annotations

import datetime as dt
from typing import Any, Dict

from flask import Blueprint, jsonify, request

from coach import analytics
from coach.goal_driven_planner import generate_plan_8_weeks
from database import db
from web.api_helpers import get_user_id


training_bp = Blueprint("training_api", __name__)


@training_bp.route("/api/session", methods=["GET", "POST"])
def api_session():
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闂団偓鐟?JSON"}), 400
        data = request.get_json() or {}
        date = data.get("date") or dt.date.today().isoformat()
        activity_type = data.get("activity_type") or "run"
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            return jsonify({"ok": False, "error": "date 閺嶇厧绱℃惔鏂捐礋 ISO"}), 400
        pk = db.insert_training_session(
            user_id=user_id,
            date=date,
            activity_type=activity_type,
            distance_km=data.get("distance_km"),
            duration_min=data.get("duration_min"),
            rpe=data.get("rpe"),
            avg_hr=data.get("avg_hr"),
            notes=data.get("notes"),
            source=data.get("source"),
        )
        return jsonify({"ok": True, "id": pk})

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    rows = db.get_training_sessions(user_id, start_date=start_date, end_date=end_date)
    return jsonify({"ok": True, "data": rows})


@training_bp.route("/api/training_log", methods=["GET", "POST"])
def api_training_log():
    user_id = get_user_id()

    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闂団偓鐟?JSON"}), 400

        data = request.get_json() or {}
        distance_km = data.get("distance_km")
        duration_min = data.get("duration_min")

        if not distance_km or not duration_min:
            return jsonify({"ok": False, "error": "Missing required fields: distance_km, duration_min"}), 400

        try:
            distance_km = float(distance_km)
            duration_min = float(duration_min)

            if distance_km <= 0 or duration_min <= 0:
                return jsonify({"ok": False, "error": "distance_km and duration_min must be greater than 0"}), 400
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "Invalid distance_km or duration_min"}), 400

        training_date = data.get("training_date", dt.date.today().isoformat())
        rpe = data.get("rpe")
        avg_hr = data.get("avg_hr")
        pain_score = int(data.get("pain_score", 0))
        pain_area = data.get("pain_area")
        notes = data.get("notes")

        log_id = db.insert_training_log(
            user_id=user_id,
            training_date=training_date,
            distance_km=distance_km,
            duration_min=duration_min,
            rpe=rpe,
            avg_hr=avg_hr,
            pain_score=pain_score,
            pain_area=pain_area,
            notes=notes,
            source='manual'
        )

        session_load = analytics.compute_session_load(rpe, duration_min)
        avg_pace_sec = (duration_min * 60) / distance_km
        avg_pace_str = f"{int(avg_pace_sec // 60)}:{int(avg_pace_sec % 60):02d}/km"

        intensity_category = None
        if rpe:
            if rpe <= 4:
                intensity_category = 'low'
            elif rpe <= 6:
                intensity_category = 'moderate'
            else:
                intensity_category = 'high'

        return jsonify({
            "ok": True,
            "id": log_id,
            "session_load": session_load,
            "intensity_category": intensity_category,
            "avg_pace": avg_pace_str
        })

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    if not start_date or not end_date:
        end_date = dt.date.today().isoformat()
        start_date = (dt.date.today() - dt.timedelta(days=30)).isoformat()

    logs = db.get_training_logs_range(user_id, start_date, end_date)

    return jsonify({
        "ok": True,
        "data": logs,
        "count": len(logs)
    })


@training_bp.route("/api/plan/generate", methods=["POST", "GET"])
def api_plan_generate():
    user_id = get_user_id()

    if request.method == "POST" and request.is_json:
        data = request.get_json() or {}
    else:
        data = request.args

    goal_distance_km = data.get("goal_distance_km")
    if goal_distance_km is None:
        return jsonify({"ok": False, "error": "Missing goal_distance_km: 5 | 10 | 21.0975 | 42.195"}), 400
    try:
        goal_distance_km = float(goal_distance_km)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "goal_distance_km must be numeric"}), 400

    weekly_days = int(data.get("weekly_days", 4))
    use_training_history = data.get("use_training_history", True) if data.get("use_training_history") is not False else True
    target_time_sec = data.get("target_time_sec")
    if target_time_sec is not None:
        try:
            target_time_sec = float(target_time_sec)
        except (TypeError, ValueError):
            target_time_sec = None

    training_logs = []
    if use_training_history:
        end_date = dt.date.today().isoformat()
        start_date = (dt.date.today() - dt.timedelta(days=56)).isoformat()
        rows = db.get_training_logs_range(user_id, start_date, end_date)
        for row in rows:
            training_logs.append({
                "distance_km": row.get("distance_km"),
                "duration_min": row.get("duration_min"),
                "rpe": row.get("rpe"),
                "avg_hr": row.get("avg_hr"),
                "pain_score": row.get("pain_score", 0),
            })

    try:
        weeks, overall_explanation = generate_plan_8_weeks(
            goal_distance_km=goal_distance_km,
            training_logs=training_logs,
            weekly_days=weekly_days,
            target_time_sec=target_time_sec,
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    def workout_to_dict(w):
        return {
            "day": w.day,
            "workout_type": w.workout_type.value if hasattr(w.workout_type, "value") else str(w.workout_type),
            "distance_km": round(w.distance_km, 1),
            "duration_min": w.duration_min,
            "intensity_zone": w.intensity_zone,
            "description": w.description,
            "purpose": w.purpose,
            "rpe_target": w.rpe_target,
            "pace_guidance": w.pace_guidance,
        }

    weeks_json = []
    for wp in weeks:
        weeks_json.append({
            "week_number": wp.week_number,
            "phase": wp.phase,
            "total_distance_km": wp.total_distance_km,
            "total_duration_min": wp.total_duration_min,
            "expected_low_intensity_percent": wp.expected_low_intensity_percent,
            "expected_high_intensity_percent": wp.expected_high_intensity_percent,
            "explanation": wp.explanation,
            "risk_notes": wp.risk_notes or [],
            "workouts": [workout_to_dict(w) for w in wp.workouts],
        })

    return jsonify({
        "ok": True,
        "overall_explanation": overall_explanation,
        "weeks": weeks_json,
    })


@training_bp.route("/api/weekly_stats", methods=["GET"])
def api_weekly_stats():
    user_id = get_user_id()

    end_date_str = request.args.get("end_date", dt.date.today().isoformat())
    num_weeks = int(request.args.get("num_weeks", 4))

    try:
        end_date = dt.date.fromisoformat(end_date_str)
    except ValueError:
        return jsonify({"ok": False, "error": "end_date 閺嶇厧绱￠柨娆掝嚖"}), 400

    weekly_stats = []
    weekly_loads = []
    total_sessions = 0
    total_distance = 0.0
    completion_rates = []

    for i in range(num_weeks - 1, -1, -1):
        week_end = end_date - dt.timedelta(days=i * 7)
        week_start = week_end - dt.timedelta(days=6)

        days_since_monday = week_start.weekday()
        week_start = week_start - dt.timedelta(days=days_since_monday)
        week_end = week_start + dt.timedelta(days=6)

        logs = db.get_weekly_training_logs(user_id, week_start.isoformat())

        if logs:
            week_total_distance = sum(log['distance_km'] for log in logs if log['distance_km'])
            week_total_duration = sum(log['duration_min'] for log in logs if log['duration_min'])
            week_total_load = sum(log['session_load'] for log in logs if log['session_load'])

            pain_incidents = sum(1 for log in logs if log.get('pain_score', 0) >= 3)
            pain_scores = [log['pain_score'] for log in logs if log.get('pain_score') is not None]
            avg_pain = sum(pain_scores) / len(pain_scores) if pain_scores else 0

            intensity_dist = analytics.compute_intensity_distribution(logs)

            weekly_stats.append({
                'week_start': week_start.isoformat(),
                'week_end': week_end.isoformat(),
                'total_distance_km': round(week_total_distance, 1),
                'total_duration_min': round(week_total_duration, 1),
                'total_load': round(week_total_load, 1),
                'intensity_distribution': {
                    'low_percent': intensity_dist['low_percent'],
                    'moderate_percent': intensity_dist['moderate_percent'],
                    'high_percent': intensity_dist['high_percent']
                },
                'completed_sessions': len(logs),
                'avg_pain_score': round(avg_pain, 1) if avg_pain > 0 else 0,
                'pain_incidents': pain_incidents
            })

            weekly_loads.append(week_total_load)
            total_sessions += len(logs)
            total_distance += week_total_distance
            if len(logs) > 0:
                completion_rates.append(1.0)
        else:
            weekly_stats.append({
                'week_start': week_start.isoformat(),
                'week_end': week_end.isoformat(),
                'total_distance_km': 0,
                'total_duration_min': 0,
                'total_load': 0,
                'intensity_distribution': {'low_percent': 0, 'moderate_percent': 0, 'high_percent': 0},
                'completed_sessions': 0,
                'avg_pain_score': 0,
                'pain_incidents': 0
            })
            weekly_loads.append(0)

    acwr_data_raw = analytics.compute_acwr(weekly_loads)
    acwr_data: Dict[str, Any] = dict(acwr_data_raw)

    acwr_value = acwr_data['acwr']
    if acwr_value < 0.8:
        risk_level = 'low'
    elif acwr_value <= 1.3:
        risk_level = 'moderate'
    elif acwr_value <= 1.5:
        risk_level = 'high'
    else:
        risk_level = 'very_high'

    acwr_data["risk_level"] = risk_level

    if weekly_stats:
        avg_completion = sum(completion_rates) / len(completion_rates) if completion_rates else 0
        avg_low = sum(w['intensity_distribution']['low_percent'] for w in weekly_stats) / len(weekly_stats)
        avg_mod = sum(w['intensity_distribution']['moderate_percent'] for w in weekly_stats) / len(weekly_stats)
        avg_high = sum(w['intensity_distribution']['high_percent'] for w in weekly_stats) / len(weekly_stats)
    else:
        avg_completion = 0
        avg_low = avg_mod = avg_high = 0

    summary = {
        'avg_completion_rate': round(avg_completion, 2),
        'total_sessions': total_sessions,
        'total_distance_km': round(total_distance, 1),
        'avg_intensity_distribution': {
            'low': round(avg_low, 1),
            'moderate': round(avg_mod, 1),
            'high': round(avg_high, 1)
        }
    }

    return jsonify({
        "ok": True,
        "weeks": weekly_stats,
        "acwr": acwr_data,
        "summary": summary
    })
