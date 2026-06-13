# -*- coding: utf-8 -*-
"""训练计划生成（SmartCoach）。文件请始终以 UTF-8 保存，避免中文注释在 GBK 环境下乱码。"""
from __future__ import annotations

import datetime as dt
import math
from typing import Dict, List, Optional, Tuple

from .debug_tools import audit_training_plan
from .hr_zones import compute_hr_zones, zone_hr_text
from .models import (
    AUDIT_TYPE_MAP,
    DEFAULT_WORKOUT_CONFIGS,
    Goal,
    GoalDistribution,
    HRZones,
    Preferences,
    Segment,
    TrainingPlan,
    UserProfile,
    WearableHR,
    Workout,
    WorkoutType,
    WORKOUT_INTENSITY_MAP,
    format_pace,
    get_goal_distribution,
)
from .plan_growth import long_run_target, risk_rate, weekly_target_km
from .plan_schedule import choose_run_days, next_weekday
from .plan_utils import DAYS, clamp

__all__ = [
    "Goal",
    "WearableHR",
    "Preferences",
    "UserProfile",
    "Segment",
    "Workout",
    "TrainingPlan",
    "WorkoutType",
    "SmartCoach",
    "DAYS",
    "clamp",
]


class SmartCoach:
    def __init__(self, profile: UserProfile):
        self.profile = profile
        self.zones = compute_hr_zones(profile.wearable_hr)

    def get_novice_tips(self) -> List[str]:
        tips = [
            "建议步频保持在舒适范围，减少过度跨步。",
            "先把连续跑时间稳定住，再追求速度。",
            "每次跑后做短时间拉伸和放松。",
        ]
        if self.profile.current_weekly_km < 5:
            tips.append("周跑量增长尽量控制在 10% 左右。")
        if self.profile.longest_run_km < 3:
            tips.append("优先把连续跑到 30 分钟作为阶段目标。")
        return tips

    def feasibility_hint(self) -> Tuple[bool, str]:
        g = self.profile.goal
        weeks = g.deadline_weeks
        base = max(1.0, self.profile.current_weekly_km)
        goal_distance = self._resolve_goal_distance_km(g)

        if g.goal_type == "weekly_km":
            target = g.target_value
            pred = base * ((1 + risk_rate(self.profile.preferences.injury_risk)) ** weeks)
            return pred >= target, f"预计 {weeks} 周后周跑量约 {pred:.1f} km，目标 {target:.1f} km/周"

        if g.goal_type == "distance_event":
            lr = max(2.0, self.profile.longest_run_km)
            grow = clamp(risk_rate(self.profile.preferences.injury_risk), 0.03, 0.08)
            pred_lr = lr * ((1 + grow) ** weeks)
            return pred_lr >= g.target_value * 0.85, f"棰勮 {weeks} 鍛ㄥ悗闀胯窇绾?{pred_lr:.1f} km锛岀洰鏍?{g.target_value:.1f} km"

        if g.goal_type in ("time_5k", "time_event") and (goal_distance is None or goal_distance <= 5.5):
            if self.profile.current_5k_time_sec is None:
                return True, "未提供当前 5K 成绩，将生成通用 5K 计划。"
            cur = self.profile.current_5k_time_sec
            tgt = int(g.target_value)
            improv = 0.005 + clamp((base - 10) / 60, 0.0, 0.01)
            pred = cur * ((1 - improv) ** weeks)
            return pred <= tgt, f"预计 {weeks} 周后 5K 约 {int(pred)} 秒，目标 {tgt} 秒"

        return True, "将按通用耐力训练策略生成计划。"

    def generate_plan(
        self,
        start_date: dt.date,
        tid_context: Optional[Dict[str, float]] = None,
    ) -> TrainingPlan:
        p = self.profile
        pref = p.preferences
        g = p.goal

        plan = TrainingPlan(start_date=start_date, weeks=g.deadline_weeks, workouts=[])
        run_days = choose_run_days(pref.weekly_days, pref.long_run_day)
        goal_distance = self._resolve_goal_distance_km(g)
        goal_dist = get_goal_distribution(goal_distance)
        is_short_time_goal = g.goal_type in ("time_5k", "time_event") and (goal_distance is None or goal_distance <= 5.5)

        base_weekly = max(5.0, p.current_weekly_km)
        base_lr = max(3.0, p.longest_run_km)
        rate = risk_rate(pref.injury_risk)
        allow_high_intensity = self._allow_high_intensity(tid_context)
        is_novice = (p.longest_run_km < 5.0) or (p.current_weekly_km < 10.0)

        prev_weekly_km = base_weekly  # 鐢ㄤ簬鎭㈠鍛ㄧ殑鍙傝€冨€硷紙涓婂懆鐨勫疄闄呭€硷級
        
        for wk in range(1, plan.weeks + 1):
            week_start = start_date + dt.timedelta(days=(wk - 1) * 7)
            weekly_km_target = weekly_target_km(base_weekly, wk, g, rate)
            long_run_km = long_run_target(base_lr, weekly_km_target, wk, g, rate)

            is_deload_week = (wk % 4 == 0)
            is_recovery_week = ((wk - 1) % 4 == 0 and wk > 1)  # 鍛?5, 9, 13... 鏄仮澶嶅懆
            
            if is_deload_week:
                weekly_km_target *= 0.85
                long_run_km *= 0.85
            elif is_recovery_week:
                # Recover progressively after a deload week.
                deload_km = prev_weekly_km
                planned_km = weekly_km_target
                recovery_km = deload_km + (planned_km - deload_km) * 0.35
                weekly_km_target = recovery_km
                # 闀胯窇涔熼噰鐢ㄥ悓鏍风殑鎭㈠閫昏緫
                long_run_km = long_run_km * 0.85 + long_run_km * (1 - 0.85) * 0.35
            else:
                # 鏅€氬闀垮懆锛氶檺鍒跺闀跨巼涓嶈秴杩?7%锛堜繚瀹堢殑鍛ㄥ闀匡級
                max_weekly_km = prev_weekly_km * 1.07
                weekly_km_target = min(weekly_km_target, max_weekly_km)

            if goal_dist.needs_lsd:
                long_run_km = min(long_run_km, goal_dist.lsd_max_km)
            else:
                long_run_km = min(long_run_km, 12.0)
            long_run_km = self._shape_long_run_distance(
                long_run_km=long_run_km,
                base_long_run_km=base_lr,
                weekly_km_target=weekly_km_target,
                wk=wk,
                is_deload_week=is_deload_week,
                is_recovery_week=is_recovery_week,
            )

            week_types = self._resolve_week_types(
                goal_dist=goal_dist,
                wk=wk,
                allow_high_intensity=allow_high_intensity,
                is_novice=is_novice,
                is_base_phase=(wk == 1),
                is_deload_week=is_deload_week,
                run_days=run_days,
                long_run_day=pref.long_run_day,
            )

            non_long_days = [d for d in run_days if d != pref.long_run_day]
            max_long_run_share = self._max_long_run_share(goal_dist.goal_bucket, wk)
            if pref.long_run_day in week_types and week_types[pref.long_run_day] == WorkoutType.LSD:
                long_run_km = min(long_run_km, weekly_km_target * max_long_run_share)
            week_workouts: List[Workout] = []
            role_targets = self._role_weighted_targets(
                week_types=week_types,
                run_days=run_days,
                long_run_day=pref.long_run_day,
                weekly_km_target=weekly_km_target,
                long_run_km=long_run_km,
                goal_bucket=goal_dist.goal_bucket,
                is_deload_week=is_deload_week,
                is_recovery_week=is_recovery_week,
            )

            # Compute raw target km before weekly normalization.
            day_plan: List[Tuple[str, WorkoutType, float]] = []
            total_raw_km = 0.0
            for dname in run_days:
                workout_type = week_types[dname]
                target_km_raw = role_targets.get(dname, 0.0)
                target_km_raw = self._apply_distance_bounds(
                    target_km_raw,
                    workout_type=workout_type,
                    goal_bucket=goal_dist.goal_bucket,
                    weekly_km_target=weekly_km_target,
                    apply_floor=True,
                )

                # Early-cycle quality sessions should ramp progressively instead of
                # immediately inheriting the full weekly volume split.
                if workout_type in (
                    WorkoutType.TEMPO_RUN,
                    WorkoutType.INTERVAL_RUN,
                    WorkoutType.FARTLEK,
                    WorkoutType.MARATHON_PACE,
                ):
                    quality_cap = max(5.0, min(8.0, p.longest_run_km * 0.6))
                    if is_short_time_goal:
                        quality_cap = min(quality_cap, 7.0)

                    if wk == 1:
                        quality_cap *= 0.85
                    elif wk == 2:
                        quality_cap *= 0.92

                    if (
                        is_short_time_goal
                        and p.current_5k_time_sec
                        and g.target_value > 0
                        and wk <= 2
                    ):
                        improvement_ratio = max(
                            0.0, (p.current_5k_time_sec - g.target_value) / p.current_5k_time_sec
                        )
                        if improvement_ratio >= 0.10:
                            quality_cap *= 0.9

                    target_km_raw = min(target_km_raw, quality_cap)

                # CROSS_TRAINING distance is always zero.
                if workout_type == WorkoutType.CROSS_TRAINING:
                    target_km_raw = 0.0
                target_km_raw = max(0.0, float(target_km_raw))
                day_plan.append((dname, workout_type, target_km_raw))
                total_raw_km += target_km_raw

            # 褰掍竴鍖栵細淇濊瘉鏈懆鏈€缁?planned_km 鎬诲拰灏介噺璐磋繎 weekly_km_target
            # 锛堥伩鍏嶅嚭鐜板ぇ閲忓懆澧為噺 >8%-10% 鐨勨€滄媶璇惧悗婧㈠嚭鈥濓級
            long_run_raw_km = sum(km for _, wt, km in day_plan if wt == WorkoutType.LSD)
            non_long_raw_km = max(0.0, total_raw_km - long_run_raw_km)
            long_run_scale = 1.0
            non_long_scale = 1.0
            if total_raw_km > 0:
                if long_run_raw_km > 0:
                    capped_long_km = min(long_run_raw_km, weekly_km_target * max_long_run_share)
                    long_run_scale = capped_long_km / long_run_raw_km
                    target_non_long_km = max(0.0, weekly_km_target - capped_long_km)
                    non_long_scale = (
                        target_non_long_km / non_long_raw_km if non_long_raw_km > 0 else 1.0
                    )
                else:
                    non_long_scale = weekly_km_target / total_raw_km

            final_type_seen: Dict[WorkoutType, int] = {}
            for dname, workout_type, target_km_raw in day_plan:
                wdate = next_weekday(week_start, dname)
                occurrence = final_type_seen.get(workout_type, 0)
                final_type_seen[workout_type] = occurrence + 1
                scale = long_run_scale if workout_type == WorkoutType.LSD else non_long_scale
                target_km = max(0.0, target_km_raw * scale)
                target_km = self._apply_distance_bounds(
                    target_km,
                    workout_type=workout_type,
                    goal_bucket=goal_dist.goal_bucket,
                    weekly_km_target=weekly_km_target,
                    apply_floor=(workout_type != WorkoutType.LSD),
                )
                target_km = self._apply_role_identity_cap(
                    target_km=target_km,
                    workout_type=workout_type,
                    goal_bucket=goal_dist.goal_bucket,
                    weekly_km_target=weekly_km_target,
                    long_run_km=long_run_km,
                    occurrence=occurrence,
                )
                workout = self._build_workout(wdate, workout_type, target_km, pref)
                plan.workouts.append(workout)
                week_workouts.append(workout)

            # Save actual weekly km for next-week progression control.
            actual_weekly_km = sum(w.planned_km for w in week_workouts)
            prev_weekly_km = actual_weekly_km

            if goal_distance and wk <= 3:
                audit_plan = {
                    "week": wk,
                    "workouts": [
                        {
                            "type": AUDIT_TYPE_MAP.get(w.kind, w.kind),
                            "distance_km": w.planned_km,
                            "duration_min": w.planned_minutes,
                        }
                        for w in week_workouts
                    ],
                }
                audit_training_plan(audit_plan, goal_distance)

        return plan

    def _allow_high_intensity(self, ctx: Optional[Dict[str, float]]) -> bool:
        if not ctx:
            # Missing recovery context: allow quality session by default.
            return True
        completion_rate = ctx.get("completion_rate", 0.0)
        avg_pain = ctx.get("avg_pain_score")
        pain_ge3_count = ctx.get("pain_ge3_count", 0.0)
        acwr = ctx.get("acwr")

        if completion_rate < 0.85:
            return False
        if avg_pain is not None and avg_pain > 2:
            return False
        if pain_ge3_count and pain_ge3_count > 0:
            return False
        if acwr is not None and (acwr < 0.80 or acwr > 1.10):
            return False
        return True

    def _max_long_run_share(self, goal_bucket: str, wk: int) -> float:
        if goal_bucket in ("hm", "fm"):
            return 0.35 if wk <= 4 else 0.38
        if goal_bucket == "10k":
            return 0.50 if wk <= 4 else 0.52
        return 0.42

    def _shape_long_run_distance(
        self,
        long_run_km: float,
        base_long_run_km: float,
        weekly_km_target: float,
        wk: int,
        is_deload_week: bool,
        is_recovery_week: bool,
    ) -> float:
        """Avoid mechanical long-run growth in the legacy SmartCoach path.

        Long runs should progress, but not every week. Deload/recovery weeks
        need visible relief, and every third build week is allowed to plateau
        slightly so exported plans do not look like a monotonic ramp.
        """

        shaped = float(long_run_km)
        if is_deload_week:
            shaped *= 0.85
        elif is_recovery_week:
            shaped *= 0.90
        elif wk > 2 and wk % 3 == 0:
            shaped *= 0.96

        floor = min(max(4.0, base_long_run_km * 0.85), weekly_km_target * 0.30)
        return round(max(floor, shaped), 1)

    def _role_weighted_targets(
        self,
        week_types: Dict[str, WorkoutType],
        run_days: List[str],
        long_run_day: str,
        weekly_km_target: float,
        long_run_km: float,
        goal_bucket: str,
        is_deload_week: bool,
        is_recovery_week: bool,
    ) -> Dict[str, float]:
        """Allocate mileage by workout role instead of equal per-day splits.

        This keeps easy runs short enough to be recovery-support sessions,
        tempo/interval work focused, and LSD structurally dominant when it is
        present. It also prevents a capped max-session duration from making
        all exported workouts look identical.
        """

        targets: Dict[str, float] = {}
        has_long_run = long_run_day in week_types and week_types[long_run_day] == WorkoutType.LSD
        if has_long_run:
            targets[long_run_day] = long_run_km

        remaining_days = [
            day for day in run_days
            if not (day == long_run_day and has_long_run)
        ]
        remaining_km = max(0.0, weekly_km_target - sum(targets.values()))
        if not remaining_days:
            return targets

        base_weights = {
            WorkoutType.RECOVERY_RUN: 0.60,
            WorkoutType.SPRINT: 0.45,
            WorkoutType.INTERVAL_RUN: 0.85,
            WorkoutType.FARTLEK: 0.90,
            WorkoutType.TEMPO_RUN: 0.95,
            WorkoutType.MARATHON_PACE: 1.05,
            WorkoutType.EASY_RUN: 0.80,
            WorkoutType.CROSS_TRAINING: 0.0,
            WorkoutType.LSD: 1.20,
        }
        if is_deload_week or is_recovery_week:
            base_weights = dict(base_weights)
            base_weights[WorkoutType.RECOVERY_RUN] = 0.75
            base_weights[WorkoutType.TEMPO_RUN] = 0.75
            base_weights[WorkoutType.INTERVAL_RUN] = 0.0
            base_weights[WorkoutType.SPRINT] = 0.0

        weights = [
            max(0.0, base_weights.get(week_types[day], 0.8))
            for day in remaining_days
        ]
        total_weight = sum(weights) or float(len(remaining_days))

        type_seen: Dict[WorkoutType, int] = {}
        easy_share_cap = {
            "5k": 0.16,
            "10k": 0.18,
            "hm": 0.20,
            "fm": 0.22,
        }.get(goal_bucket, 0.18)
        easy_abs_cap = {
            "5k": 8.0,
            "10k": 9.0,
            "hm": 11.0,
            "fm": 13.0,
        }.get(goal_bucket, 9.0)

        for day, weight in zip(remaining_days, weights):
            workout_type = week_types[day]
            occurrence = type_seen.get(workout_type, 0)
            type_seen[workout_type] = occurrence + 1
            raw_km = remaining_km * (weight / total_weight)
            if workout_type == WorkoutType.EASY_RUN and has_long_run:
                # Duplicate easy runs should not all inflate to the same capped
                # medium-long distance. Give them a small deterministic spread.
                easy_cap = max(
                    4.0,
                    min(long_run_km * 0.78, weekly_km_target * easy_share_cap, easy_abs_cap),
                )
                occurrence_factor = min(1.0, 0.90 + occurrence * 0.05)
                raw_km = min(raw_km, easy_cap * occurrence_factor)
            if workout_type == WorkoutType.TEMPO_RUN and has_long_run:
                raw_km = min(raw_km, max(5.0, min(long_run_km * 0.78, weekly_km_target * 0.20)))
            if workout_type == WorkoutType.INTERVAL_RUN:
                raw_km = min(raw_km, max(4.0, weekly_km_target * 0.18))
            if workout_type == WorkoutType.RECOVERY_RUN:
                raw_km = min(raw_km, 6.0)
            targets[day] = max(0.0, raw_km)

        return targets

    def _distance_bounds_for_workout(
        self,
        workout_type: WorkoutType,
        goal_bucket: str,
        weekly_km_target: float,
    ) -> Tuple[float, float]:
        """Return (min_km, max_km) for a workout under current goal bucket.

        Bounds are reference ranges scaled by weekly target, then constrained by
        safety share caps to avoid one session dominating the week.
        """
        reference_weekly = {
            "5k": 50.0,
            "10k": 45.0,
            "hm": 70.0,
            "fm": 85.0,
        }
        base_scale = weekly_km_target / reference_weekly.get(goal_bucket, 60.0)
        scale = clamp(base_scale, 0.75, 1.15)

        ranges: Dict[str, Dict[WorkoutType, Tuple[float, float]]] = {
            "5k": {
                WorkoutType.EASY_RUN: (6.0, 8.0),
                WorkoutType.TEMPO_RUN: (6.0, 10.0),
                WorkoutType.INTERVAL_RUN: (5.0, 8.0),
                WorkoutType.FARTLEK: (5.0, 8.0),
                WorkoutType.LSD: (10.0, 14.0),
            },
            "10k": {
                WorkoutType.EASY_RUN: (8.0, 12.0),
                WorkoutType.TEMPO_RUN: (8.0, 13.0),
                WorkoutType.INTERVAL_RUN: (6.0, 10.0),
                WorkoutType.FARTLEK: (6.0, 10.0),
                WorkoutType.LSD: (12.0, 18.0),
            },
            "hm": {
                WorkoutType.EASY_RUN: (10.0, 12.0),
                WorkoutType.TEMPO_RUN: (10.0, 14.0),
                WorkoutType.INTERVAL_RUN: (8.0, 12.0),
                WorkoutType.FARTLEK: (8.0, 12.0),
                WorkoutType.MARATHON_PACE: (10.0, 14.0),
                WorkoutType.LSD: (16.0, 22.0),
            },
            "fm": {
                WorkoutType.EASY_RUN: (12.0, 15.0),
                WorkoutType.TEMPO_RUN: (12.0, 16.0),
                WorkoutType.INTERVAL_RUN: (10.0, 14.0),
                WorkoutType.FARTLEK: (10.0, 14.0),
                WorkoutType.MARATHON_PACE: (12.0, 16.0),
                WorkoutType.LSD: (22.0, 32.0),
            },
        }

        default_range = (2.0, 10.0)
        min_km, max_km = ranges.get(goal_bucket, {}).get(workout_type, default_range)
        endurance_types = {WorkoutType.EASY_RUN, WorkoutType.TEMPO_RUN, WorkoutType.MARATHON_PACE}
        if workout_type in endurance_types and goal_bucket in ("hm", "fm"):
            min_scale = clamp(base_scale, 1.00, 1.15)
        else:
            min_scale = clamp(base_scale, 0.90, 1.15) if workout_type in endurance_types else scale
        min_km *= min_scale
        max_km *= scale

        lsd_share_cap = {
            "5k": 0.32,
            "10k": 0.50,
            "hm": 0.42,
            "fm": 0.38,
        }.get(goal_bucket, 0.40)

        share_caps = {
            WorkoutType.LSD: lsd_share_cap,
            WorkoutType.TEMPO_RUN: 0.32,
            WorkoutType.INTERVAL_RUN: 0.30,
            WorkoutType.FARTLEK: 0.30,
            WorkoutType.MARATHON_PACE: 0.34,
            WorkoutType.EASY_RUN: 0.32,
            WorkoutType.RECOVERY_RUN: 0.20,
            WorkoutType.SPRINT: 0.15,
            WorkoutType.CROSS_TRAINING: 0.0,
        }
        max_km = min(max_km, weekly_km_target * share_caps.get(workout_type, 0.3))
        min_km = min(min_km, max_km)

        if workout_type == WorkoutType.RECOVERY_RUN:
            min_km = min(min_km, 4.0)
            max_km = min(max_km, 8.0)
        if workout_type == WorkoutType.SPRINT:
            min_km = min(min_km, 3.0)
            max_km = min(max_km, 6.0)
        if workout_type == WorkoutType.CROSS_TRAINING:
            return (0.0, 0.0)

        return (max(0.0, min_km), max(0.0, max_km))

    def _apply_distance_bounds(
        self,
        target_km: float,
        workout_type: WorkoutType,
        goal_bucket: str,
        weekly_km_target: float,
        apply_floor: bool,
    ) -> float:
        min_km, max_km = self._distance_bounds_for_workout(workout_type, goal_bucket, weekly_km_target)
        bounded = min(target_km, max_km)
        if apply_floor and workout_type not in (WorkoutType.RECOVERY_RUN, WorkoutType.SPRINT, WorkoutType.CROSS_TRAINING):
            bounded = max(bounded, min_km)
        return max(0.0, bounded)

    def _apply_role_identity_cap(
        self,
        target_km: float,
        workout_type: WorkoutType,
        goal_bucket: str,
        weekly_km_target: float,
        long_run_km: float,
        occurrence: int,
    ) -> float:
        """Keep exported session distances aligned with workout identity."""

        if workout_type == WorkoutType.EASY_RUN and long_run_km > 0:
            share_cap = {
                "5k": 0.16,
                "10k": 0.18,
                "hm": 0.20,
                "fm": 0.22,
            }.get(goal_bucket, 0.18)
            abs_cap = {
                "5k": 8.0,
                "10k": 9.0,
                "hm": 11.0,
                "fm": 13.0,
            }.get(goal_bucket, 9.0)
            cap = min(long_run_km * 0.78, weekly_km_target * share_cap, abs_cap)
            cap *= min(1.0, 0.90 + occurrence * 0.05)
            return round(max(3.0, min(target_km, cap)), 1)

        if workout_type == WorkoutType.TEMPO_RUN and long_run_km > 0:
            cap = min(long_run_km * 0.78, weekly_km_target * 0.20)
            return round(max(4.0, min(target_km, cap)), 1)

        if workout_type == WorkoutType.INTERVAL_RUN:
            return round(max(3.0, min(target_km, weekly_km_target * 0.18)), 1)

        return target_km

    def _resolve_goal_distance_km(self, goal: Goal) -> Optional[float]:
        if goal.goal_type == "time_event":
            return goal.target_distance_km if goal.target_distance_km is not None else 5.0
        if goal.goal_type == "time_5k":
            return 5.0
        if goal.goal_type == "distance_event":
            return goal.target_value
        if goal.goal_type == "weekly_km":
            return 10.0
        return None

    def _resolve_week_types(
        self,
        goal_dist: GoalDistribution,
        wk: int,
        allow_high_intensity: bool,
        is_novice: bool,
        is_base_phase: bool,
        is_deload_week: bool,
        run_days: List[str],
        long_run_day: str,
    ) -> Dict[str, WorkoutType]:
        weekly_days = len(run_days)
        assignments: Dict[str, WorkoutType] = {}
        long_day_type = WorkoutType.LSD if goal_dist.needs_lsd else WorkoutType.EASY_RUN
        if long_run_day in run_days:
            assignments[long_run_day] = long_day_type

        remaining_days = [d for d in run_days if d != long_run_day]
        planned_types: List[WorkoutType] = []

        if weekly_days == 2:
            for d in remaining_days:
                assignments[d] = WorkoutType.EASY_RUN
            return assignments

        core_slots = dict(goal_dist.weekly_core_slots)
        if long_day_type in core_slots and long_run_day in run_days:
            remaining = core_slots[long_day_type] - 1
            if remaining > 0:
                core_slots[long_day_type] = remaining
            else:
                core_slots.pop(long_day_type)
        if weekly_days == 3:
            preferred = self._pick_single_quality(goal_dist, wk)
            if preferred is not None:
                planned_types.append(preferred)
        else:
            for workout_type, count in core_slots.items():
                planned_types.extend([workout_type] * count)

        max_rotations = 1 if weekly_days == 3 else 2
        for workout_type, cycle_weeks in goal_dist.rotation_pool:
            if len([x for x in planned_types if x != WorkoutType.LSD]) >= len(remaining_days):
                break
            if wk % cycle_weeks == 0 and max_rotations > 0:
                planned_types.append(workout_type)
                max_rotations -= 1

        planned_types = self._apply_gates(
            planned_types,
            allow_high_intensity=allow_high_intensity,
            is_novice=is_novice,
            is_base_phase=is_base_phase,
            is_deload_week=is_deload_week,
            weekly_days=weekly_days,
        )
        planned_types = self._apply_goal_specific_quality_caps(
            planned_types,
            goal_bucket=goal_dist.goal_bucket,
        )

        while len(planned_types) < len(remaining_days):
            planned_types.append(WorkoutType.EASY_RUN)
        planned_types = planned_types[: len(remaining_days)]

        slot_order = self._spread_slot_order(remaining_days)
        for idx, day_name in enumerate(slot_order):
            assignments[day_name] = planned_types[idx]

        if is_deload_week and remaining_days:
            recovery_day = remaining_days[-1]
            assignments[recovery_day] = WorkoutType.RECOVERY_RUN
            stimulus_day = remaining_days[0]
            if assignments.get(stimulus_day) == WorkoutType.EASY_RUN:
                assignments[stimulus_day] = WorkoutType.FARTLEK

        for d in run_days:
            assignments.setdefault(d, WorkoutType.EASY_RUN)
        return assignments

    def _apply_goal_specific_quality_caps(
        self,
        planned_types: List[WorkoutType],
        goal_bucket: str,
    ) -> List[WorkoutType]:
        capped = list(planned_types)
        # 10K: keep speed stimulus (interval/fartlek/sprint) to at most once per week.
        if goal_bucket == "10k":
            speed_types = {WorkoutType.INTERVAL_RUN, WorkoutType.FARTLEK, WorkoutType.SPRINT}
            speed_kept = 0
            filtered: List[WorkoutType] = []
            for t in capped:
                if t in speed_types:
                    if speed_kept >= 1:
                        filtered.append(WorkoutType.EASY_RUN)
                        continue
                    speed_kept += 1
                filtered.append(t)
            capped = filtered
        return capped

    def _pick_single_quality(self, goal_dist: GoalDistribution, wk: int) -> Optional[WorkoutType]:
        for candidate in (
            WorkoutType.MARATHON_PACE,
            WorkoutType.TEMPO_RUN,
            WorkoutType.INTERVAL_RUN,
        ):
            if candidate in goal_dist.weekly_core_slots:
                if candidate == WorkoutType.INTERVAL_RUN and wk % 2 == 0 and WorkoutType.TEMPO_RUN in goal_dist.weekly_core_slots:
                    continue
                return candidate
        if goal_dist.rotation_pool:
            return goal_dist.rotation_pool[0][0]
        return None

    def _apply_gates(
        self,
        planned_types: List[WorkoutType],
        allow_high_intensity: bool,
        is_novice: bool,
        is_base_phase: bool,
        is_deload_week: bool,
        weekly_days: int,
    ) -> List[WorkoutType]:
        gated = list(planned_types)

        if is_deload_week:
            gated = [t for t in gated if WORKOUT_INTENSITY_MAP.get(t) == "low"]
            return gated

        if not allow_high_intensity:
            gated = [WorkoutType.TEMPO_RUN if t == WorkoutType.INTERVAL_RUN else t for t in gated]
            gated = [WorkoutType.FARTLEK if t == WorkoutType.SPRINT else t for t in gated]
            moderate_kept = 0
            filtered: List[WorkoutType] = []
            for t in gated:
                if WORKOUT_INTENSITY_MAP.get(t) == "high":
                    continue
                if WORKOUT_INTENSITY_MAP.get(t) == "moderate":
                    if moderate_kept >= 1:
                        continue
                    moderate_kept += 1
                filtered.append(t)
            gated = filtered

        if is_novice:
            converted: List[WorkoutType] = []
            high_count = 0
            for t in gated:
                if t == WorkoutType.SPRINT:
                    t = WorkoutType.FARTLEK
                elif t == WorkoutType.INTERVAL_RUN:
                    t = WorkoutType.TEMPO_RUN
                if WORKOUT_INTENSITY_MAP.get(t) == "high":
                    if high_count >= 1:
                        continue
                    high_count += 1
                converted.append(t)
            gated = converted

        if is_base_phase:
            filtered = []
            moderate_kept = 0
            for t in gated:
                intensity = WORKOUT_INTENSITY_MAP.get(t)
                if intensity == "high":
                    continue
                if intensity == "moderate":
                    if moderate_kept >= 1:
                        continue
                    moderate_kept += 1
                filtered.append(t)
            gated = filtered

        if weekly_days <= 3:
            quality_kept = 0
            filtered = []
            for t in gated:
                if WORKOUT_INTENSITY_MAP.get(t) in ("moderate", "high"):
                    if quality_kept >= 1:
                        continue
                    quality_kept += 1
                filtered.append(t)
            gated = filtered

        return gated

    def _spread_slot_order(self, days: List[str]) -> List[str]:
        if len(days) <= 2:
            return days
        indices = [0, len(days) - 1]
        mid = len(days) // 2
        if mid not in indices:
            indices.append(mid)
        for i in range(len(days)):
            if i not in indices:
                indices.append(i)
        return [days[i] for i in indices[: len(days)]]

    def _target_km_for_type(self, workout_type: WorkoutType, each_km: float, long_run_km: float) -> float:
        if workout_type == WorkoutType.LSD:
            return max(4.0, long_run_km)
        if workout_type == WorkoutType.CROSS_TRAINING:
            return 0.0
        if workout_type == WorkoutType.RECOVERY_RUN:
            return max(2.0, min(each_km * 0.7, 5.0))
        if workout_type == WorkoutType.SPRINT:
            return max(2.0, min(each_km, 4.0))
        if workout_type in (WorkoutType.INTERVAL_RUN, WorkoutType.TEMPO_RUN, WorkoutType.FARTLEK, WorkoutType.MARATHON_PACE):
            return max(3.0, each_km)
        return max(2.0, each_km)

    def _estimated_pace(self) -> float:
        p = self.profile
        if p.current_5k_time_sec and p.current_5k_time_sec > 0:
            return p.current_5k_time_sec / 5.0 / 60.0
        if (
            p.goal.goal_type == "time_event"
            and p.goal.target_distance_km
            and p.goal.target_distance_km > 0
            and p.goal.target_value > 0
        ):
            # Fallback from time-goal target when no measured 5K performance is provided.
            race_pace = (p.goal.target_value / 60.0) / p.goal.target_distance_km
            return clamp(race_pace * 1.12, 3.6, 8.5)
        wk = p.current_weekly_km
        if wk < 5:
            return 8.0
        if wk < 10:
            return 7.5
        if wk < 20:
            return 7.0
        return 6.5

    def _format_pace(self, min_per_km: float) -> str:
        return format_pace(min_per_km)

    def _pace_note(self, workout_type: WorkoutType) -> str:
        config = DEFAULT_WORKOUT_CONFIGS[workout_type]
        if config.pace_factor is None:
            return f"配速参考：{config.pace_reference}"
        target_pace = max(3.0, self._estimated_pace() + config.pace_factor)
        return f"配速参考：{config.pace_reference}；估算约 {self._format_pace(target_pace)}"

    def _km_to_min(self, km: float, workout_type: WorkoutType, max_minutes: int) -> int:
        config = DEFAULT_WORKOUT_CONFIGS[workout_type]
        if workout_type == WorkoutType.CROSS_TRAINING:
            return max(config.duration_range_minutes[0], min(max_minutes, 40))
        est = self._estimated_pace()
        pace = est if config.pace_factor is None else max(3.0, est + config.pace_factor)
        mins = int(math.ceil(max(0.0, km) * pace))
        mins = max(config.duration_range_minutes[0], mins)
        mins = min(config.duration_range_minutes[1], mins)
        return int(min(max_minutes, mins))

    def _easy_duration_bonus_minutes(self) -> int:
        goal_distance = self._resolve_goal_distance_km(self.profile.goal)
        goal_bucket = get_goal_distribution(goal_distance).goal_bucket
        if goal_bucket == "10k":
            return 10
        if goal_bucket in ("hm", "fm"):
            return 15
        return 0

    def _target_pace_for_workout_type(self, workout_type: WorkoutType) -> float:
        config = DEFAULT_WORKOUT_CONFIGS[workout_type]
        est = self._estimated_pace()
        return est if config.pace_factor is None else max(3.0, est + config.pace_factor)

    def _effective_km_for_minutes(self, requested_km: float, workout_type: WorkoutType, mins: int) -> float:
        """Back-calculate feasible distance from the final planned minutes."""
        if workout_type == WorkoutType.CROSS_TRAINING:
            return 0.0
        if requested_km <= 0 or mins <= 0:
            return 0.0

        pace = self._target_pace_for_workout_type(workout_type)
        feasible_km = mins / pace
        return round(min(requested_km, feasible_km), 1)

    def _effective_km_by_segments(
        self,
        requested_km: float,
        main_workout_type: WorkoutType,
        warmup_min: int,
        main_min: int,
        cooldown_min: int,
    ) -> float:
        """Estimate total session distance from segment durations.

        Warmup/cooldown use EASY pace; main segment uses the workout's target pace.
        """
        if requested_km <= 0:
            return 0.0
        if main_workout_type == WorkoutType.CROSS_TRAINING:
            return 0.0

        main_pace = self._target_pace_for_workout_type(main_workout_type)
        easy_pace = self._target_pace_for_workout_type(WorkoutType.EASY_RUN)
        feasible_km = (max(0, main_min) / main_pace) + ((max(0, warmup_min) + max(0, cooldown_min)) / easy_pace)
        return round(min(requested_km, feasible_km), 1)

    def _summary(self, workout_type: WorkoutType, zone: str, hr: Optional[str]) -> str:
        names = {
            WorkoutType.EASY_RUN: "轻松跑",
            WorkoutType.LSD: "LSD",
            WorkoutType.RECOVERY_RUN: "恢复跑",
            WorkoutType.TEMPO_RUN: "节奏跑",
            WorkoutType.INTERVAL_RUN: "间歇跑",
            WorkoutType.FARTLEK: "法特莱克",
            WorkoutType.MARATHON_PACE: "马配跑",
            WorkoutType.SPRINT: "冲刺跑",
            WorkoutType.CROSS_TRAINING: "交叉训练",
        }
        # 使用 ASCII 分隔符，避免部分终端/字体将 U+00B7 显示为问号
        summary = f"{names[workout_type]} | {zone}"
        if hr:
            summary += f" | {hr}"
        return summary

    def _build_workout(self, date: dt.date, workout_type: WorkoutType, km: float, pref: Preferences) -> Workout:
        builder_map = {
            WorkoutType.EASY_RUN: self._mk_easy_run,
            WorkoutType.LSD: self._mk_lsd,
            WorkoutType.RECOVERY_RUN: self._mk_recovery_run,
            WorkoutType.TEMPO_RUN: self._mk_tempo,
            WorkoutType.INTERVAL_RUN: self._mk_interval,
            WorkoutType.FARTLEK: self._mk_fartlek,
            WorkoutType.MARATHON_PACE: self._mk_marathon_pace,
            WorkoutType.SPRINT: self._mk_sprint,
            WorkoutType.CROSS_TRAINING: self._mk_cross_training,
        }
        return builder_map[workout_type](date, km, pref)

    def _mk_easy_run(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.EASY_RUN]
        max_minutes = pref.max_minutes_per_session + self._easy_duration_bonus_minutes()
        mins = self._km_to_min(km, WorkoutType.EASY_RUN, max_minutes)
        main = max(0, mins - config.warmup_min - config.cooldown_min)
        effective_km = self._effective_km_for_minutes(km, WorkoutType.EASY_RUN, mins)
        pace_note = self._pace_note(WorkoutType.EASY_RUN)
        hr_main = zone_hr_text(self.zones, "Z2")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=pace_note),
            Segment("主跑", minutes=main, zone="Z2", hr=hr_main, note="RPE 3-4（轻松对话）"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="放松慢跑"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.EASY_RUN)
        return Workout(date, WorkoutType.EASY_RUN.value, effective_km, main, self._summary(WorkoutType.EASY_RUN, "Z2", hr_main), segs, intensity_hint="RPE 3-4（轻松对话）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_recovery_run(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.RECOVERY_RUN]
        max_minutes = pref.max_minutes_per_session + max(5, self._easy_duration_bonus_minutes() // 2)
        mins = self._km_to_min(km, WorkoutType.RECOVERY_RUN, max_minutes)
        main = max(0, mins - config.warmup_min - config.cooldown_min)
        effective_km = self._effective_km_for_minutes(km, WorkoutType.RECOVERY_RUN, mins)
        hr_main = zone_hr_text(self.zones, "Z1")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1", hr=zone_hr_text(self.zones, "Z1"), note=self._pace_note(WorkoutType.RECOVERY_RUN)),
            Segment("主跑", minutes=main, zone="Z1", hr=hr_main, note="RPE 2-3（极轻松）"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1", hr=zone_hr_text(self.zones, "Z1"), note="恢复为主"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.RECOVERY_RUN)
        return Workout(date, WorkoutType.RECOVERY_RUN.value, effective_km, main, self._summary(WorkoutType.RECOVERY_RUN, "Z1", hr_main), segs, intensity_hint="RPE 2-3（极轻松）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_lsd(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.LSD]
        mins = self._km_to_min(
            km,
            WorkoutType.LSD,
            pref.max_minutes_per_session + 45 + self._easy_duration_bonus_minutes(),
        )
        effective_km = self._effective_km_for_minutes(km, WorkoutType.LSD, mins)
        main = max(0, mins - config.warmup_min - config.cooldown_min)
        hr_main = zone_hr_text(self.zones, "Z2")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=self._pace_note(WorkoutType.LSD)),
            Segment("长跑主段", minutes=main, zone="Z2", hr=hr_main, note="RPE 3-4（稳健有氧）"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="结束后补给"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.LSD)
        return Workout(date, WorkoutType.LSD.value, effective_km, main, self._summary(WorkoutType.LSD, "Z2", hr_main), segs, intensity_hint="RPE 3-4（稳健有氧）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_tempo(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.TEMPO_RUN]
        mins = self._km_to_min(km, WorkoutType.TEMPO_RUN, pref.max_minutes_per_session)
        goal_distance = self._resolve_goal_distance_km(self.profile.goal)
        goal_bucket = get_goal_distribution(goal_distance).goal_bucket
        tempo_rules = {
            "5k": (20, 28),
            "10k": (24, 32),
            "hm": (28, 40),
            "fm": (30, 45),
        }
        tempo_min_floor, tempo_min_cap = tempo_rules.get(goal_bucket, (24, 32))
        available_main = max(8, pref.max_minutes_per_session - config.warmup_min - config.cooldown_min)
        tempo_min = max(8, mins - config.warmup_min - config.cooldown_min)
        tempo_min = int(clamp(tempo_min, tempo_min_floor, min(tempo_min_cap, available_main)))
        mins = config.warmup_min + tempo_min + config.cooldown_min
        effective_km = self._effective_km_by_segments(
            km,
            WorkoutType.TEMPO_RUN,
            config.warmup_min,
            tempo_min,
            config.cooldown_min,
        )
        hr_main = zone_hr_text(self.zones, "Z4")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=self._pace_note(WorkoutType.TEMPO_RUN)),
            Segment("阈值主段", minutes=tempo_min, zone="Z4", hr=hr_main, note="持续稳定输出，RPE 7（乳酸阈值）"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="慢跑恢复"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.TEMPO_RUN)
        return Workout(date, WorkoutType.TEMPO_RUN.value, effective_km, tempo_min, self._summary(WorkoutType.TEMPO_RUN, "Z4", hr_main), segs, intensity_hint="RPE 7（乳酸阈值）", warmup_minutes=config.warmup_min, main_minutes=tempo_min, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_interval(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.INTERVAL_RUN]
        mins = self._km_to_min(km, WorkoutType.INTERVAL_RUN, pref.max_minutes_per_session)
        main_budget = max(10, mins - config.warmup_min - config.cooldown_min)

        goal_distance = self._resolve_goal_distance_km(self.profile.goal)
        goal_bucket = get_goal_distribution(goal_distance).goal_bucket
        interval_rules = {
            "5k": {"work_min": 45, "work_max": 90, "rest_ratio": 1.0, "quality_sec": 600},
            "10k": {"work_min": 90, "work_max": 150, "rest_ratio": 0.8, "quality_sec": 720},
            "hm": {"work_min": 120, "work_max": 240, "rest_ratio": 0.67, "quality_sec": 900},
            "fm": {"work_min": 150, "work_max": 300, "rest_ratio": 0.6, "quality_sec": 960},
        }
        rule = interval_rules.get(goal_bucket, interval_rules["10k"])
        work_floor = min(10, rule["work_max"])
        work = int(clamp(pref.preferred_interval_seconds, work_floor, rule["work_max"]))
        rest = int(max(45, min(180, round(work * rule["rest_ratio"]))))
        max_reps_by_time = max(1, int(main_budget * 60 // max(1, work + rest)))
        target_reps = max(4, int(round(rule["quality_sec"] / max(1, work))))
        reps = max(1, min(max_reps_by_time, target_reps))

        work_total_min = (reps * work) / 60.0
        rest_total_min = (reps * rest) / 60.0
        main_pace = self._target_pace_for_workout_type(WorkoutType.INTERVAL_RUN)
        easy_pace = self._target_pace_for_workout_type(WorkoutType.EASY_RUN)
        feasible_km = (
            (config.warmup_min + config.cooldown_min + rest_total_min) / easy_pace
            + (work_total_min / main_pace)
        )
        effective_km = round(min(km, feasible_km), 1)

        hr_main = zone_hr_text(self.zones, "Z4-Z5")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=self._pace_note(WorkoutType.INTERVAL_RUN)),
            Segment("间歇主段", reps=int(reps), work_sec=work, rest_sec=rest, zone="Z4-Z5", hr=hr_main, note="快段接近 I 配速RPE 8-9"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="慢跑恢复"),
        ]
        main_minutes = min(main_budget, int(round(work_total_min + rest_total_min)))
        return Workout(date, WorkoutType.INTERVAL_RUN.value, effective_km, main_minutes, self._summary(WorkoutType.INTERVAL_RUN, "Z4-Z5", hr_main), segs, intensity_hint="RPE 8-9高强度间歇", warmup_minutes=config.warmup_min, main_minutes=main_minutes, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=main_pace)
    def _mk_fartlek(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.FARTLEK]
        mins = self._km_to_min(km, WorkoutType.FARTLEK, pref.max_minutes_per_session)
        main = max(8, mins - config.warmup_min - config.cooldown_min)
        effective_km = self._effective_km_by_segments(
            km,
            WorkoutType.FARTLEK,
            config.warmup_min,
            main,
            config.cooldown_min,
        )
        hr_main = zone_hr_text(self.zones, "Z3-Z4")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=self._pace_note(WorkoutType.FARTLEK)),
            Segment("变速主段", minutes=int(main), zone="Z3-Z4", hr=hr_main, note="自由调整快慢，接近 T 配速范围，RPE 6-7"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="恢复跑收操"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.FARTLEK)
        return Workout(date, WorkoutType.FARTLEK.value, effective_km, main, self._summary(WorkoutType.FARTLEK, "Z3-Z4", hr_main), segs, intensity_hint="RPE 6-7（变速跑）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_marathon_pace(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.MARATHON_PACE]
        mins = self._km_to_min(km, WorkoutType.MARATHON_PACE, pref.max_minutes_per_session)
        goal_distance = self._resolve_goal_distance_km(self.profile.goal)
        goal_bucket = get_goal_distribution(goal_distance).goal_bucket
        mp_rules = {
            "5k": (16, 24),
            "10k": (20, 32),
            "hm": (28, 42),
            "fm": (32, 55),
        }
        main_floor, main_cap = mp_rules.get(goal_bucket, (20, 32))
        available_main = max(8, pref.max_minutes_per_session - config.warmup_min - config.cooldown_min)
        main = max(8, mins - config.warmup_min - config.cooldown_min)
        main = int(clamp(main, main_floor, min(main_cap, available_main)))
        mins = config.warmup_min + main + config.cooldown_min
        effective_km = self._effective_km_by_segments(
            km,
            WorkoutType.MARATHON_PACE,
            config.warmup_min,
            main,
            config.cooldown_min,
        )
        hr_main = zone_hr_text(self.zones, "Z3")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=self._pace_note(WorkoutType.MARATHON_PACE)),
            Segment("马拉松配速", minutes=int(main), zone="Z3", hr=hr_main, note="接近目标比赛配速，RPE 5-6"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="恢复慢跑"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.MARATHON_PACE)
        return Workout(date, WorkoutType.MARATHON_PACE.value, effective_km, main, self._summary(WorkoutType.MARATHON_PACE, "Z3", hr_main), segs, intensity_hint="RPE 5-6（马拉松配速）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_sprint(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.SPRINT]
        mins = self._km_to_min(km, WorkoutType.SPRINT, pref.max_minutes_per_session)
        main = max(5, mins - config.warmup_min - config.cooldown_min)
        effective_km = self._effective_km_by_segments(
            km,
            WorkoutType.SPRINT,
            config.warmup_min,
            main,
            config.cooldown_min,
        )
        hr_main = zone_hr_text(self.zones, "Z5")
        segs = [
            Segment("热身", minutes=config.warmup_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note=f"{self._pace_note(WorkoutType.SPRINT)}；含动态拉伸和加速跑"),
            Segment("冲刺主段", reps=8, work_sec=20, rest_sec=90, zone="Z5", hr=hr_main, note="全力但动作放松，RPE 9-10"),
            Segment("放松", minutes=config.cooldown_min, zone="Z1-Z2", hr=zone_hr_text(self.zones, "Z1-Z2"), note="充分恢复"),
        ]
        pace = self._target_pace_for_workout_type(WorkoutType.SPRINT)
        return Workout(date, WorkoutType.SPRINT.value, effective_km, main, self._summary(WorkoutType.SPRINT, "Z5", hr_main), segs, intensity_hint="RPE 9-10（全力冲刺）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=pace)

    def _mk_cross_training(self, date: dt.date, km: float, pref: Preferences) -> Workout:
        config = DEFAULT_WORKOUT_CONFIGS[WorkoutType.CROSS_TRAINING]
        mins = self._km_to_min(0.0, WorkoutType.CROSS_TRAINING, pref.max_minutes_per_session)
        main = max(15, mins - config.warmup_min - config.cooldown_min)
        segs = [
            Segment("热身", minutes=config.warmup_min, note="低强度动态热身"),
            Segment("交叉主段", minutes=main, note="可选骑行/游泳/椭圆机/力量循环，RPE 4-5"),
            Segment("放松", minutes=config.cooldown_min, note="低强度整理和拉伸"),
        ]
        return Workout(date, WorkoutType.CROSS_TRAINING.value, 0.0, main, self._summary(WorkoutType.CROSS_TRAINING, "N/A", None), segs, intensity_hint="RPE 4-5（交叉训练）", warmup_minutes=config.warmup_min, main_minutes=main, cooldown_minutes=config.cooldown_min, target_pace_min_per_km=None)

    def _mk_easy(self, date: dt.date, km: float, max_minutes: int, intensity_hint: str = "RPE 3-4") -> Workout:
        pref = Preferences(**{**self.profile.preferences.__dict__, "max_minutes_per_session": max_minutes})
        return self._mk_easy_run(date, km, pref)

    def _mk_long(self, date: dt.date, km: float, max_minutes: int, intensity_hint: str = "RPE 3-4") -> Workout:
        pref = Preferences(**{**self.profile.preferences.__dict__, "max_minutes_per_session": max_minutes})
        return self._mk_lsd(date, km, pref)

    def _mk_quality(
        self,
        date: dt.date,
        km: float,
        pref: Preferences,
        intensity_hint: str = "RPE 7-8",
        force_short_intervals: bool = False,
    ) -> Workout:
        if pref.dislike_long_intervals or force_short_intervals:
            return self._mk_interval(date, km, pref)
        return self._mk_tempo(date, km, pref)

