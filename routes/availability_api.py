from __future__ import annotations

from flask import Blueprint, jsonify, request

from database import db
from web.api_helpers import get_user_id


availability_bp = Blueprint("availability_api", __name__)


@availability_bp.route("/api/availability", methods=["GET", "POST"])
def api_availability():
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "闇€瑕?JSON"}), 400
        data = request.get_json() or {}
        constraints = data.get("constraints") or {}
        db.upsert_profile_constraints(
            user_id=user_id,
            identity_type=constraints.get("identity_type"),
            max_session_min=constraints.get("max_session_min"),
            allow_split=bool(constraints.get("allow_split")),
            preferred_days_per_week=constraints.get("preferred_days_per_week"),
        )
        windows = data.get("windows")
        if windows is not None:
            db.set_weekly_availability(user_id, windows)
        return jsonify({"ok": True})

    constraints = db.get_profile_constraints(user_id)
    windows = db.get_weekly_availability(user_id)
    return jsonify({"ok": True, "constraints": constraints, "windows": windows})
