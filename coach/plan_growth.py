# -*- coding: utf-8 -*-
"""周跑量与长跑目标增长曲线。请以 UTF-8 保存本文件。"""
from .models import Goal
from .plan_utils import clamp


def risk_rate(risk: str) -> float:
    if risk == "high":
        return 0.03
    if risk == "low":
        return 0.08
    return 0.06


def _time_goal_distance_km(g: Goal) -> float:
    """Resolve target distance for time-goal plans."""
    if g.goal_type == "time_event" and g.target_distance_km and g.target_distance_km > 0:
        return float(g.target_distance_km)
    return 5.0


def weekly_target_km(base_weekly: float, wk: int, g: Goal, rate: float) -> float:
    if g.goal_type == "weekly_km":
        target = max(5.0, g.target_value)
        t = wk / max(1, g.deadline_weeks)
        weekly = base_weekly + (target - base_weekly) * t
        max_allowed = base_weekly * ((1 + rate) ** (wk - 1))
        return min(weekly, max_allowed)

    if g.goal_type == "distance_event":
        target_weekly = max(base_weekly, g.target_value * 2.5)
        t = wk / max(1, g.deadline_weeks)
        weekly = base_weekly + (target_weekly - base_weekly) * t
        max_allowed = base_weekly * ((1 + rate) ** (wk - 1))
        return min(weekly, max_allowed)

    if g.goal_type in ("time_5k", "time_event"):
        goal_distance = _time_goal_distance_km(g)

        # Keep legacy short-distance progression for 5K time goals.
        if goal_distance <= 5.5:
            exponential = base_weekly * ((1 + rate) ** (wk - 1))
            max_multiplier = 1.5 if rate <= 0.03 else (1.7 if rate <= 0.06 else 1.8)
            max_allowed = base_weekly * max_multiplier
            return min(exponential, max_allowed)

        # Distance-aware weekly volume targets for non-5K time goals.
        effective_rate = clamp(rate + 0.02, 0.05, 0.10)
        if goal_distance <= 11.0:
            target_weekly = max(base_weekly, goal_distance * 3.5)
            min_floor = goal_distance * 2.6
        elif goal_distance <= 22.0:
            target_weekly = max(base_weekly, goal_distance * 2.8)
            min_floor = goal_distance * 1.8
        else:
            target_weekly = max(base_weekly, goal_distance * 2.4)
            min_floor = goal_distance * 1.4

        t = wk / max(1, g.deadline_weeks)
        weekly = base_weekly + (target_weekly - base_weekly) * t
        max_allowed = base_weekly * ((1 + effective_rate) ** (wk - 1))
        return max(min_floor, min(weekly, max_allowed))

    return base_weekly * ((1 + rate) ** (wk - 1))


def long_run_target(base_lr: float, weekly_target: float, wk: int, g: Goal, rate: float) -> float:
    if g.goal_type == "distance_event":
        lr_target = min(g.target_value * 0.8, weekly_target * 0.45)
        t = wk / max(1, g.deadline_weeks)
        lr = base_lr + (lr_target - base_lr) * t
        if wk == 1:
            lr = max(base_lr, lr)
        return min(lr, lr_target)

    if g.goal_type in ("time_5k", "time_event"):
        goal_distance = _time_goal_distance_km(g)

        if goal_distance <= 5.5:
            lr_target = weekly_target * 0.35
            max_allowed = base_lr * ((1 + clamp(rate, 0.03, 0.08)) ** (wk - 1))
            return min(lr_target, max_allowed)

        if goal_distance <= 11.0:
            # 10K time-goal: progress toward ~12-16km long runs.
            desired_lr = clamp(goal_distance * 1.5, 12.0, 16.0)
            lr_target = min(desired_lr, weekly_target * 0.55)
        elif goal_distance <= 22.0:
            desired_lr = clamp(goal_distance * 1.0, 16.0, 24.0)
            lr_target = min(desired_lr, weekly_target * 0.50)
        else:
            desired_lr = clamp(goal_distance * 0.8, 24.0, 35.0)
            lr_target = min(desired_lr, weekly_target * 0.45)

        # Let long run ramp a bit earlier for time-goal plans.
        t = clamp((wk / max(1, g.deadline_weeks)) * 1.25, 0.0, 1.0)
        lr = base_lr + (lr_target - base_lr) * t
        if wk == 1:
            lr = max(base_lr, lr)
        return min(lr, lr_target)

    lr = weekly_target * 0.35
    max_allowed = base_lr * ((1 + clamp(rate, 0.03, 0.08)) ** (wk - 1))
    return min(lr, max_allowed)
