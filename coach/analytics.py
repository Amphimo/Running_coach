"""
训练数据分析模块：计算训练负荷和周度统计

设计目标：
- 计算单次训练的内部负荷（sRPE = RPE × duration）
- 聚合周度统计：完成率、总负荷、总时长、总距离
- 为后续自适应调整提供数据基础
"""

from typing import Optional, Dict, List, Any


def compute_session_load(rpe: Optional[int], duration_min: Optional[float]) -> Optional[float]:
    """
    计算单次训练的内部负荷（sRPE = RPE × duration）。

    参数：
        rpe: 主观运动强度评分（1-10），可为 None
        duration_min: 训练时长（分钟），可为 None

    返回：
        内部负荷值（sRPE），如果 rpe 或 duration_min 为 None 则返回 None

    说明：
        内部负荷优于仅用 km/配速，因为它把“主观强度+时长”合并为一个
        可比较指标，更能反映实际训练应激（Foster 2001）。
        参考链接：https://pubmed.ncbi.nlm.nih.gov/11708692/
    """
    if rpe is None or duration_min is None:
        return None

    try:
        return float(rpe) * float(duration_min)
    except (ValueError, TypeError):
        return None


def weekly_internal_load(logs: List[Dict[str, Any]]) -> float:
    """
    汇总一周内部负荷：sum(sRPE)。
    """
    total_load = 0.0
    for log in logs:
        status = log.get("status", "planned")
        if status != "completed":
            continue
        rpe = log.get("rpe")
        actual_json = log.get("actual_json") or {}
        duration_min = actual_json.get("duration_min")
        session_load = compute_session_load(rpe, duration_min)
        if session_load is not None:
            total_load += session_load
    return total_load


def compute_acwr(weekly_loads: List[float]) -> Dict[str, float]:
    """
    计算 ACWR（急性/慢性负荷比）。
    acute: 近 1 周负荷
    chronic: 近 4 周平均负荷
    """
    if not weekly_loads:
        return {"acwr": 0.0, "acute": 0.0, "chronic": 0.0}

    acute = float(weekly_loads[-1])
    if len(weekly_loads) >= 4:
        chronic = sum(weekly_loads[-4:]) / 4.0
    else:
        chronic = sum(weekly_loads) / float(len(weekly_loads))

    acwr = (acute / chronic) if chronic > 0 else 0.0
    return {"acwr": acwr, "acute": acute, "chronic": chronic}


def aggregate_week(logs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    聚合一周的训练日志，计算周度统计。

    参数：
        logs: 训练日志列表，每个元素包含：
            - status: 状态（completed/skipped/partial/missed）
            - rpe: 主观运动强度评分（可选）
            - pain_score: 疼痛评分（可选）
            - actual_json: 实际执行数据（可选，包含 duration_min, distance_km）

    返回：
        统计字典，包含：
            - completion_rate: 完成率（0.0-1.0）
            - total_load: 周内部负荷总和（sRPE × duration）
            - total_duration_min: 周总时长（分钟）
            - total_distance_km: 周总距离（公里，可为 None）
            - avg_pain_score: 平均疼痛评分（可为 None）
            - completed_sessions: 完成次数
            - planned_sessions: 计划次数
    """
    if not logs:
        return {
            "completion_rate": 0.0,
            "total_load": 0.0,
            "total_duration_min": 0.0,
            "total_distance_km": None,
            "avg_pain_score": None,
            "completed_sessions": 0,
            "planned_sessions": 0,
        }

    completed_count = 0
    total_load = weekly_internal_load(logs)
    total_duration = 0.0
    total_distance = 0.0
    distance_count = 0
    pain_scores = []
    pain_ge3_count = 0

    for log in logs:
        status = log.get("status", "planned")

        if status == "completed":
            completed_count += 1

        if status == "completed":
            actual_json = log.get("actual_json") or {}
            duration_min = actual_json.get("duration_min")

            if duration_min is not None:
                total_duration += float(duration_min)

            distance_km = actual_json.get("distance_km")
            if distance_km is not None:
                total_distance += float(distance_km)
                distance_count += 1

        pain_score = log.get("pain_score")
        if pain_score is not None:
            try:
                pain_val = float(pain_score)
                pain_scores.append(pain_val)
                if pain_val >= 3:
                    pain_ge3_count += 1
            except (ValueError, TypeError):
                pass

    planned_count = len(logs)
    completion_rate = completed_count / planned_count if planned_count > 0 else 0.0
    avg_pain = sum(pain_scores) / len(pain_scores) if pain_scores else None

    return {
        "completion_rate": completion_rate,
        "total_load": total_load,
        "total_duration_min": total_duration,
        "total_distance_km": total_distance if distance_count > 0 else None,
        "avg_pain_score": avg_pain,
        "pain_ge3_count": pain_ge3_count,
        "completed_sessions": completed_count,
        "planned_sessions": planned_count,
    }


def compute_intensity_distribution(training_logs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    计算训练强度分布（低/中/高强度占比）
    
    参数：
        training_logs: 训练记录列表，每条包含 rpe 和 duration_min
        
    返回：
        {
            "low_duration_min": float,     # 低强度时长（RPE 1-4）
            "moderate_duration_min": float, # 中强度时长（RPE 5-6）
            "high_duration_min": float,    # 高强度时长（RPE 7-10）
            "low_percent": float,          # 低强度占比
            "moderate_percent": float,     # 中强度占比
            "high_percent": float,         # 高强度占比
            "total_duration_min": float
        }
        
    设计依据：
        强度分布（Intensity Distribution）是训练计划的核心特征。
        Seiler (2010) 研究发现精英耐力运动员遵循 80/20 原则（极化训练模型）：
        - 80% 低强度训练（Zone 1-2）
        - 20% 高强度训练（Zone 4-5）
        - 避免过多中等强度（灰色地带）
        
        本函数使用 RPE 粗分（也可用 HR zones，但 RPE 更通用）。
        
    参考文献：
        Seiler, S. (2010). What is best practice for training intensity and 
        duration distribution in endurance athletes? IJSPP, 5(3), 276-291.
        https://pubmed.ncbi.nlm.nih.gov/20861519/
    """
    low_duration = 0.0
    moderate_duration = 0.0
    high_duration = 0.0
    
    for log in training_logs:
        rpe = log.get('rpe')
        duration = log.get('duration_min')
        
        if rpe is None or duration is None:
            continue
        
        try:
            rpe_val = float(rpe)
            dur_val = float(duration)
            
            if rpe_val <= 4:
                low_duration += dur_val
            elif rpe_val <= 6:
                moderate_duration += dur_val
            else:
                high_duration += dur_val
        except (ValueError, TypeError):
            continue
    
    total_duration = low_duration + moderate_duration + high_duration
    
    if total_duration > 0:
        low_percent = (low_duration / total_duration) * 100
        moderate_percent = (moderate_duration / total_duration) * 100
        high_percent = (high_duration / total_duration) * 100
    else:
        low_percent = moderate_percent = high_percent = 0.0
    
    return {
        'low_duration_min': low_duration,
        'moderate_duration_min': moderate_duration,
        'high_duration_min': high_duration,
        'low_percent': round(low_percent, 1),
        'moderate_percent': round(moderate_percent, 1),
        'high_percent': round(high_percent, 1),
        'total_duration_min': total_duration
    }


def compute_multi_week_stats(user_id: int, num_weeks: int = 4) -> List[Dict[str, Any]]:
    """
    计算多周统计数据（用于 ACWR 和趋势分析）
    
    参数：
        user_id: 用户 ID
        num_weeks: 周数（默认 4 周）
        
    返回：
        周统计列表，每周包含：
        - week_start: 周开始日期
        - total_distance_km: 周总距离
        - total_duration_min: 周总时长
        - total_load: 周内部负荷（sRPE）
        - intensity_distribution: 强度分布
        
    设计依据：
        ACWR（Acute:Chronic Workload Ratio）需要至少 4 周数据。
        Gabbett (2016) 证明 ACWR > 1.5 时伤病风险显著增加。
        
    参考文献：
        Gabbett, T. J. (2016). The training-injury prevention paradox: 
        should athletes be training smarter and harder? 
        Br J Sports Med, 50(5), 273-280.
        https://pubmed.ncbi.nlm.nih.gov/26758673/
    """
    # 该函数需要 db 访问，暂时返回框架
    # 完整实现需要在调用时传入 db.get_training_logs_range()
    return []
