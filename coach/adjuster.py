"""
训练计划调整器：根据周度统计调整下周训练参数

设计目标：
- 基于完成率、疼痛、负荷等指标，生成调整参数
- 为后续真正的自适应算法提供接口
- 当前使用简单规则，后续可扩展为机器学习模型
"""

from typing import Dict, Any, Optional


def adjust_next_week_params(
    weekly_stats: Dict[str, Any],
    prefs: Dict[str, Any],
    acwr_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    根据周度统计调整下周训练参数。

    参数：
        weekly_stats: 周度统计字典，包含：
            - completion_rate: 完成率（0.0-1.0）
            - total_load: 周内部负荷总和
            - avg_pain_score: 平均疼痛评分（可选）
            - completed_sessions: 完成次数
            - planned_sessions: 计划次数
        prefs: 用户偏好字典，包含：
            - injury_risk: 受伤风险（low/normal/high）
            - weekly_days: 每周训练天数
        acwr_data: ACWR 数据字典，可包含：
            - acwr: 急性/慢性负荷比
            - acute: 近 1 周负荷
            - chronic: 近 4 周平均负荷

    返回：
        调整参数字典，包含：
            - volume_factor: 训练量调整因子（0.5-1.2）
            - quality_sessions_count: 质量课次数（0-3）
            - intensity_factor: 强度调整因子（0.8-1.1）
            - reason: 调整原因说明
    """
    completion_rate = weekly_stats.get("completion_rate", 1.0)
    avg_pain = weekly_stats.get("avg_pain_score")
    pain_ge3_count = weekly_stats.get("pain_ge3_count", 0)
    injury_risk = prefs.get("injury_risk", "normal")
    acwr = (acwr_data or {}).get("acwr")

    volume_factor = 1.0
    quality_sessions_count = prefs.get("weekly_days", 4) - 1
    intensity_factor = 1.0
    reasons = []
    trace = []

    if completion_rate < 0.6:
        volume_factor = 0.7
        reasons.append(f"完成率较低（{completion_rate:.0%}），降低训练量")
        trace.append("完成率偏低，优先降低训练量")
    elif completion_rate < 0.8:
        volume_factor = 0.85
        reasons.append(f"完成率中等（{completion_rate:.0%}），适度降低训练量")
        trace.append("完成率中等，适度下调")
    elif completion_rate >= 0.95:
        volume_factor = 1.05
        reasons.append(f"完成率很高（{completion_rate:.0%}），可适度增加训练量")
        trace.append("完成率高，可小幅上调")

    if avg_pain is not None:
        if avg_pain >= 6:
            volume_factor *= 0.6
            intensity_factor = 0.8
            quality_sessions_count = max(0, quality_sessions_count - 1)
            reasons.append(f"疼痛评分较高（{avg_pain:.1f}/10），显著降低负荷")
            trace.append("疼痛偏高，降低强度/质量课")
        elif avg_pain >= 4:
            volume_factor *= 0.8
            intensity_factor = 0.9
            reasons.append(f"疼痛评分中等（{avg_pain:.1f}/10），适度降低负荷")
            trace.append("疼痛中等，适度下调")
        elif avg_pain <= 1:
            volume_factor *= 1.05
            reasons.append(f"疼痛评分很低（{avg_pain:.1f}/10），可适度增加负荷")
            trace.append("疼痛较低，可小幅上调")

    # ACWR 风险门控：急性负荷过高时保守下调（Gabbett 2016）
    # 参考链接：https://pubmed.ncbi.nlm.nih.gov/26758673/
    if acwr is not None:
        if acwr > 1.10:
            volume_factor = min(volume_factor, 0.9)
            intensity_factor = min(intensity_factor, 0.9)
            quality_sessions_count = max(0, quality_sessions_count - 1)
            reasons.append(f"ACWR 偏高（{acwr:.2f}），下调训练量与强度")
            trace.append("ACWR>1.10，风险上升，建议保守下调")
        elif acwr < 0.80 and completion_rate >= 0.9:
            volume_factor = max(volume_factor, 1.05)
            reasons.append(f"ACWR 偏低（{acwr:.2f}）且完成率高，允许小幅上调")
            trace.append("ACWR<0.80 且完成率高，可小幅上调")

    # 疼痛次数优先级：出现 pain>=3 则优先 deload / 取消质量课
    if pain_ge3_count and pain_ge3_count > 0:
        volume_factor = min(volume_factor, 0.85)
        intensity_factor = min(intensity_factor, 0.85)
        quality_sessions_count = 0
        reasons.append("存在疼痛事件（pain>=3），优先减量并取消质量课")
        trace.append("pain>=3 事件存在，优先 deload")

    if injury_risk == "high":
        volume_factor *= 0.9
        intensity_factor = min(intensity_factor, 0.95)
        reasons.append("受伤风险较高，采用保守策略")
        trace.append("受伤风险高，进一步保守")
    elif injury_risk == "low":
        volume_factor *= 1.05
        reasons.append("受伤风险较低，可适度增加负荷")
        trace.append("受伤风险低，可适度增加")

    volume_factor = max(0.5, min(1.2, volume_factor))
    intensity_factor = max(0.8, min(1.1, intensity_factor))
    quality_sessions_count = max(0, min(3, int(quality_sessions_count)))

    if not reasons:
        reasons.append("保持原计划")
        trace.append("无显著风险信号，保持原计划")

    return {
        "volume_factor": volume_factor,
        "quality_sessions_count": quality_sessions_count,
        "intensity_factor": intensity_factor,
        "reason": "；".join(reasons),
        "trace": "；".join(trace),
    }
