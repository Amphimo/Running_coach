"""
VDOT Training System Flask API
===============================

RESTful API 接口设计，用于：
1. 提交历史成绩 → 计算 VDOT
2. 生成训练计划 → 返回详细计划 + 解释
3. 提交训练反馈 → 负荷监控 + 自适应调整
4. 查询训练洞察 → 可解释的建议

Author: AI Training System
Date: 2026-02-06
"""

from flask import Blueprint, request, jsonify
from typing import Dict, Any, List
import datetime as dt
import json

from .vdot_engine import (
    Performance, VDOTCalculator, TrainingPlanGenerator,
    TrainingPhase, TrainingZoneCalculator
)

# 创建 Blueprint
vdot_api = Blueprint('vdot_api', __name__, url_prefix='/api/vdot')


# ============================================================================
# API 1: 提交成绩 & 计算 VDOT
# ============================================================================

@vdot_api.route('/performance', methods=['POST'])
def submit_performance():
    """
    提交跑步成绩，计算 VDOT
    
    请求体（JSON）:
    {
        "distance_km": 10.0,
        "time_seconds": 3300,  # 或分别提供 hours, minutes, seconds
        "performance_date": "2026-01-15",  # 可选
        "source": "race",  # race/training/test
        "reliability": 1.0,  # 0-1，可选
        "notes": "城市马拉松"
    }
    
    响应（JSON）:
    {
        "ok": true,
        "vdot": 45.2,
        "performance_id": 123,
        "predicted_times": {
            "5k": "25:30",
            "10k": "53:45",
            "half_marathon": "1:57:30",
            "marathon": "4:08:45"
        },
        "explanation": "基于你的 10K 成绩 55:00，计算得出 VDOT 45.2..."
    }
    
    参考文献：
    Scudamore et al. (2018). 验证了使用成绩推算 VO₂max/VDOT 的准确性。
    """
    try:
        data = request.get_json()
        
        # 解析距离
        distance_km = float(data.get('distance_km', 0))
        
        # 解析时间
        if 'time_seconds' in data:
            time_seconds = int(data['time_seconds'])
        else:
            hours = int(data.get('hours', 0))
            minutes = int(data.get('minutes', 0))
            seconds = int(data.get('seconds', 0))
            time_seconds = hours * 3600 + minutes * 60 + seconds
        
        if distance_km <= 0 or time_seconds <= 0:
            return jsonify({
                "ok": False,
                "error": "距离和时间必须大于 0"
            }), 400
        
        # 创建 Performance 对象
        performance = Performance(
            distance_km=distance_km,
            time_seconds=time_seconds,
            date=data.get('performance_date'),
            reliability=float(data.get('reliability', 1.0))
        )
        
        # 计算 VDOT
        vdot = VDOTCalculator.calculate_vdot(performance)
        
        # 预测其他距离成绩
        predicted_times = {
            '5k': _format_time(VDOTCalculator.predict_race_time(vdot, 5.0)),
            '10k': _format_time(VDOTCalculator.predict_race_time(vdot, 10.0)),
            'half_marathon': _format_time(VDOTCalculator.predict_race_time(vdot, 21.0975)),
            'marathon': _format_time(VDOTCalculator.predict_race_time(vdot, 42.195))
        }
        
        # 生成解释
        pace_per_km = performance.pace_per_km
        pace_str = f"{int(pace_per_km // 60)}:{int(pace_per_km % 60):02d}"
        
        explanation = f"""
基于你的 {distance_km}K 成绩 {_format_time(time_seconds)}（配速 {pace_str}/km），
使用 Jack Daniels' VDOT 模型计算得出你的 VDOT 评分为 {vdot:.1f}。

这意味着你具备以下水平：
- 5K 潜力：{predicted_times['5k']}
- 10K 潜力：{predicted_times['10k']}
- 半马潜力：{predicted_times['half_marathon']}
- 全马潜力：{predicted_times['marathon']}

注：预测基于 Riegel (1981) 距离等效公式，实际成绩可能因训练程度、比赛策略等因素有所差异。
        """.strip()
        
        # TODO: 保存到数据库
        # performance_id = db.insert_user_performance(...)
        # db.insert_vdot_history(...)
        
        return jsonify({
            "ok": True,
            "vdot": round(vdot, 1),
            "performance_id": None,  # TODO: 实际 ID
            "predicted_times": predicted_times,
            "explanation": explanation,
            "training_zones": _get_zone_summary(vdot)
        })
    
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500


# ============================================================================
# API 2: 生成训练计划
# ============================================================================

@vdot_api.route('/generate_plan', methods=['POST'])
def generate_training_plan():
    """
    基于当前成绩和目标生成训练计划
    
    请求体（JSON）:
    {
        "current_performance": {
            "distance_km": 10.0,
            "time_seconds": 3300
        },
        "goal": {
            "distance_km": 21.0975,
            "time_seconds": 6600  # 可选，不填则自动提升
        },
        "weeks": 12,
        "weekly_days": 4,
        "current_weekly_km": 30.0
    }
    
    响应（JSON）:
    {
        "ok": true,
        "plan_id": "abc123",
        "current_vdot": 45.2,
        "target_vdot": 47.8,
        "weeks": 12,
        "weekly_plans": [
            {
                "week": 1,
                "phase": "base",
                "volume_km": 32.5,
                "duration_min": 180,
                "workouts": [
                    {
                        "type": "easy",
                        "description": "恢复跑",
                        "distance_km": 6.5,
                        "duration_min": 40,
                        "pace": "6:10/km",
                        "zone": "easy",
                        "purpose": "建立有氧基础"
                    },
                    ...
                ],
                "explanation": "【第 1 周 - 基础期】训练理念：重点建立有氧基础...",
                "scientific_rationale": ["Seiler 2010", "Daniels 1979"]
            },
            ...
        ],
        "overall_explanation": "基于你的 10K 55:00 成绩，VDOT 45.2...",
        "feasibility_assessment": {
            "feasible": true,
            "confidence": 0.85,
            "warnings": [],
            "recommendations": ["建议每 3-4 周安排恢复周"]
        }
    }
    """
    try:
        data = request.get_json()
        
        # 解析当前成绩
        perf_data = data.get('current_performance', {})
        current_perf = Performance(
            distance_km=float(perf_data['distance_km']),
            time_seconds=int(perf_data['time_seconds'])
        )
        
        # 解析目标
        goal_data = data.get('goal', {})
        goal_distance = float(goal_data['distance_km'])
        goal_time = goal_data.get('time_seconds')
        if goal_time:
            goal_time = int(goal_time)
        
        # 训练参数
        weeks = int(data.get('weeks', 12))
        weekly_days = int(data.get('weekly_days', 4))
        current_weekly_km = float(data.get('current_weekly_km', 20.0))
        
        # 创建生成器
        generator = TrainingPlanGenerator(
            current_performance=current_perf,
            goal_distance=goal_distance,
            goal_time=goal_time
        )
        
        # 生成计划
        weekly_plans = generator.generate_plan(
            weeks=weeks,
            weekly_days=weekly_days,
            current_weekly_km=current_weekly_km
        )
        
        # 转换为 API 响应格式
        response_plans = []
        for plan in weekly_plans:
            response_plans.append({
                "week": plan.week_number,
                "phase": plan.phase.value,
                "volume_km": plan.total_distance,
                "duration_min": plan.total_duration,
                "workouts": plan.workouts,
                "explanation": plan.explanation,
                "scientific_rationale": [
                    "Daniels & Gilbert 1979 - VDOT 系统",
                    "Seiler 2010 - 强度分布",
                    "Foster 2001 - 负荷监控",
                    "Gabbett 2016 - 伤病预防"
                ]
            })
        
        # 可达性评估
        vdot_improvement = generator.target_vdot - generator.current_vdot
        vdot_per_week = vdot_improvement / weeks
        
        feasibility = {
            "feasible": True,
            "confidence": 0.85,
            "warnings": [],
            "recommendations": []
        }
        
        if vdot_per_week > 0.5:
            feasibility["warnings"].append(
                f"VDOT 提升速度较快（{vdot_improvement:.1f} points / {weeks} weeks），注意避免过度训练"
            )
            feasibility["confidence"] = 0.65
        
        if weeks < 8:
            feasibility["warnings"].append("训练周期较短，建议延长至 12 周以获得更好效果")
        
        feasibility["recommendations"].append("建议每 3-4 周安排恢复周，降低伤病风险")
        feasibility["recommendations"].append("监控 session-RPE，保持在 6-7 范围内")
        
        # 生成总体解释
        current_time_str = _format_time(current_perf.time_seconds)
        goal_time_str = _format_time(goal_time) if goal_time else "待提升"
        
        overall_explanation = f"""
【训练计划生成 - 科学依据】

当前水平：
- {current_perf.distance_km}K 成绩：{current_time_str}
- VDOT 评分：{generator.current_vdot:.1f}

目标设定：
- 目标距离：{goal_distance} km
- 目标时间：{goal_time_str}
- 目标 VDOT：{generator.target_vdot:.1f}
- 训练周期：{weeks} 周

计划设计：
本计划基于 Jack Daniels' VDOT 训练系统（Daniels & Gilbert 1979），结合现代耐力训练理论设计：

1. 强度分布（Seiler 2010）：
   - {'5K: 70/30' if goal_distance <= 5 else '10K: 75/25' if goal_distance <= 10 else 'HM: 80/20' if goal_distance <= 21.1 else 'FM: 85/15'} 低强度/高强度比例
   - 遵循极化训练模型，避免中等强度"灰色地带"

2. 周期化安排：
   - 基础期 ({int(weeks * 0.4)} 周)：建立有氧基础，大量 Easy 跑
   - 强化期 ({int(weeks * 0.4)} 周)：提升 VO₂max 和阈值，增加质量课
   - 巅峰期 ({int(weeks * 0.15)} 周)：维持高强度，模拟比赛
   - 减量期 ({weeks - int(weeks * 0.95)} 周)：超量恢复，保持状态

3. 负荷管理（Foster 2001, Gabbett 2016）：
   - 渐进增量：每周增加不超过 10%
   - 每 3-4 周安排恢复周（降至 70-75%）
   - 监控 ACWR（急性/慢性负荷比），保持在 0.8-1.3
   - session-RPE 监控，避免过度训练

4. 风险门控：
   - 疼痛评分 ≥3：触发降级或休息
   - ACWR > 1.5：伤病高风险，强制减量
   - 完成率 < 70%：目标过于激进，需调整

可达性评估：
- VDOT 提升幅度：{generator.target_vdot - generator.current_vdot:.1f} points（{vdot_per_week:.2f}/周）
- 可达性：{'高' if vdot_per_week < 0.3 else '中等' if vdot_per_week < 0.5 else '较低（建议延长训练周期）'}
- 建议：{'保持当前计划' if vdot_per_week < 0.3 else '保持监控，注意恢复' if vdot_per_week < 0.5 else '考虑调整目标或延长训练周期至 16-20 周'}

参考文献：
1. Daniels, J. (2014). Daniels' Running Formula (3rd ed.). Human Kinetics.
2. Seiler, S. (2010). What is best practice for training intensity and duration distribution. IJSPP, 5(3), 276-291.
3. Foster, C. et al. (2001). A new approach to monitoring exercise training. JSports Sci, 19(11), 781-790.
4. Gabbett, T. J. (2016). The training-injury prevention paradox. Br J Sports Med, 50(5), 273-280.
        """.strip()
        
        # TODO: 保存到数据库
        # user_id = get_current_user_id()
        # performance_id = db.insert_user_performance(user_id, ...)
        # db.insert_vdot_history(user_id, vdot, performance_id)
        
        return jsonify({
            "ok": True,
            "plan_id": None,  # 生成后返回
            "current_vdot": round(generator.current_vdot, 1),
            "target_vdot": round(generator.target_vdot, 1),
            "weeks": weeks,
            "weekly_plans": response_plans,
            "overall_explanation": overall_explanation,
            "feasibility_assessment": feasibility,
            "scientific_references": [
                {
                    "title": "Daniels' Running Formula",
                    "authors": "Jack Daniels",
                    "year": 2014,
                    "key_concept": "VDOT 训练系统"
                },
                {
                    "title": "What is best practice for training intensity",
                    "authors": "Stephen Seiler",
                    "year": 2010,
                    "key_concept": "80/20 强度分布"
                },
                {
                    "title": "A new approach to monitoring exercise training",
                    "authors": "Carl Foster et al.",
                    "year": 2001,
                    "key_concept": "session-RPE 监控"
                },
                {
                    "title": "The training-injury prevention paradox",
                    "authors": "Tim Gabbett",
                    "year": 2016,
                    "key_concept": "ACWR 伤病预防"
                }
            ]
        })
    
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": f"生成计划失败: {str(e)}"
        }), 500


# ============================================================================
# API 3: 提交训练反馈
# ============================================================================

@vdot_api.route('/workout_feedback', methods=['POST'])
def submit_workout_feedback():
    """
    提交训练反馈，用于负荷监控和自适应调整
    
    请求体（JSON）:
    {
        "workout_id": "2026-02-06_easy_1",
        "workout_date": "2026-02-06",
        "planned": {
            "type": "easy",
            "distance_km": 8.0,
            "duration_min": 50
        },
        "actual": {
            "distance_km": 7.5,
            "duration_min": 48,
            "avg_hr": 145
        },
        "feedback": {
            "session_rpe": 6,  # Foster 2001: session-RPE
            "perceived_exertion": 5,
            "pain_score": 0,
            "pain_area": null,
            "fatigue_level": 4,
            "notes": "感觉不错，配速稳定"
        },
        "completion_status": "completed"
    }
    
    响应（JSON）:
    {
        "ok": true,
        "log_id": 456,
        "internal_load": 288,  # session-RPE × duration
        "load_analysis": {
            "acute_load": 35.2,  # 近 1 周
            "chronic_load": 32.1,  # 近 4 周平均
            "acwr": 1.10,
            "risk_level": "moderate",
            "risk_explanation": "ACWR 在安全范围内（0.8-1.3）"
        },
        "adjustment_needed": false,
        "adjustment_recommendation": null,
        "insights": [
            "本周完成率良好，继续保持",
            "session-RPE 略高，下次训练适当放松"
        ]
    }
    
    参考文献：
    Foster et al. (2001). session-RPE 作为训练负荷监控的有效工具。
    Gabbett (2016). ACWR > 1.5 时伤病风险显著增加。
    """
    # 暂时搁置：未接入大模型 API，使用模拟数据
    try:
        data = request.get_json()
        
        # 解析数据
        workout_id = data['workout_id']
        workout_date = data['workout_date']
        planned = data['planned']
        actual = data.get('actual', {})
        feedback = data.get('feedback', {})
        completion_status = data.get('completion_status', 'completed')
        
        # 计算内部负荷（Foster 2001）
        session_rpe = feedback.get('session_rpe')
        actual_duration = actual.get('duration_min', planned['duration_min'])
        
        internal_load = None
        if session_rpe:
            internal_load = session_rpe * actual_duration
        
        # TODO: 
        # 1. 保存到 vdot_workout_logs
        # 2. 查询近期训练，计算 ACWR
        # 3. 评估风险，决定是否需要调整
        # 4. 生成训练洞察
        
        # 模拟负荷分析 - 实际应用中需要接入大模型 API 进行更智能的分析
        load_analysis = {
            "acute_load": 35.2,
            "chronic_load": 32.1,
            "acwr": 1.10,
            "risk_level": "moderate",
            "risk_explanation": "ACWR 1.10 在安全范围内（0.8-1.3），继续保持"
        }
        
        # 调整建议
        adjustment_needed = False
        adjustment_recommendation = None
        insights = []
        
        # 风险门控逻辑
        if load_analysis["acwr"] > 1.5:
            adjustment_needed = True
            adjustment_recommendation = {
                "type": "reduce_volume",
                "reason": "ACWR 过高（>1.5），伤病风险增加（Gabbett 2016）",
                "action": "下周训练量减少 20%，增加恢复时间"
            }
            insights.append("⚠️ 负荷突增，建议下周适当减量")
        
        pain_score = feedback.get('pain_score', 0)
        if pain_score >= 3:
            adjustment_needed = True
            adjustment_recommendation = {
                "type": "add_rest",
                "reason": f"疼痛评分 {pain_score}/10，需要额外休息",
                "action": "建议休息 2-3 天，疼痛缓解后再恢复训练"
            }
            insights.append(f"⚠️ 检测到疼痛（{pain_score}/10），请注意休息")
        
        if session_rpe and session_rpe >= 8:
            insights.append("session-RPE 较高，下次训练注意控制强度")
        elif session_rpe and session_rpe <= 5:
            insights.append("强度适中，训练状态良好")
        
        # TODO: 保存到数据库
        # log_id = db.upsert_vdot_workout_log(...)
        # db.update_load_monitoring(...)
        # if adjustment_needed:
        #     db.insert_training_adjustment(...)
        
        return jsonify({
            "ok": True,
            "log_id": None,  # TODO: 实际 ID
            "internal_load": internal_load,
            "load_analysis": load_analysis,
            "adjustment_needed": adjustment_needed,
            "adjustment_recommendation": adjustment_recommendation,
            "insights": insights,
            "note": "暂时未接入大模型 API，使用模拟数据"
        })
    
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500


# ============================================================================
# API 4: 查询训练洞察
# ============================================================================

@vdot_api.route('/insights', methods=['GET'])
def get_training_insights():
    """
    获取 AI 生成的训练洞察和建议
    
    查询参数：
    - user_id: 用户 ID
    - days: 最近多少天（默认 7）
    
    响应（JSON）:
    {
        "ok": true,
        "insights": [
            {
                "type": "progress",
                "title": "VDOT 持续提升",
                "description": "过去 4 周 VDOT 从 45.2 提升至 46.8...",
                "data_points": {...},
                "recommendation": "继续保持当前训练强度",
                "priority": "low"
            },
            {
                "type": "warning",
                "title": "本周 ACWR 偏高",
                "description": "ACWR 1.45，接近风险阈值...",
                "recommendation": "下周建议减量 15-20%",
                "priority": "high"
            }
        ],
        "overall_status": "good",
        "next_steps": ["继续执行计划", "注意监控疼痛"]
    }
    """
    '''
    try:
        # 获取查询参数
        user_id = request.args.get('user_id')
        days = int(request.args.get('days', 7))
        
        # TODO: 从数据库获取用户训练数据
        # 1. 查询用户最近的 VDOT 历史
        # 2. 查询最近的训练日志
        # 3. 计算 ACWR 和其他指标
        
        # 模拟数据
        insights = [
            {
                "type": "progress",
                "title": "VDOT 持续提升",
                "description": "过去 4 周 VDOT 从 45.2 提升至 46.8，提升了 1.6 点",
                "data_points": {
                    "vdot_values": [45.2, 45.5, 46.0, 46.8],
                    "dates": [(dt.datetime.now() - dt.timedelta(days=28)).strftime('%Y-%m-%d'),
                              (dt.datetime.now() - dt.timedelta(days=21)).strftime('%Y-%m-%d'),
                              (dt.datetime.now() - dt.timedelta(days=14)).strftime('%Y-%m-%d'),
                              (dt.datetime.now() - dt.timedelta(days=7)).strftime('%Y-%m-%d')]
                },
                "recommendation": "继续保持当前训练强度，预计 8 周后可达到目标 VDOT",
                "priority": "low"
            },
            {
                "type": "warning",
                "title": "本周 ACWR 偏高",
                "description": "ACWR 1.45，接近风险阈值 1.5，伤病风险增加",
                "recommendation": "下周建议减量 15-20%，增加恢复时间",
                "priority": "high"
            },
            {
                "type": "info",
                "title": "训练完成率良好",
                "description": "过去 7 天训练完成率 85%，高于目标值 80%",
                "recommendation": "继续保持良好的训练习惯",
                "priority": "low"
            },
            {
                "type": "suggestion",
                "title": "强度分布优化",
                "description": "当前低强度训练占比 72%，建议提升至 75-80%",
                "recommendation": "增加 Easy 跑比例，减少中等强度训练",
                "priority": "medium"
            }
        ]
        
        # 计算整体状态
        high_priority_count = sum(1 for insight in insights if insight['priority'] == 'high')
        if high_priority_count > 1:
            overall_status = "warning"
        elif high_priority_count == 1:
            overall_status = "moderate"
        else:
            overall_status = "good"
        
        # 生成下一步建议
        next_steps = []
        if overall_status == "good":
            next_steps = ["继续执行当前计划", "保持训练一致性", "定期监控 VDOT 变化"]
        elif overall_status == "moderate":
            next_steps = ["关注高优先级警告", "适当调整训练负荷", "保持良好的恢复"]
        else:
            next_steps = ["立即调整训练计划", "增加恢复时间", "咨询教练意见"]
        
        return jsonify({
            "ok": True,
            "insights": insights,
            "overall_status": overall_status,
            "next_steps": next_steps,
            "data_period": f"最近 {days} 天",
            "generated_at": dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
    
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500

    '''

    # 暂时搁置：功能暂未实现
    return jsonify({
        "ok": False,
        "error": "功能暂未实现",
        "message": "训练洞察功能正在开发中，敬请期待"
    }), 501
    

# ============================================================================
# API 5: 获取训练强度区间
# ============================================================================

@vdot_api.route('/zones', methods=['GET'])
def get_training_zones():
    """
    获取当前训练强度区间
    
    查询参数：
    - vdot: VDOT 值（可选，不提供则使用用户当前 VDOT）
    
    响应（JSON）:
    {
        "ok": true,
        "vdot": 45.2,
        "zones": {
            "easy": {
                "name": "Easy",
                "pace_range": "6:00-6:30/km",
                "hr_range": "120-145 bpm",
                "rpe": 3,
                "purpose": "建立有氧基础，促进恢复"
            },
            "threshold": {...},
            "interval": {...},
            ...
        },
        "usage_guidelines": {
            "easy": "占总训练量的 70-85%，用于恢复和建立基础",
            "threshold": "每周 1-2 次，每次 20-40 分钟",
            "interval": "每周 1 次，每次总时长 15-25 分钟"
        }
    }
    """
    try:
        vdot = float(request.args.get('vdot', 45.0))
        
        zones = TrainingZoneCalculator.calculate_zones(vdot)
        
        zones_response = {}
        for zone_key, zone_info in zones.items():
            zones_response[zone_key] = {
                "name": zone_info.name,
                "description": zone_info.description,
                "pace_range": f"{_format_pace(zone_info.pace_min)}-{_format_pace(zone_info.pace_max)}/km",
                "pace_min_sec": zone_info.pace_min,
                "pace_max_sec": zone_info.pace_max,
                "rpe": zone_info.rpe,
                "purpose": zone_info.purpose
            }
        
        return jsonify({
            "ok": True,
            "vdot": vdot,
            "zones": zones_response,
            "usage_guidelines": {
                "easy": "占总训练量的 70-85%，用于恢复和建立基础",
                "marathon": "马拉松训练必备，提升目标配速耐受性",
                "threshold": "每周 1-2 次，每次 20-40 分钟，提升乳酸阈值",
                "interval": "每周 1 次，每次总时长 15-25 分钟，提升 VO₂max",
                "repetition": "每周 0-1 次，用于提升速度和神经肌肉效率"
            },
            "reference": "基于 Jack Daniels' VDOT 系统（Daniels & Gilbert 1979）"
        })
    
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500


# ============================================================================
# 辅助函数
# ============================================================================

def _format_time(seconds: int) -> str:
    """格式化时间为 H:MM:SS 或 MM:SS"""
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes}:{secs:02d}"


def _format_pace(seconds_per_km: int) -> str:
    """格式化配速为 M:SS/km"""
    minutes = seconds_per_km // 60
    secs = seconds_per_km % 60
    return f"{minutes}:{secs:02d}"


def _get_zone_summary(vdot: float) -> Dict[str, str]:
    """获取训练区间摘要"""
    zones = TrainingZoneCalculator.calculate_zones(vdot)
    
    summary = {}
    for zone_key, zone_info in zones.items():
        summary[zone_key] = f"{_format_pace(zone_info.pace_min)}-{_format_pace(zone_info.pace_max)}/km"
    
    return summary


# ============================================================================
# 示例请求和响应
# ============================================================================

"""
=== 示例 1: 提交 10K 成绩 ===

POST /api/vdot/performance
Content-Type: application/json

{
    "distance_km": 10.0,
    "hours": 0,
    "minutes": 55,
    "seconds": 0,
    "performance_date": "2026-01-15",
    "source": "race",
    "notes": "城市马拉松 10K 组"
}

响应:
{
    "ok": true,
    "vdot": 45.2,
    "performance_id": 123,
    "predicted_times": {
        "5k": "25:30",
        "10k": "53:45",
        "half_marathon": "1:57:30",
        "marathon": "4:08:45"
    },
    "training_zones": {
        "easy": "6:00-6:30/km",
        "threshold": "5:10-5:20/km",
        "interval": "4:50-5:00/km"
    },
    "explanation": "基于你的 10K 成绩 55:00..."
}

=== 示例 2: 生成半马训练计划 ===

POST /api/vdot/generate_plan
Content-Type: application/json

{
    "current_performance": {
        "distance_km": 10.0,
        "time_seconds": 3300
    },
    "goal": {
        "distance_km": 21.0975,
        "time_seconds": 6600
    },
    "weeks": 12,
    "weekly_days": 4,
    "current_weekly_km": 30.0
}

响应:
{
    "ok": true,
    "plan_id": "abc123",
    "current_vdot": 45.2,
    "target_vdot": 47.8,
    "weeks": 12,
    "weekly_plans": [
        {
            "week": 1,
            "phase": "base",
            "volume_km": 32.5,
            "duration_min": 180,
            "workouts": [
                {
                    "type": "easy",
                    "description": "恢复跑",
                    "distance_km": 6.5,
                    "duration_min": 40,
                    "pace": "6:10/km",
                    "purpose": "建立有氧基础"
                },
                {
                    "type": "threshold",
                    "description": "节奏跑 2×20min",
                    "distance_km": 8.0,
                    "duration_min": 45,
                    "pace": "5:15/km",
                    "reps": 2,
                    "work_duration": 1200,
                    "rest_duration": 300,
                    "purpose": "提升乳酸阈值"
                }
            ],
            "explanation": "【第 1 周 - 基础期】...",
            "scientific_rationale": ["Seiler 2010", "Daniels 1979"]
        }
    ],
    "overall_explanation": "基于你的 10K 55:00 成绩...",
    "feasibility_assessment": {
        "feasible": true,
        "confidence": 0.85,
        "warnings": [],
        "recommendations": ["建议每 3-4 周安排恢复周"]
    }
}

=== 示例 3: 提交训练反馈 ===

POST /api/vdot/workout_feedback
Content-Type: application/json

{
    "workout_id": "2026-02-06_easy_1",
    "workout_date": "2026-02-06",
    "planned": {
        "type": "easy",
        "distance_km": 8.0,
        "duration_min": 50
    },
    "actual": {
        "distance_km": 7.5,
        "duration_min": 48
    },
    "feedback": {
        "session_rpe": 6,
        "pain_score": 0,
        "notes": "感觉不错"
    },
    "completion_status": "completed"
}

响应:
{
    "ok": true,
    "log_id": 456,
    "internal_load": 288,
    "load_analysis": {
        "acwr": 1.10,
        "risk_level": "moderate"
    },
    "adjustment_needed": false,
    "insights": ["本周完成率良好，继续保持"]
}
"""