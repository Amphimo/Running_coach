from __future__ import annotations

import datetime as dt

from flask import Blueprint, jsonify, request

from database import db
from web.api_helpers import get_user_id


performance_bp = Blueprint("performance_api", __name__)


@performance_bp.route("/api/performance", methods=["GET", "POST"])
def api_performance():
    user_id = get_user_id()

    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闇€瑕?JSON"}), 400

        data = request.get_json() or {}
        distance_km = data.get("distance_km")
        time_seconds = data.get("time_seconds")

        if not distance_km or not time_seconds:
            return jsonify({"ok": False, "error": "缂哄皯蹇呴渶瀛楁锛歞istance_km, time_seconds"}), 400

        try:
            distance_km = float(distance_km)
            time_seconds = int(time_seconds)

            if distance_km <= 0 or time_seconds <= 0:
                return jsonify({"ok": False, "error": "璺濈鍜屾椂闂村繀椤诲ぇ浜?0"}), 400
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "distance_km 鎴?time_seconds 鏍煎紡閿欒"}), 400

        performance_date = data.get("performance_date", dt.date.today().isoformat())
        source = data.get("source", "training")
        reliability = float(data.get("reliability", 1.0))
        avg_hr = data.get("avg_hr")
        notes = data.get("notes")

        perf_id = db.insert_performance(
            user_id=user_id,
            distance_km=distance_km,
            time_seconds=time_seconds,
            performance_date=performance_date,
            source=source,
            reliability=reliability,
            avg_hr=avg_hr,
            notes=notes
        )

        capability_summary = db.get_capability_summary(user_id)

        return jsonify({
            "ok": True,
            "id": perf_id,
            "capability_summary": capability_summary
        })

    limit = int(request.args.get("limit", 10))
    performances = db.get_recent_performances(user_id, limit)

    return jsonify({
        "ok": True,
        "data": performances,
        "count": len(performances)
    })
