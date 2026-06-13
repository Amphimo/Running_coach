from __future__ import annotations

from flask import Blueprint, jsonify, request

from coach.feasibility_gate import GATE_NEEDS_CONFIRMATION, GATE_NOT_FEASIBLE, review_training_goal
from coach.preview_service import build_preview_response_for_profile
from web.api_helpers import get_user_id, load_profile_from_db, profile_from_v2_payload


preview_bp = Blueprint("preview_api", __name__)


@preview_bp.route("/api/v2/preview", methods=["GET", "POST"])
def api_v2_preview():
    payload = request.get_json(silent=True) if request.method == "POST" else None
    payload = payload or {}

    try:
        # Ensure session user exists even when a complete POST profile is supplied.
        get_user_id()
        profile_payload = payload.get("profile")
        profile = (
            profile_from_v2_payload(profile_payload)
            if isinstance(profile_payload, dict)
            else load_profile_from_db()
        )
        if profile is None:
            return jsonify({
                "ok": False,
                "error": "No profile available. Save a profile first or POST a profile payload.",
            }), 400

        gate_review = review_training_goal(profile)
        force_generation = bool(payload.get("force") or payload.get("force_generation"))
        if gate_review.blocked:
            return jsonify({
                "ok": False,
                "code": GATE_NOT_FEASIBLE,
                "error": "Goal and current capacity are not compatible.",
                "review": gate_review.to_dict(),
            }), 422
        if gate_review.requires_confirmation and not force_generation:
            return jsonify({
                "ok": False,
                "code": GATE_NEEDS_CONFIRMATION,
                "error": "Goal requires explicit confirmation before generating a high-risk preview.",
                "review": gate_review.to_dict(),
            }), 409

        weeks_raw = payload.get("weeks") or request.args.get("weeks") or profile.goal.deadline_weeks or 8
        weeks = max(1, int(weeks_raw))

        response = build_preview_response_for_profile(profile, weeks=weeks)
        if gate_review.warning_issues:
            response.setdefault("warnings", [])
            response["warnings"] = list(dict.fromkeys(
                [issue.message for issue in gate_review.warning_issues] + response["warnings"]
            ))

        return jsonify({
            "ok": True,
            "preview": response,
            "review": gate_review.to_dict(),
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc),
        }), 500
