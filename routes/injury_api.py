from __future__ import annotations

import datetime as dt

from flask import Blueprint, jsonify, request

from database import db
from web.api_helpers import get_user_id


injury_bp = Blueprint("injury_api", __name__)


@injury_bp.route("/api/injury", methods=["GET", "POST"])
def api_injury():
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闇€瑕?JSON"}), 400
        data = request.get_json() or {}
        start_date = data.get("start_date") or dt.date.today().isoformat()
        try:
            dt.date.fromisoformat(start_date)
        except ValueError:
            return jsonify({"ok": False, "error": "start_date 鏍煎紡搴斾负 ISO"}), 400
        pk = db.insert_injury_status(
            user_id=user_id,
            start_date=start_date,
            injury_type=data.get("injury_type"),
            severity=data.get("severity"),
            allow_run=bool(data.get("allow_run")),
            rehab_goal=data.get("rehab_goal"),
            notes=data.get("notes"),
            end_date=data.get("end_date"),
        )
        return jsonify({"ok": True, "id": pk})

    active_only = request.args.get("active_only", "true").lower() != "false"
    rows = db.get_injury_statuses(user_id, active_only=active_only)
    return jsonify({"ok": True, "data": rows})
