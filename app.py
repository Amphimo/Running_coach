from __future__ import annotations
import datetime as dt
import calendar
import math
import uuid
from typing import Optional, Dict, Any
from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response, jsonify
from coach.debug_tools import audit_training_plan
from coach.plan_engine import UserProfile, Preferences, Goal, SmartCoach, TrainingPlan, WearableHR, Workout
from coach import analytics, adjuster
from coach.goal_driven_planner import (
    analyze_training_history,
    build_goal_structure,
    apply_risk_gates,
    generate_plan_8_weeks,
)
import db

# === ADD START ===
# 初始化数据库（应用启动时）+ Phase 0 迁移
db.init_db()
db.run_migrations()
# === ADD END ===

app = Flask(__name__)
app.secret_key = "dev-secret"


# === ADD START ===
def get_user_id() -> int:
    """获取当前会话的用户 ID（如果不存在则创建）"""
    if "user_id" not in session:
        user_id = db.get_or_create_default_user()
        session["user_id"] = user_id
    return session["user_id"]


def profile_to_db_format(p: UserProfile) -> tuple:
    """
    将 UserProfile 转换为数据库存储格式。
    
    返回：
        (capacity_json, data_json, prefs_json) 元组
    """
    # capacity_profile: 训练能力画像
    capacity_json = {
        "current_weekly_km": p.current_weekly_km,
        "longest_run_km": p.longest_run_km,
        "current_5k_time_sec": p.current_5k_time_sec,
    }
    
    # data_profile: 数据观测能力
    data_json = {
        "has_hr_device": p.wearable_hr.hr_max is not None or p.wearable_hr.hr_rest is not None,
        "has_hr_max": p.wearable_hr.hr_max is not None,
        "has_hr_rest": p.wearable_hr.hr_rest is not None,
        "has_lthr": p.wearable_hr.hr_lthr is not None,
        "hr_max": p.wearable_hr.hr_max,
        "hr_rest": p.wearable_hr.hr_rest,
        "hr_lthr": p.wearable_hr.hr_lthr,
    }
    
    # preferences: 用户偏好
    prefs_json = {
        "name": p.name,
        "weekly_days": p.preferences.weekly_days,
        "long_run_day": p.preferences.long_run_day,
        "dislike_long_intervals": p.preferences.dislike_long_intervals,
        "preferred_interval_seconds": p.preferences.preferred_interval_seconds,
        "injury_risk": p.preferences.injury_risk,
        "max_minutes_per_session": p.preferences.max_minutes_per_session,
        "goal": {
            "goal_type": p.goal.goal_type,
            "target_value": p.goal.target_value,
            "unit": p.goal.unit,
            "deadline_weeks": p.goal.deadline_weeks,
            "note": p.goal.note,
            "target_distance_km": p.goal.target_distance_km,
        }
    }
    
    return capacity_json, data_json, prefs_json


def profile_from_db_format(profile_data: dict) -> UserProfile:
    """
    从数据库格式恢复 UserProfile 对象。
    
    参数：
        profile_data: 从 db.get_profile() 返回的字典
    """
    capacity = profile_data["capacity_profile"]
    data = profile_data["data_profile"]
    prefs = profile_data["preferences"]
    
    # 重建 Preferences
    preferences = Preferences(
        weekly_days=prefs["weekly_days"],
        long_run_day=prefs["long_run_day"],
        dislike_long_intervals=prefs["dislike_long_intervals"],
        preferred_interval_seconds=prefs["preferred_interval_seconds"],
        injury_risk=prefs["injury_risk"],
        max_minutes_per_session=prefs["max_minutes_per_session"]
    )
    
    # 重建 Goal
    goal_dict = prefs["goal"]
    goal = Goal(
        goal_type=goal_dict["goal_type"],
        target_value=goal_dict["target_value"],
        unit=goal_dict["unit"],
        deadline_weeks=goal_dict["deadline_weeks"],
        note=goal_dict.get("note", ""),
        target_distance_km=goal_dict.get("target_distance_km"),
    )
    
    # 重建 WearableHR
    wearable_hr = WearableHR(
        hr_max=data.get("hr_max"),
        hr_rest=data.get("hr_rest"),
        hr_lthr=data.get("hr_lthr")
    )
    
    # 重建 UserProfile
    return UserProfile(
        name=prefs["name"],
        current_weekly_km=float(capacity["current_weekly_km"]),
        longest_run_km=float(capacity["longest_run_km"]),
        current_5k_time_sec=capacity.get("current_5k_time_sec"),
        preferences=preferences,
        goal=goal,
        wearable_hr=wearable_hr
    )


def generate_workout_id(week_start: dt.date, workout_date: dt.date, index: int) -> str:
    """生成唯一的 workout_id"""
    return f"{week_start.isoformat()}_{workout_date.isoformat()}_{index}"


def get_week_start(date: dt.date) -> dt.date:
    """获取指定日期所在周的开始日期（周一）"""
    days_since_monday = date.weekday()
    return date - dt.timedelta(days=days_since_monday)
# === ADD END ===


# === ADD START ===
def save_profile(p: UserProfile):
    """保存用户画像到数据库"""
    user_id = get_user_id()
    capacity_json, data_json, prefs_json = profile_to_db_format(p)
    db.upsert_profile(user_id, capacity_json, data_json, prefs_json)


def load_profile() -> UserProfile | None:
    """从数据库加载用户画像"""
    user_id = get_user_id()
    profile_data = db.get_profile(user_id)
    if not profile_data:
        return None
    return profile_from_db_format(profile_data)
# === ADD END ===


# === ADD START ===
def save_plan(plan: TrainingPlan, plan_id: str = "default", plan_name: str = "默认课表", 
               goal_type: str = "weekly_km", goal_value: Optional[float] = None,
               goal_unit: Optional[str] = None, deadline_weeks: Optional[int] = None,
               race_date: Optional[str] = None):
    """保存训练计划到数据库（按周拆分）"""
    user_id = get_user_id()
    
    # 先删除该 plan_id 的旧计划（只删除当前课表，不影响其他课表）
    db.delete_plan_by_id(user_id, plan_id)
    
    # 创建或更新课表元数据
    db.create_plan_metadata(
        user_id=user_id,
        plan_id=plan_id,
        plan_name=plan_name,
        goal_type=goal_type,
        goal_value=goal_value,
        goal_unit=goal_unit,
        deadline_weeks=deadline_weeks,
        race_date=race_date,
        is_active=True  # 新创建的课表自动设为活跃
    )
    
    # 将计划按周拆分并保存
    for wk in range(plan.weeks):
        week_start_date = plan.start_date + dt.timedelta(days=wk * 7)
        week_start = week_start_date.isoformat()
        week_end_date = week_start_date + dt.timedelta(days=6)
        
        # 获取本周的所有 workouts
        week_workouts = [
            w for w in plan.workouts
            if week_start_date <= w.date <= week_end_date
        ]
        
        # 为静态检查与序列化稳定性，避免在同一个列表里把 Workout 对象原地替换为 dict
        week_workouts_payload: list[dict] = []
        
        # 为每个 workout 生成并设置 workout_id（如果还没有）
        for idx, workout in enumerate(week_workouts):
            if workout.workout_id is None:
                workout.workout_id = generate_workout_id(week_start_date, workout.date, idx)
            # to_dict() 会自动包含 workout_id
            week_workouts_payload.append(workout.to_dict())
            # 注意：workout 对象本身已经设置了 workout_id，后续加载时会恢复
        
        # 构建周计划字典
        week_plan_dict = {
            "start_date": plan.start_date.isoformat(),
            "weeks": plan.weeks,
            "week_index": wk,
            "week_start": week_start,
            "workouts": week_workouts_payload,
        }
        
        # 保存到数据库
        db.save_plan(user_id, week_start, week_plan_dict, plan_id)


def load_plan(plan_id: Optional[str] = None) -> TrainingPlan | None:
    """从数据库加载训练计划（合并所有周）"""
    user_id = get_user_id()
    
    # 如果没有指定 plan_id，则加载当前活跃的课表
    if plan_id is None:
        plan_id = db.get_active_plan_id(user_id)
        if plan_id is None:
            return None
    
    # 获取所有计划
    all_plans = db.get_all_plans(user_id, plan_id)
    if not all_plans:
        return None
    
    # 合并所有周的计划
    all_workouts = []
    start_date = None
    total_weeks = 0
    
    for plan_item in all_plans:
        week_plan = plan_item["plan"]
        if start_date is None:
            start_date = dt.date.fromisoformat(week_plan["start_date"])
            total_weeks = week_plan["weeks"]
        
        # 恢复 Workout 对象（包含 workout_id）
        for w_dict in week_plan.get("workouts", []):
            # from_dict() 会自动恢复 workout_id（如果存在）
            workout = Workout.from_dict(w_dict)
            all_workouts.append(workout)
    
    if start_date is None:
        return None
    
    # 按日期排序
    all_workouts.sort(key=lambda w: w.date)
    
    # 重建 TrainingPlan
    plan = TrainingPlan(start_date=start_date, weeks=total_weeks, workouts=all_workouts)
    return plan
# === ADD END ===


def month_range(start: dt.date, end: dt.date):
    months = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append((y, m))
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1
    return months


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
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

        name = (request.form.get("name") or "Runner").strip()
        weekly_days = _form_int("weekly_days", 4)
        max_minutes = _form_int("max_minutes", 50)
        current_weekly_km = _form_float("current_weekly_km", 10.0)
        longest_run_km = _form_float("longest_run_km", 5.0)
        injury_risk = request.form.get("injury_risk", "normal")

        dislike_long_intervals = (request.form.get("dislike_long_intervals") == "on")
        preferred_interval_seconds = _form_int("preferred_interval_seconds", 15)
        long_run_day = request.form.get("long_run_day", "Sun")

        goal_type = request.form.get("goal_type", "race_plan")
        goal_note = (request.form.get("goal_note") or "").strip()
        
        # 处理不同的目标类型
        if goal_type == "monthly_km":
            # 月跑量目标
            target_monthly_km = _form_float("target_monthly_km", 100.0)
            deadline_weeks = _form_int("monthly_deadline_weeks", 8)
            # 将月跑量转换为周跑量（月跑量÷4.33周/月）
            target_weekly_km = target_monthly_km / 4.33
            goal = Goal("weekly_km", target_weekly_km, "km/week", deadline_weeks, goal_note)
            
        elif goal_type == "distance_event":
            # 距离目标
            distance_type = request.form.get("distance_type", "21.0975")
            deadline_weeks = _form_int("distance_deadline_weeks", 12)
            
            if distance_type in ["trail", "custom"]:
                target_distance = _form_float("custom_distance_km", 10.0)
            else:
                target_distance = float(distance_type)
            
            goal = Goal("distance_event", target_distance, "km", deadline_weeks, goal_note)
            
        elif goal_type == "time_goal":
            # 时间目标
            time_goal_distance_str = request.form.get("time_goal_distance", "10")
            deadline_weeks = _form_int("time_deadline_weeks", 12)
            
            if time_goal_distance_str == "custom":
                target_distance = _form_float("time_custom_distance", 15.0)
            else:
                target_distance = float(time_goal_distance_str)
            
            # 获取目标时间（空字符串按 0 处理，避免 int('') 报错）
            hours = _form_int("target_time_hours", 0)
            minutes = _form_int("target_time_minutes", 50)
            seconds = _form_int("target_time_seconds", 0)
            total_seconds = hours * 3600 + minutes * 60 + seconds
            
            time_note = f"｜目标时间 {hours}:{minutes:02d}:{seconds:02d}｜{target_distance}km"
            
            # 使用通用 time_event 类型，并保存目标距离
            goal = Goal(
                "time_event",
                total_seconds,
                "sec",
                deadline_weeks,
                (goal_note + time_note).strip(),
                target_distance_km=target_distance,
            )
            
        elif goal_type == "race_plan":
            # 比赛计划
            race_date_str = (request.form.get("race_date") or "").strip()
            if not race_date_str:
                flash("请选择比赛日期。")
                return redirect(url_for("index"))

            race_date = dt.date.fromisoformat(race_date_str)
            today = dt.date.today()
            days_left = (race_date - today).days
            if days_left < 7:
                flash("比赛日期太近（少于7天），建议改成更合理的日期或先做恢复训练。")
                return redirect(url_for("index"))

            deadline_weeks = int(math.ceil(days_left / 7.0))

            # 获取比赛距离
            race_distance_type = request.form.get("race_distance_type", "21.0975")
            if race_distance_type == "custom":
                race_distance_km = _form_float("race_custom_distance", 30.0)
            else:
                race_distance_km = float(race_distance_type)

            # 可选：目标时间
            hours = request.form.get("race_target_hours", "").strip()
            minutes = request.form.get("race_target_minutes", "").strip()
            seconds = request.form.get("race_target_seconds", "").strip()
            time_note = ""
            if hours or minutes or seconds:
                h = int(hours) if hours else 0
                m = int(minutes) if minutes else 0
                s = int(seconds) if seconds else 0
                time_note = f"｜目标时间 {h}:{m:02d}:{s:02d}"

            # 使用 distance_event 作为内部目标类型
            goal = Goal("distance_event", race_distance_km, "km", deadline_weeks, (goal_note + time_note).strip())
        
        else:
            # 默认：周跑量目标
            target_value = 20.0
            deadline_weeks = 8
            goal = Goal("weekly_km", target_value, "km/week", deadline_weeks, goal_note)

        # 处理当前跑步能力（任意距离）
        cur_distance = (request.form.get("current_run_distance") or "").strip()
        cur_hours = (request.form.get("current_run_hours") or "").strip()
        cur_minutes = (request.form.get("current_run_minutes") or "").strip()
        cur_seconds = (request.form.get("current_run_seconds") or "").strip()
        
        cur_5k = None
        if cur_distance and (cur_hours or cur_minutes or cur_seconds):
            try:
                distance = float(cur_distance)
                hours = int(cur_hours) if cur_hours else 0
                minutes = int(cur_minutes) if cur_minutes else 0
                seconds = int(cur_seconds) if cur_seconds else 0
                total_seconds = hours * 3600 + minutes * 60 + seconds
                
                if distance > 0 and total_seconds > 0:
                    # 使用 Riegel 公式推算 5K 成绩：T2 = T1 × (D2/D1)^1.06
                    # 这里 T1 是用户填写的时间，D1 是用户填写的距离，D2 是 5K
                    predicted_5k_seconds = total_seconds * math.pow(5.0 / distance, 1.06)
                    cur_5k = int(predicted_5k_seconds)
            except (ValueError, ZeroDivisionError):
                cur_5k = None

        # ---- 心率（可选）----
        def parse_int(name: str) -> int | None:
            s = (request.form.get(name) or "").strip()
            if not s:
                return None
            try:
                v = int(s)
                return v if v > 0 else None
            except ValueError:
                return None

        wearable_hr = WearableHR(
            hr_max=parse_int("hr_max"),
            hr_rest=parse_int("hr_rest"),
            hr_lthr=parse_int("hr_lthr"),
        )

        pref = Preferences(
            weekly_days=weekly_days,
            long_run_day=long_run_day,
            dislike_long_intervals=dislike_long_intervals,
            preferred_interval_seconds=preferred_interval_seconds,
            injury_risk=injury_risk,
            max_minutes_per_session=max_minutes
        )

        profile = UserProfile(
            name=name,
            current_weekly_km=current_weekly_km,
            longest_run_km=longest_run_km,
            current_5k_time_sec=cur_5k,
            preferences=pref,
            goal=goal,
            wearable_hr=wearable_hr
        )

        save_profile(profile)
        
        # 保存用户自定义的课表名称（如果有）
        custom_plan_name = request.form.get("plan_name", "").strip()
        if custom_plan_name:
            session["custom_plan_name"] = custom_plan_name
        
        # Phase 0: 写入恢复、约束、可用时间
        user_id = get_user_id()
        today_str = dt.date.today().isoformat()
        sh = request.form.get("sleep_hours")
        sq = request.form.get("sleep_quality")
        sl = request.form.get("stress_level")
        if sh is not None or sq is not None or sl is not None:
            db.upsert_daily_recovery(
                user_id=user_id,
                date=today_str,
                sleep_hours=float(sh) if sh else None,
                sleep_quality=int(sq) if sq else None,
                stress_level=int(sl) if sl else None,
            )
        db.upsert_profile_constraints(
            user_id=user_id,
            identity_type=request.form.get("identity_type") or None,
            max_session_min=max_minutes,
            allow_split=(request.form.get("allow_split") == "on"),
            preferred_days_per_week=weekly_days,
        )
        avail_weekday = request.form.get("avail_weekday")
        avail_start = request.form.get("avail_start_time")
        avail_end = request.form.get("avail_end_time")
        if avail_weekday is not None and str(avail_weekday).strip() != "":
            wd = int(avail_weekday)
            db.set_weekly_availability(user_id, [{
                "weekday": wd,
                "start_time": (avail_start or "").strip() or None,
                "end_time": (avail_end or "").strip() or None,
                "max_session_min": max_minutes,
                "is_active": True,
            }])
        return redirect(url_for("generate_plan"))

    # GET: 回显 Phase 0 数据
    user_id = get_user_id()
    today_str = dt.date.today().isoformat()
    constraints = db.get_profile_constraints(user_id) or {}
    availability_windows = db.get_weekly_availability(user_id) or []
    today_recovery = db.get_daily_recovery(user_id, today_str) or {}
    return render_template(
        "index.html",
        DAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],
        constraints=constraints,
        availability_windows=availability_windows,
        today_recovery=today_recovery,
    )


@app.route("/generate")
def generate_plan():
    profile = load_profile()
    if not profile:
        flash("请先填写信息。")
        return redirect(url_for("index"))

    coach = SmartCoach(profile)
    ok, msg = coach.feasibility_hint()

    # 顺便提示心率使用策略
    method = coach.zones.method
    if method == "lthr":
        hr_msg = "心率区间：使用 LTHR（阈值心率）计算（推荐）。"
    elif method == "hrr":
        hr_msg = "心率区间：使用 HRR（HRmax+HRrest）计算。"
    elif method == "hrmax":
        hr_msg = "心率区间：仅基于 HRmax 百分比（较粗略）。"
    else:
        hr_msg = "未提供足够心率信息：课表将以 RPE/描述为主（可选填 HRmax/HRrest/LTHR）。"

    flash(("✅ " if ok else "⚠️ ") + msg)
    flash("❤️ " + hr_msg)

    # === ADD START ===
    # 读取历史训练日志，计算统计并生成调整参数（骨架接口）
    user_id = get_user_id()
    adjustment_params = None
    tid_context = None
    
    # 尝试获取最近一周的日志（如果存在）
    today = dt.date.today()
    week_start_date = get_week_start(today)
    week_start = week_start_date.isoformat()
    week_logs = db.get_logs_by_week(user_id, week_start)
    
    if week_logs:
        # 计算周度统计
        weekly_stats = analytics.aggregate_week(week_logs)

        # 计算 ACWR（近 1 周 / 近 4 周平均），用于风险门控
        weekly_loads = []
        for i in range(3, -1, -1):
            wk_start_date = week_start_date - dt.timedelta(days=7 * i)
            wk_start = wk_start_date.isoformat()
            wk_logs = db.get_logs_by_week(user_id, wk_start)
            weekly_loads.append(analytics.weekly_internal_load(wk_logs))
        acwr_data = analytics.compute_acwr(weekly_loads)
        
        # 生成调整参数（暂时只记录，不真正使用）
        prefs_dict = {
            "injury_risk": profile.preferences.injury_risk,
            "weekly_days": profile.preferences.weekly_days
        }
        adjustment_params = adjuster.adjust_next_week_params(weekly_stats, prefs_dict, acwr_data)

        # 提供 TID 门控上下文（完成率/疼痛/ACWR）
        tid_context = {
            "completion_rate": weekly_stats.get("completion_rate"),
            "avg_pain_score": weekly_stats.get("avg_pain_score"),
            "pain_ge3_count": weekly_stats.get("pain_ge3_count"),
            "acwr": acwr_data.get("acwr"),
        }
        
        # 可以在这里记录调整参数（例如保存到数据库或日志）
        # 当前阶段：只计算，不真正应用到计划生成
        # TODO: 后续可将 adjustment_params 传入 coach.generate_plan() 实现真正的自适应
    # === ADD END ===

    plan = coach.generate_plan(start_date=dt.date.today(), tid_context=tid_context)
    
    # 生成课表信息
    plan_id = str(uuid.uuid4())[:8]  # 生成短 UUID
    
    # 获取用户自定义的课表名称（如果有）
    custom_plan_name = session.pop("custom_plan_name", None)
    
    # 根据目标类型生成课表名称
    goal = profile.goal
    race_date = None
    
    if goal.goal_type == "weekly_km":
        # 周跑量/月跑量目标
        if goal.target_value > 100:  # 可能是月跑量
            auto_plan_name = f"月跑量{goal.target_value * 4.33:.0f}km"
        else:
            auto_plan_name = f"周跑量{goal.target_value:.0f}km"
        goal_value = goal.target_value
        goal_unit = "km/week"
        
    elif goal.goal_type == "distance_event":
        # 距离目标
        distance = goal.target_value
        if abs(distance - 21.0975) < 0.1:
            auto_plan_name = "半程马拉松"
        elif abs(distance - 42.195) < 0.1:
            auto_plan_name = "全程马拉松"
        elif distance >= 50:
            auto_plan_name = f"{distance:.0f}km 越野"
        else:
            auto_plan_name = f"{distance:.0f}km距离目标"
        
        goal_value = goal.target_value
        goal_unit = "km"
        
        # 检查是否是比赛计划（通过 note 判断）
        if "目标时间" in goal.note:
            # 可能是比赛计划，计算比赛日期
            race_date_obj = dt.date.today() + dt.timedelta(days=goal.deadline_weeks * 7)
            auto_plan_name = f"{auto_plan_name}赛事 ({race_date_obj.strftime('%m/%d')})"
            race_date = race_date_obj.isoformat()
            
    elif goal.goal_type in ("time_5k", "time_event"):
        # 时间目标
        hours = int(goal.target_value // 3600)
        minutes = int((goal.target_value % 3600) // 60)
        seconds = int(goal.target_value % 60)
        
        if hours > 0:
            auto_plan_name = f"时间目标 {hours}:{minutes:02d}:{seconds:02d}"
        else:
            auto_plan_name = f"时间目标 {minutes}:{seconds:02d}"
        
        goal_value = goal.target_value
        goal_unit = "sec"
        
    else:
        # 默认
        auto_plan_name = f"{goal.target_value:.0f}km 训练计划"
        goal_value = goal.target_value
        goal_unit = "km"
    
    # 使用自定义名称或自动名称
    plan_name = custom_plan_name if custom_plan_name else auto_plan_name
    
    # 检查课表冲突
    conflict = db.check_plan_conflict(
        user_id=get_user_id(),
        goal_type=goal.goal_type,
        goal_value=goal_value,
        race_date=race_date
    )
    
    if conflict:
        flash(f"⚠️ 检测到冲突：已有课表「{conflict['plan_name']}」目标相同或被包含。如需保存新课表，请先删除旧课表。")
        return redirect(url_for("view_plans"))
    
    # 保存计划
    save_plan(
        plan=plan,
        plan_id=plan_id,
        plan_name=plan_name,
        goal_type=goal.goal_type,
        goal_value=goal_value,
        goal_unit=goal_unit,
        deadline_weeks=goal.deadline_weeks,
        race_date=race_date
    )

    # Phase 0: 写入 plan_decision_log（当次输入快照 + 规则触发信息）
    context_snapshot = {
        "profile": {
            "current_weekly_km": profile.current_weekly_km,
            "longest_run_km": profile.longest_run_km,
            "weekly_days": profile.preferences.weekly_days,
            "injury_risk": profile.preferences.injury_risk,
            "goal_type": profile.goal.goal_type,
            "deadline_weeks": profile.goal.deadline_weeks,
        },
        "tid_context": tid_context,
    }
    rules_triggered = adjustment_params if adjustment_params else {}
    db.insert_plan_decision_log(
        user_id=get_user_id(),
        plan_date=dt.date.today().isoformat(),
        context_json=context_snapshot,
        rules_json=rules_triggered,
        explanation=None,
    )

    # 将课表信息保存到 session，用于成功页面显示
    session["new_plan_id"] = plan_id
    session["new_plan_name"] = plan_name
    
    return redirect(url_for("plan_created"))


@app.route("/plan_created")
def plan_created():
    """课表创建成功页面"""
    plan_id = session.pop("new_plan_id", None)
    plan_name = session.pop("new_plan_name", None)
    
    if not plan_id or not plan_name:
        flash("请先创建课表")
        return redirect(url_for("index"))
    
    return render_template("plan_created.html", plan_id=plan_id, plan_name=plan_name)


@app.route("/plans")
def view_plans():
    """显示所有课表列表"""
    try:
        user_id = get_user_id()
        plans = db.get_all_plan_metadata(user_id)
        
        # 确保 plans 是一个列表（如果查询失败可能返回 None）
        if plans is None:
            plans = []
        
        return render_template("plans.html", plans=plans)
    except Exception as e:
        # 记录错误并返回空列表
        print(f"Error loading plans: {e}")
        flash("加载课表时出现错误，请重试。")
        return render_template("plans.html", plans=[])


@app.route("/plans/<plan_id>/activate")
def activate_plan(plan_id: str):
    """激活指定课表"""
    user_id = get_user_id()
    success = db.set_active_plan(user_id, plan_id)
    
    if success:
        flash(f"✅ 已切换到课表「{plan_id}」")
    else:
        flash("❌ 切换失败，课表不存在")
    
    return redirect(url_for("view_plans"))


@app.route("/plans/<plan_id>/delete")
def delete_plan_route(plan_id: str):
    """删除指定课表"""
    user_id = get_user_id()
    success = db.delete_plan_by_id(user_id, plan_id)
    
    if success:
        flash(f"✅ 已删除课表")
    else:
        flash("❌ 删除失败，课表不存在")
    
    return redirect(url_for("view_plans"))


@app.route("/plan")
@app.route("/plans/<plan_id>")
def view_plan(plan_id: Optional[str] = None):
    user_id = get_user_id()
    
    # 如果没有指定 plan_id，则使用当前活跃的课表
    if plan_id is None:
        plan_id = db.get_active_plan_id(user_id)
        if plan_id is None:
            flash("没有活跃的课表，请先创建或激活一个课表。")
            return redirect(url_for("view_plans"))
    
    # 加载课表元数据
    all_metadata = db.get_all_plan_metadata(user_id)
    current_plan_meta = None
    for meta in all_metadata:
        if meta["plan_id"] == plan_id:
            current_plan_meta = meta
            break
    
    if current_plan_meta is None:
        flash("课表不存在。")
        return redirect(url_for("view_plans"))
    
    plan = load_plan(plan_id)
    if not plan:
        flash("没有找到训练计划，请先创建课表。")
        return redirect(url_for("view_plans"))
    profile = load_profile()
    if not profile:
        return redirect(url_for("index"))

    # 使用新功能：获取训练统计信息和生成图表
    training_stats = plan.get_training_stats()
    progress_chart = plan.generate_progress_chart()
    
    # 计算ACWR（急性/慢性负荷比）
    acwr_data = plan.calculate_acwr()
    
    # === ADD START ===
    # 读取所有训练日志并构造 log_map
    user_id = get_user_id()
    log_map = {}
    all_logs_by_week = {}  # 用于周度统计
    
    # 为计划中的每一周读取日志
    for wk in range(plan.weeks):
        week_start_date = plan.start_date + dt.timedelta(days=wk * 7)
        week_start = week_start_date.isoformat()
        week_logs = db.get_logs_by_week(user_id, week_start)
        all_logs_by_week[week_start] = week_logs
        
        # 将日志按 workout_id 索引
        for log in week_logs:
            log_map[log["workout_id"]] = log
    
    # 为每个 workout 附加日志信息
    workouts_with_logs = []
    for workout in plan.workouts:
        workout_dict = {
            "workout": workout,
            "log": log_map.get(workout.workout_id) if workout.workout_id else None
        }
        workouts_with_logs.append(workout_dict)
    
    # 计算当前周的统计（用于显示）
    today = dt.date.today()
    current_week_start_date = get_week_start(today)
    current_week_start = current_week_start_date.isoformat()
    current_week_logs = all_logs_by_week.get(current_week_start, [])
    current_week_stats = analytics.aggregate_week(current_week_logs)
    # === ADD END ===
    
    # 构建模板期望的月份/周格结构：每个 month 包含 year, month, weeks(每周7个cell)
    months_range = month_range(plan.start_date, plan.start_date + dt.timedelta(days=plan.weeks * 7 - 1))
    months = []

    for (year, month) in months_range:
        month_start = dt.date(year, month, 1)
        _, days_in_month = calendar.monthrange(year, month)
        last_day = dt.date(year, month, days_in_month)

        # 从包含当月第一天的周的星期一开始显示
        first_day = month_start - dt.timedelta(days=month_start.weekday())
        weeks = []
        day = first_day

        while True:
            week = []
            for _ in range(7):
                in_month = (day.month == month)
                # === ADD START ===
                # 匹配当天的 workouts 并附加日志信息
                day_workouts = []
                for w_dict in workouts_with_logs:
                    if w_dict["workout"].date == day:
                        day_workouts.append(w_dict)
                # === ADD END ===
                week.append({
                    "date": day,
                    "in_month": in_month,
                    "workouts": day_workouts,  # 现在是包含 log 的字典列表
                })
                day += dt.timedelta(days=1)
            weeks.append(week)
            # 当我们已跨过当月最后一天并且 day 回到下一周的星期一时，停止
            if day > last_day and day.weekday() == 0:
                break

        months.append({"year": year, "month": month, "weeks": weeks})

    return render_template("plan.html",
                           plan=plan,
                           profile=profile,
                           months=months,
                           training_stats=training_stats,
                           progress_chart=progress_chart,
                           acwr_data=acwr_data,
                           current_week_stats=current_week_stats,
                           current_plan_meta=current_plan_meta)  # === ADD: 传递课表元数据 ===


@app.route("/reset")
def reset():
    # 只清空会话，不删除课表（用户可以在课表管理页面单独删除）
    session.clear()
    
    flash("已清空会话数据。如需删除课表，请前往「我的课表」页面。")
    return redirect(url_for("view_plans"))


# === REMOVE START ===
# 已移除 /set_level 路由：不再使用 level 概念（后续将用 preferences.strategy 替代）
# === REMOVE END ===


# === ADD START ===
def find_workout_in_plans(user_id: int, workout_id: str, date: str) -> Optional[Dict[str, Any]]:
    """
    从 plans 表中查找指定 workout_id 对应的 planned_json。
    
    参数：
        user_id: 用户 ID
        workout_id: 训练课唯一标识
        date: 训练日期（ISO 格式字符串）
    
    返回：
        找到的 workout 字典（包含完整信息），如果找不到则返回 None
    """
    # 计算该日期所在周的开始日期
    workout_date = dt.date.fromisoformat(date)
    week_start_date = get_week_start(workout_date)
    week_start = week_start_date.isoformat()
    
    # 获取当周计划
    week_plan = db.get_plan(user_id, week_start)
    if not week_plan:
        return None
    
    # 在 workouts 列表中查找匹配的 workout_id
    for workout in week_plan.get("workouts", []):
        if workout.get("workout_id") == workout_id:
            return workout
    
    return None
# === ADD END ===


@app.route("/submit_feedback", methods=["POST"])
def submit_feedback():
    """
    提交训练反馈，写入 workout_logs 表。
    
    前端应提交的字段（JSON）：
    - workout_id (必需): 训练课唯一标识
    - date (必需): 训练日期，ISO 格式字符串（如 "2025-01-20"）
    - status (必需): 状态，如 "completed", "skipped", "partial"
    - rpe (可选): 主观运动强度评分，1-10
    - pain_score (可选): 疼痛评分，0-10
    - pain_area (可选): 疼痛部位，文本
    - notes (可选): 备注文本
    - actual_duration_min (可选): 实际训练时长（分钟）
    - actual_distance_km (可选): 实际训练距离（公里）
    - avg_hr (可选): 平均心率
    
    返回 JSON: {ok: true} 或 {ok: false, error: "错误信息"}
    """
    try:
        # 解析请求数据
        if not request.is_json:
            return jsonify({"ok": False, "error": "请求必须是 JSON 格式"}), 400
        
        data = request.get_json()
        if not data:
            return jsonify({"ok": False, "error": "请求体为空"}), 400
        
        # 校验必需字段
        workout_id = data.get("workout_id")
        date = data.get("date")
        status = data.get("status", "completed")  # 默认为 completed
        
        if not workout_id:
            return jsonify({"ok": False, "error": "缺少必需字段: workout_id"}), 400
        if not date:
            return jsonify({"ok": False, "error": "缺少必需字段: date"}), 400
        
        # 验证日期格式
        try:
            workout_date = dt.date.fromisoformat(date)
        except ValueError:
            return jsonify({"ok": False, "error": "日期格式错误，应为 ISO 格式（如 2025-01-20）"}), 400
        
        # 获取用户 ID
        user_id = get_user_id()
        
        # 从 plans 表中查找对应的 planned_json
        planned_workout = find_workout_in_plans(user_id, workout_id, date)
        planned_json = {}
        
        if planned_workout:
            # 移除 workout_id（因为那是数据库用的标识符，不是计划内容的一部分）
            planned_json = {k: v for k, v in planned_workout.items() if k != "workout_id"}
        else:
            # 找不到对应的计划，记录警告但继续处理
            # 可以在这里记录日志或发送警告
            planned_json = {
                "warning": f"未找到 workout_id={workout_id} 对应的计划，可能计划已被修改或删除"
            }
        
        # 组装 actual_json（实际执行情况）
        actual_json = {}
        
        # 处理可选字段
        if "actual_duration_min" in data and data["actual_duration_min"] is not None:
            try:
                actual_json["duration_min"] = float(data["actual_duration_min"])
            except (ValueError, TypeError):
                pass  # 忽略无效值
        
        if "actual_distance_km" in data and data["actual_distance_km"] is not None:
            try:
                actual_json["distance_km"] = float(data["actual_distance_km"])
            except (ValueError, TypeError):
                pass
        
        if "avg_hr" in data and data["avg_hr"] is not None:
            try:
                actual_json["avg_hr"] = int(data["avg_hr"])
            except (ValueError, TypeError):
                pass
        
        if "notes" in data and data["notes"]:
            actual_json["notes"] = str(data["notes"]).strip()
        
        # 如果 actual_json 为空，设为 None
        if not actual_json:
            actual_json = None
        
        # 处理 RPE（兼容旧格式和新格式）
        rpe = None
        if "rpe" in data and data["rpe"] is not None:
            try:
                rpe_val = int(data["rpe"])
                if 1 <= rpe_val <= 10:
                    rpe = rpe_val
            except (ValueError, TypeError):
                pass
        
        # 处理疼痛评分（兼容旧格式的 injury 字段）
        pain_score = None
        if "pain_score" in data and data["pain_score"] is not None:
            try:
                pain_val = int(data["pain_score"])
                if 0 <= pain_val <= 10:
                    pain_score = pain_val
            except (ValueError, TypeError):
                pass
        elif "injury" in data:  # 兼容旧格式
            injury_map = {"none": 0, "slight": 2, "moderate": 5, "severe": 8}
            pain_score = injury_map.get(data["injury"])
        
        # 处理疼痛部位
        pain_area = None
        if "pain_area" in data and data["pain_area"]:
            pain_area = str(data["pain_area"]).strip()
        
        # 验证 status
        valid_statuses = ["completed", "skipped", "partial", "missed"]
        if status not in valid_statuses:
            status = "completed"  # 默认值
        
        # 写入数据库
        db.upsert_workout_log(
            user_id=user_id,
            workout_id=workout_id,
            date=date,
            planned_json=planned_json,
            actual_json=actual_json,
            status=status,
            rpe=rpe,
            pain_score=pain_score,
            pain_area=pain_area
        )
        
        return jsonify({"ok": True})
    
    except Exception as e:
        # 记录错误日志（生产环境应使用 proper logging）
        import traceback
        traceback.print_exc()
        return jsonify({"ok": False, "error": f"服务器错误: {str(e)}"}), 500


# ---------- Phase 0: 最小 API（JSON） ----------

@app.route("/api/recovery", methods=["GET", "POST"])
def api_recovery():
    """POST: 写入/更新当日恢复数据；GET: 查询（可选 date 或 start_date/end_date）。"""
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
        data = request.get_json() or {}
        date = data.get("date") or dt.date.today().isoformat()
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            return jsonify({"ok": False, "error": "date 格式应为 ISO"}), 400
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
    # GET
    date = request.args.get("date")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if date:
        rec = db.get_daily_recovery(user_id, date)
        return jsonify({"ok": True, "data": rec})
    if start_date and end_date:
        recs = db.get_daily_recovery_range(user_id, start_date, end_date)
        return jsonify({"ok": True, "data": recs})
    # 默认返回今日
    today = dt.date.today().isoformat()
    rec = db.get_daily_recovery(user_id, today)
    return jsonify({"ok": True, "data": rec})


@app.route("/api/availability", methods=["GET", "POST"])
def api_availability():
    """POST: 更新 constraints + weekly windows（JSON: constraints + windows）；GET: 返回 constraints + windows。"""
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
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


@app.route("/api/injury", methods=["GET", "POST"])
def api_injury():
    """POST: 新增一条 injury 记录；GET: 返回当前用户 injury 列表（默认仅未结束）。"""
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
        data = request.get_json() or {}
        start_date = data.get("start_date") or dt.date.today().isoformat()
        try:
            dt.date.fromisoformat(start_date)
        except ValueError:
            return jsonify({"ok": False, "error": "start_date 格式应为 ISO"}), 400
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


@app.route("/api/session", methods=["GET", "POST"])
def api_session():
    """POST: 新增一条 training_session；GET: 列表（可选 start_date/end_date）。"""
    user_id = get_user_id()
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
        data = request.get_json() or {}
        date = data.get("date") or dt.date.today().isoformat()
        activity_type = data.get("activity_type") or "run"
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            return jsonify({"ok": False, "error": "date 格式应为 ISO"}), 400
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


# ========== Phase 0: 数据闭环 API ==========

@app.route("/api/performance", methods=["GET", "POST"])
def api_performance():
    """
    成绩记录接口
    
    POST: 写入一条成绩记录
    请求体：
    {
        "distance_km": 10.0,
        "time_seconds": 3300,
        "performance_date": "2026-02-06",  // 可选，默认今天
        "source": "race",  // race/training/test，默认 training
        "reliability": 1.0,  // 0-1，可选
        "avg_hr": 165,  // 可选
        "notes": "城市马拉松"  // 可选
    }
    
    响应：
    {
        "ok": true,
        "id": 123,
        "capability_summary": {
            "best_5k": {...},
            "best_10k": {...},
            "recent_performance": {...}
        }
    }
    
    GET: 获取最近成绩列表
    参数：limit（可选，默认 10）
    """
    user_id = get_user_id()
    
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
        
        data = request.get_json() or {}
        
        # 必需字段
        distance_km = data.get("distance_km")
        time_seconds = data.get("time_seconds")
        
        if not distance_km or not time_seconds:
            return jsonify({"ok": False, "error": "缺少必需字段：distance_km, time_seconds"}), 400
        
        try:
            distance_km = float(distance_km)
            time_seconds = int(time_seconds)
            
            if distance_km <= 0 or time_seconds <= 0:
                return jsonify({"ok": False, "error": "距离和时间必须大于 0"}), 400
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "distance_km 或 time_seconds 格式错误"}), 400
        
        # 可选字段
        performance_date = data.get("performance_date", dt.date.today().isoformat())
        source = data.get("source", "training")
        reliability = float(data.get("reliability", 1.0))
        avg_hr = data.get("avg_hr")
        notes = data.get("notes")
        
        # 插入成绩记录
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
        
        # 获取当前能力摘要
        capability_summary = db.get_capability_summary(user_id)
        
        return jsonify({
            "ok": True,
            "id": perf_id,
            "capability_summary": capability_summary
        })
    
    # GET 请求
    limit = int(request.args.get("limit", 10))
    performances = db.get_recent_performances(user_id, limit)
    
    return jsonify({
        "ok": True,
        "data": performances,
        "count": len(performances)
    })


@app.route("/api/training_log", methods=["GET", "POST"])
def api_training_log():
    """
    训练记录接口
    
    POST: 写入一次训练记录
    请求体：
    {
        "training_date": "2026-02-06",  // 可选，默认今天
        "distance_km": 8.5,
        "duration_min": 52.0,
        "rpe": 6,  // 1-10，建议必填（用于 session-RPE 监控）
        "avg_hr": 155,  // 可选
        "pain_score": 0,  // 0-10，默认 0
        "pain_area": null,  // 可选
        "notes": "感觉不错"  // 可选
    }
    
    响应：
    {
        "ok": true,
        "id": 456,
        "session_load": 312.0,  // RPE × duration (Foster 2001)
        "intensity_category": "moderate",  // low/moderate/high
        "avg_pace": "6:07/km"
    }
    
    GET: 获取训练记录
    参数：start_date, end_date
    
    设计说明：
    - session_load（内部负荷）= RPE × duration，来自 Foster et al. (2001)
    - intensity_category 基于 RPE 分档（参考 Seiler 2010）
    - avg_pace 从 distance/duration 自动推导（外部负荷，Impellizzeri 2019）
    """
    user_id = get_user_id()
    
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"ok": False, "error": "需要 JSON"}), 400
        
        data = request.get_json() or {}
        
        # 必需字段
        distance_km = data.get("distance_km")
        duration_min = data.get("duration_min")
        
        if not distance_km or not duration_min:
            return jsonify({"ok": False, "error": "缺少必需字段：distance_km, duration_min"}), 400
        
        try:
            distance_km = float(distance_km)
            duration_min = float(duration_min)
            
            if distance_km <= 0 or duration_min <= 0:
                return jsonify({"ok": False, "error": "距离和时长必须大于 0"}), 400
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "字段格式错误"}), 400
        
        # 可选字段
        training_date = data.get("training_date", dt.date.today().isoformat())
        rpe = data.get("rpe")
        avg_hr = data.get("avg_hr")
        pain_score = int(data.get("pain_score", 0))
        pain_area = data.get("pain_area")
        notes = data.get("notes")
        
        # 插入训练记录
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
        
        # 计算派生指标
        session_load = analytics.compute_session_load(rpe, duration_min)
        avg_pace_sec = (duration_min * 60) / distance_km
        avg_pace_str = f"{int(avg_pace_sec // 60)}:{int(avg_pace_sec % 60):02d}/km"
        
        # 强度分类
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
    
    # GET 请求
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    
    if not start_date or not end_date:
        # 默认查询最近 30 天
        end_date = dt.date.today().isoformat()
        start_date = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    
    logs = db.get_training_logs_range(user_id, start_date, end_date)
    
    return jsonify({
        "ok": True,
        "data": logs,
        "count": len(logs)
    })


@app.route("/api/plan/generate", methods=["POST", "GET"])
def api_plan_generate():
    """
    目标驱动 + 训练史约束的 8 周训练计划生成（5K/10K/半马/全马）。

    POST 请求体（JSON）：
    {
        "goal_distance_km": 5.0,        // 必填：5 | 10 | 21.0975 | 42.195
        "target_time_sec": 1020,        // 可选：目标完赛时间（秒）
        "weekly_days": 4,               // 可选，默认 4
        "use_training_history": true    // 可选，默认 true：从 DB 拉取近期训练记录
    }

    GET 参数：goal_distance_km, weekly_days, use_training_history

    响应：
    {
        "ok": true,
        "overall_explanation": "...",   // 自然语言解释 + 文献引用
        "weeks": [
            {
                "week_number": 1,
                "phase": "base",
                "total_distance_km": 32.0,
                "total_duration_min": 200,
                "explanation": "...",
                "workouts": [
                    { "day": 0, "workout_type": "interval", "description": "...", ... }
                ]
            }
        ]
    }

    设计依据：Casado 2022, Seiler 2009, Billat 2001, Rønnestad 2014, Gabbett 2016.
    """
    user_id = get_user_id()

    if request.method == "POST" and request.is_json:
        data = request.get_json() or {}
    else:
        data = request.args

    goal_distance_km = data.get("goal_distance_km")
    if goal_distance_km is None:
        return jsonify({"ok": False, "error": "缺少 goal_distance_km（5 | 10 | 21.0975 | 42.195）"}), 400
    try:
        goal_distance_km = float(goal_distance_km)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "goal_distance_km 必须为数字"}), 400

    weekly_days = int(data.get("weekly_days", 4))
    use_training_history = data.get("use_training_history", True) if data.get("use_training_history") is not False else True
    target_time_sec = data.get("target_time_sec")
    if target_time_sec is not None:
        try:
            target_time_sec = float(target_time_sec)
        except (TypeError, ValueError):
            target_time_sec = None

    # 训练史：从 DB 取最近约 8 周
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
    else:
        training_logs = []

    try:
        weeks, overall_explanation = generate_plan_8_weeks(
            goal_distance_km=goal_distance_km,
            training_logs=training_logs,
            weekly_days=weekly_days,
            target_time_sec=target_time_sec,
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    # 序列化为 JSON 友好结构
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


@app.route("/api/weekly_stats", methods=["GET"])
def api_weekly_stats():
    """
    周度训练统计接口
    
    查询参数：
    - end_date: 结束日期（ISO 格式，默认今天）
    - num_weeks: 周数（默认 4）
    
    响应：
    {
        "ok": true,
        "weeks": [
            {
                "week_start": "2026-01-27",
                "week_end": "2026-02-02",
                "total_distance_km": 35.2,
                "total_duration_min": 215.0,
                "total_load": 1290.0,  // sRPE 总和（Foster 2001）
                "intensity_distribution": {
                    "low_percent": 75.3,
                    "moderate_percent": 14.2,
                    "high_percent": 10.5
                },
                "completed_sessions": 4,
                "avg_pain_score": 0.5,
                "pain_incidents": 0  // pain_score >= 3 的次数
            },
            ...
        ],
        "acwr": {
            "acwr": 1.12,  // 急性/慢性负荷比（Gabbett 2016）
            "acute": 1290.0,  // 近 1 周
            "chronic": 1150.0,  // 近 4 周平均
            "risk_level": "moderate"  // low/moderate/high/very_high
        },
        "summary": {
            "avg_completion_rate": 0.85,
            "total_sessions": 16,
            "total_distance_km": 140.5,
            "avg_intensity_distribution": {
                "low": 76.2,
                "moderate": 13.8,
                "high": 10.0
            }
        }
    }
    
    设计依据：
    - ACWR 监控基于 Gabbett (2016)，> 1.5 伤病风险显著增加
    - 强度分布参考 Seiler (2010) 极化训练模型（80/20）
    - session-RPE 来自 Foster (2001)
    """
    user_id = get_user_id()
    
    # 解析参数
    end_date_str = request.args.get("end_date", dt.date.today().isoformat())
    num_weeks = int(request.args.get("num_weeks", 4))
    
    try:
        end_date = dt.date.fromisoformat(end_date_str)
    except ValueError:
        return jsonify({"ok": False, "error": "end_date 格式错误"}), 400
    
    # 计算各周数据
    weekly_stats = []
    weekly_loads = []
    total_sessions = 0
    total_distance = 0.0
    completion_rates = []
    
    for i in range(num_weeks - 1, -1, -1):
        week_end = end_date - dt.timedelta(days=i * 7)
        week_start = week_end - dt.timedelta(days=6)
        
        # 调整到周一
        days_since_monday = week_start.weekday()
        week_start = week_start - dt.timedelta(days=days_since_monday)
        week_end = week_start + dt.timedelta(days=6)
        
        # 获取本周训练记录
        logs = db.get_weekly_training_logs(user_id, week_start.isoformat())
        
        if logs:
            # 计算周统计
            week_total_distance = sum(log['distance_km'] for log in logs if log['distance_km'])
            week_total_duration = sum(log['duration_min'] for log in logs if log['duration_min'])
            week_total_load = sum(log['session_load'] for log in logs if log['session_load'])
            
            # 疼痛事件
            pain_incidents = sum(1 for log in logs if log.get('pain_score', 0) >= 3)
            pain_scores = [log['pain_score'] for log in logs if log.get('pain_score') is not None]
            avg_pain = sum(pain_scores) / len(pain_scores) if pain_scores else 0
            
            # 强度分布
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
                completion_rates.append(1.0)  # 简化：有记录就算完成
        else:
            # 没有训练记录的周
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
    
    # 计算 ACWR（Gabbett 2016）
    # 注：acwr_data 先是固定键的 dict（acwr/acute/chronic），后续会动态添加 risk_level。
    # 为避免 Pylance 对键和值类型的静态推断冲突，这里做一次类型宽化。
    acwr_data_raw = analytics.compute_acwr(weekly_loads)
    acwr_data: Dict[str, Any] = dict(acwr_data_raw)
    
    # 风险等级评估
    acwr_value = acwr_data['acwr']
    if acwr_value < 0.8:
        risk_level = 'low'  # 训练不足
    elif acwr_value <= 1.3:
        risk_level = 'moderate'  # 安全范围
    elif acwr_value <= 1.5:
        risk_level = 'high'  # 风险升高
    else:
        risk_level = 'very_high'  # 高风险（Gabbett 2016: 伤病风险增加 2-4 倍）
    
    acwr_data["risk_level"] = risk_level
    
    # 汇总统计
    if weekly_stats:
        avg_completion = sum(completion_rates) / len(completion_rates) if completion_rates else 0
        
        # 平均强度分布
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


@app.route("/export.ics")
def export_ics():
    """Export the generated training plan as a simple ICS calendar file.

    The template `plan.html` links to `url_for('export_ics')`, so provide this
    endpoint. If no plan exists, redirect back with a flash message.
    """
    plan = load_plan()
    profile = load_profile()
    if not plan:
        flash("还没有计划可导出，请先生成。")
        return redirect(url_for("index"))

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//RunningCouch//EN"]
    now = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    for w in plan.workouts:
        uid = f"{w.date.isoformat()}-{w.kind}@runningcouch.local"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now}",
            # Use all-day event for the workout date
            f"DTSTART;VALUE=DATE:{w.date.strftime('%Y%m%d')}",
            f"SUMMARY:{w.summary}",
            f"DESCRIPTION:类型={w.kind}；公里={w.planned_km}；预计分钟={w.planned_minutes}",
            "END:VEVENT",
        ]

    lines.append("END:VCALENDAR")
    ics = "\r\n".join(lines)

    resp = make_response(ics)
    resp.headers["Content-Type"] = "text/calendar; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=running_plan.ics"
    return resp


@app.route("/export.csv")
def export_csv():
    """Export plan as CSV. Each row: date, kind, km, minutes, summary, segments (joined)."""
    plan = load_plan()
    profile = load_profile()
    if not plan:
        flash("还没有计划可导出，请先生成。")
        return redirect(url_for("index"))

    import io, csv

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "kind", "km", "minutes", "summary", "segments"])

    for w in plan.workouts:
        seg_texts = []
        for s in w.segments:
            parts = [s.title]
            if s.minutes:
                parts.append(f"{s.minutes}min")
            if s.reps:
                parts.append(f"{s.reps}x{ s.work_sec or '' }/{ s.rest_sec or '' }")
            if s.zone:
                parts.append(s.zone)
            if s.note:
                parts.append(s.note)
            seg_texts.append(" ".join(filter(None, parts)))

        writer.writerow([w.date.isoformat(), w.kind, f"{w.planned_km}", f"{w.planned_minutes}", w.summary, " | ".join(seg_texts)])

    csv_data = buf.getvalue()
    resp = make_response(csv_data)
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=running_plan.csv"
    return resp


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
