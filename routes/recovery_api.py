from __future__ import annotations

import datetime as dt

from flask import Blueprint, jsonify, request

from database import db
from web.api_helpers import get_user_id


recovery_bp = Blueprint("recovery_api", __name__)


@recovery_bp.route("/api/recovery", methods=["GET", "POST"])
def api_recovery():
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闇€瑕?JSON"}), 400
        data = request.get_json() or {}
        date = data.get("date") or dt.date.today().isoformat()
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            return jsonify({"ok": False, "error": "date 鏍煎紡搴斾负 ISO"}), 400
        db.upsert_daily_recovery(
            user_id=user_id,
            date=date,
            sleep_hours=data.get("sleep_hours") if "sleep_hours" in data else None,
            sleep_quality=data.get("sleep_quality") if "sleep_quality" in data else None,
            stress_level=data.get("stress_level") if "stress_level" in data else None,
            fatigue_level=data.get("fatigue_level") if "fatigue_level" in data else None,
            energy_availability=data.get("energy_availability") if "energy_availability" in data else None,
            mood=data.get("mood") if "mood" in data else None,
            soreness=data.get("soreness") if "soreness" in data else None,
            notes=data.get("notes") or None,
        )
        return jsonify({"ok": True, "date": date})

    date = request.args.get("date")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if date:
        rec = db.get_daily_recovery(user_id, date)
        return jsonify({"ok": True, "data": rec})
    if start_date and end_date:
        recs = db.get_daily_recovery_range(user_id, start_date, end_date)
        return jsonify({"ok": True, "data": recs})
    today = dt.date.today().isoformat()
    rec = db.get_daily_recovery(user_id, today)
    return jsonify({"ok": True, "data": rec})
