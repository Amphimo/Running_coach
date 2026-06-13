from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from coach.plan_engine import UserProfile


GATE_OK = "OK"
GATE_NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
GATE_NOT_FEASIBLE = "NOT_FEASIBLE"


@dataclass(frozen=True)
class GateIssue:
    code: str
    severity: str
    message: str
    fields: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "fields": list(self.fields),
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class GateReview:
    status: str
    blocking_issues: list[GateIssue] = field(default_factory=list)
    warning_issues: list[GateIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == GATE_OK

    @property
    def requires_confirmation(self) -> bool:
        return self.status == GATE_NEEDS_CONFIRMATION

    @property
    def blocked(self) -> bool:
        return self.status == GATE_NOT_FEASIBLE

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "blocking_issues": [issue.to_dict() for issue in self.blocking_issues],
            "warning_issues": [issue.to_dict() for issue in self.warning_issues],
        }


@dataclass(frozen=True)
class DistanceRequirement:
    min_distance_km: float
    min_weekly_km: float
    min_long_run_km: float


@dataclass(frozen=True)
class FeasibilityGateConfig:
    distance_requirements: tuple[DistanceRequirement, ...] = (
        DistanceRequirement(100.0, 50.0, 30.0),
        DistanceRequirement(50.0, 35.0, 18.0),
        DistanceRequirement(42.195, 20.0, 12.0),
        DistanceRequirement(21.0975, 12.0, 8.0),
        DistanceRequirement(10.0, 5.0, 3.0),
    )
    max_target_time_improvement_ratio: float = 0.75
    min_current_5k_time_sec: float = 720.0
    max_current_5k_time_sec: float = 7200.0
    absolute_min_pace_sec_per_km: float = 150.0
    marathon_min_pace_sec_per_km: float = 180.0


DEFAULT_GATE_CONFIG = FeasibilityGateConfig()


def review_training_goal(
    profile: UserProfile,
    config: FeasibilityGateConfig = DEFAULT_GATE_CONFIG,
) -> GateReview:
    """Classify goal/profile mismatches before plan generation.

    Distance and volume mismatches are hard gates. Aggressive time goals are
    warnings because speed goals can be intentionally pursued over time.
    """

    blocking_issues = _review_current_performance(profile, config)
    blocking_issues.extend(_review_distance_requirements(profile, config))
    warning_issues = _review_time_goal(profile, config)

    if blocking_issues:
        status = GATE_NOT_FEASIBLE
    elif warning_issues:
        status = GATE_NEEDS_CONFIRMATION
    else:
        status = GATE_OK

    return GateReview(
        status=status,
        blocking_issues=blocking_issues,
        warning_issues=warning_issues,
    )


def _review_current_performance(
    profile: UserProfile,
    config: FeasibilityGateConfig,
) -> list[GateIssue]:
    current_5k_seconds = profile.current_5k_time_sec
    if current_5k_seconds is None:
        return []

    current_5k_seconds = _safe_float(current_5k_seconds)
    if current_5k_seconds <= 0:
        return []

    if config.min_current_5k_time_sec <= current_5k_seconds <= config.max_current_5k_time_sec:
        return []

    return [GateIssue(
        code="CURRENT_5K_TIME_OUT_OF_RANGE",
        severity="blocking",
        fields=["current_5k_time_sec"],
        message=(
            f"当前 5K 成绩 {_format_duration(current_5k_seconds)} 超出系统可接受范围。"
            f"请填写 { _format_duration(config.min_current_5k_time_sec) } 到 "
            f"{ _format_duration(config.max_current_5k_time_sec) } 之间的真实成绩，或留空。"
        ),
        details={
            "current_5k_time_sec": round(current_5k_seconds),
            "min_current_5k_time_sec": config.min_current_5k_time_sec,
            "max_current_5k_time_sec": config.max_current_5k_time_sec,
        },
    )]


def _review_distance_requirements(
    profile: UserProfile,
    config: FeasibilityGateConfig,
) -> list[GateIssue]:
    target_distance = _target_distance_km(profile)
    if target_distance is None:
        return []

    requirement = _requirement_for_distance(target_distance, config)
    if requirement is None:
        return []

    issues = []
    current_weekly_km = _safe_float(profile.current_weekly_km)
    longest_run_km = _safe_float(profile.longest_run_km)

    if current_weekly_km < requirement.min_weekly_km:
        issues.append(GateIssue(
            code="WEEKLY_VOLUME_BELOW_DISTANCE_GATE",
            severity="blocking",
            fields=["current_weekly_km", "goal_distance_km"],
            message=(
                f"以您当前每周 {current_weekly_km:g} km 的跑量，无法安全/有效地完成 "
                f"{target_distance:g} km 目标备战。请先提高当前周跑量，或降低目标距离。"
            ),
            details={
                "current_weekly_km": current_weekly_km,
                "required_weekly_km": requirement.min_weekly_km,
                "target_distance_km": target_distance,
            },
        ))

    if longest_run_km < requirement.min_long_run_km:
        issues.append(GateIssue(
            code="LONG_RUN_BELOW_DISTANCE_GATE",
            severity="blocking",
            fields=["longest_run_km", "goal_distance_km"],
            message=(
                f"目标距离 {target_distance:g} km 需要近期最长跑至少约 "
                f"{requirement.min_long_run_km:g} km；当前最长跑为 {longest_run_km:g} km。"
            ),
            details={
                "longest_run_km": longest_run_km,
                "required_long_run_km": requirement.min_long_run_km,
                "target_distance_km": target_distance,
            },
        ))

    return issues


def _review_time_goal(
    profile: UserProfile,
    config: FeasibilityGateConfig,
) -> list[GateIssue]:
    goal = profile.goal
    if goal.goal_type not in {"time_5k", "time_event"}:
        return []

    target_distance = _target_distance_km(profile)
    target_seconds = _safe_float(goal.target_value)
    if target_distance is None or target_distance <= 0 or target_seconds <= 0:
        return []

    warnings = []
    target_pace = target_seconds / target_distance
    absolute_pace_floor = (
        config.marathon_min_pace_sec_per_km
        if target_distance >= 42.0
        else config.absolute_min_pace_sec_per_km
    )
    if target_pace < absolute_pace_floor:
        warnings.append(_time_warning(
            code="TARGET_PACE_BEYOND_ABSOLUTE_RANGE",
            target_distance=target_distance,
            target_seconds=target_seconds,
            target_pace=target_pace,
            details={"absolute_min_pace_sec_per_km": absolute_pace_floor},
        ))

    current_5k_seconds = profile.current_5k_time_sec
    if current_5k_seconds and current_5k_seconds > 0:
        predicted_seconds = float(current_5k_seconds) * math.pow(target_distance / 5.0, 1.06)
        if target_seconds < predicted_seconds * config.max_target_time_improvement_ratio:
            warnings.append(_time_warning(
                code="TARGET_TIME_TOO_FAST_FOR_CURRENT_PERFORMANCE",
                target_distance=target_distance,
                target_seconds=target_seconds,
                target_pace=target_pace,
                details={
                    "current_5k_time_sec": int(current_5k_seconds),
                    "predicted_time_sec": round(predicted_seconds),
                    "max_target_time_improvement_ratio": config.max_target_time_improvement_ratio,
                },
            ))

    return warnings


def _time_warning(
    code: str,
    target_distance: float,
    target_seconds: float,
    target_pace: float,
    details: dict[str, Any],
) -> GateIssue:
    return GateIssue(
        code=code,
        severity="warning",
        fields=["target_time", "goal_distance_km"],
        message=(
            f"您当前的目标配速约为 {_format_pace(target_pace)}/km，"
            f"对于 {target_distance:g} km 目标远超合理范围。可以继续生成，但计划会非常激进，风险较高。"
        ),
        details={
            "target_distance_km": target_distance,
            "target_time_sec": round(target_seconds),
            "target_pace_sec_per_km": round(target_pace, 1),
            **details,
        },
    )


def _target_distance_km(profile: UserProfile) -> float | None:
    goal = profile.goal
    if goal.goal_type == "weekly_km":
        return None
    if goal.target_distance_km is not None:
        return _safe_float(goal.target_distance_km)
    if goal.goal_type in {"distance_event", "race_plan"}:
        return _safe_float(goal.target_value)
    if goal.goal_type == "time_5k":
        return 5.0
    return None


def _requirement_for_distance(
    target_distance: float,
    config: FeasibilityGateConfig,
) -> DistanceRequirement | None:
    eligible = [
        requirement
        for requirement in config.distance_requirements
        if target_distance >= requirement.min_distance_km
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda item: item.min_distance_km)


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _format_pace(seconds_per_km: float) -> str:
    minutes, seconds = divmod(max(0, int(round(seconds_per_km))), 60)
    return f"{minutes}:{seconds:02d}"


def _format_duration(total_seconds: float) -> str:
    total_seconds = max(0, int(round(total_seconds)))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"
