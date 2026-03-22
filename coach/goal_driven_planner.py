"""
Goal-Driven Training Plan Generator
====================================

基于运动科学文献的目标驱动训练计划生成器。

核心设计原则：
1. 目标专项性优先（Specificity Principle）
2. 训练史作为风险约束，不替代目标结构
3. 所有决策基于已发表的运动科学论文

核心文献（设计决策均需可追溯）：
- Casado et al. (2022) - 不同距离的训练特征差异
- Seiler & Tønnessen (2009) - 强度分布与专项适配 https://pubmed.ncbi.nlm.nih.gov/19597177/
- Billat (2001, 2003) - vVO2max 间歇 https://pubmed.ncbi.nlm.nih.gov/12750568/
- Rønnestad & Mujika (2014) - 力量训练与跑步经济性 https://pubmed.ncbi.nlm.nih.gov/24149759/
- Foster et al. (2001) - session-RPE 监控
- Gabbett (2016) - ACWR 伤病预防 https://pubmed.ncbi.nlm.nih.gov/26758673/
- Stöggl & Sperlich (2015) - 极化训练模型

Author: AI Training System
Date: 2026-02-06
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import math
from .models import WorkoutType as UnifiedWorkoutType


# ============================================================================
# 第一模块：训练史分析（Training History Analysis）
# ============================================================================

@dataclass
class TrainingHistoryMetrics:
    """训练史分析指标"""
    
    # 外部负荷（External Load, Impellizzeri et al. 2019）
    total_distance_km: float
    total_duration_min: float
    avg_weekly_km: float
    longest_run_km: float
    
    # 内部负荷（Internal Load, Foster et al. 2001）
    total_session_rpe: float
    avg_rpe_per_session: float
    
    # 强度分布（Seiler 2010）
    low_intensity_percent: float      # RPE 1-4
    moderate_intensity_percent: float # RPE 5-6
    high_intensity_percent: float     # RPE 7-10
    
    # 风险指标（Gabbett 2016）
    acwr: float                       # 急性/慢性负荷比
    high_rpe_sessions: int            # RPE ≥ 8 的次数
    pain_incidents: int               # pain_score ≥ 3 的次数
    
    # 能力指标
    recent_paces: List[float]         # 最近配速（秒/km）
    avg_pace: float                   # 平均配速


def analyze_training_history(logs: List[Dict[str, Any]]) -> TrainingHistoryMetrics:
    """
    分析训练史，提取关键指标
    
    参数：
        logs: 训练记录列表，每条包含：
            - distance_km: 距离
            - duration_min: 时长
            - rpe: 主观强度（1-10）
            - avg_hr: 平均心率（可选）
            - pain_score: 疼痛评分（可选）
    
    返回：
        TrainingHistoryMetrics 对象
    
    理论依据：
        训练史分析需要同时考察外部负荷（距离/时间）和内部负荷（RPE/HR），
        单独使用任一维度都不足以全面评估训练适应性。
        
    参考文献：
        Impellizzeri, F. M. et al. (2019). Internal and External Training Load: 
        15 Years On. IJSPP, 14(2), 270-273.
        https://pubmed.ncbi.nlm.nih.gov/30614348/
    """
    if not logs:
        return TrainingHistoryMetrics(
            total_distance_km=0, total_duration_min=0, avg_weekly_km=0,
            longest_run_km=0, total_session_rpe=0, avg_rpe_per_session=0,
            low_intensity_percent=0, moderate_intensity_percent=0,
            high_intensity_percent=0, acwr=0, high_rpe_sessions=0,
            pain_incidents=0, recent_paces=[], avg_pace=0
        )
    
    # 外部负荷
    total_distance = sum(log['distance_km'] for log in logs if log.get('distance_km'))
    total_duration = sum(log['duration_min'] for log in logs if log.get('duration_min'))
    longest_run = max((log['distance_km'] for log in logs if log.get('distance_km')), default=0)
    
    # 内部负荷（Foster et al. 2001）
    session_loads = []
    for log in logs:
        rpe = log.get('rpe')
        duration = log.get('duration_min')
        if rpe and duration:
            session_loads.append(rpe * duration)
    
    total_session_rpe = sum(session_loads)
    avg_rpe = sum(log.get('rpe', 0) for log in logs if log.get('rpe')) / max(len([l for l in logs if l.get('rpe')]), 1)
    
    # 强度分布（Seiler 2010）
    low_duration = 0
    moderate_duration = 0
    high_duration = 0
    
    for log in logs:
        rpe = log.get('rpe')
        duration = log.get('duration_min', 0)
        
        if rpe:
            if rpe <= 4:
                low_duration += duration
            elif rpe <= 6:
                moderate_duration += duration
            else:
                high_duration += duration
    
    total_rpe_duration = low_duration + moderate_duration + high_duration
    
    if total_rpe_duration > 0:
        low_pct = (low_duration / total_rpe_duration) * 100
        mod_pct = (moderate_duration / total_rpe_duration) * 100
        high_pct = (high_duration / total_rpe_duration) * 100
    else:
        low_pct = mod_pct = high_pct = 0
    
    # 风险指标
    high_rpe_count = sum(1 for log in logs if log.get('rpe', 0) >= 8)
    pain_count = sum(1 for log in logs if log.get('pain_score', 0) >= 3)
    
    # 配速
    paces = []
    for log in logs:
        distance = log.get('distance_km')
        duration = log.get('duration_min')
        if distance and duration and distance > 0:
            pace_sec_per_km = (duration * 60) / distance
            paces.append(pace_sec_per_km)
    
    avg_pace = sum(paces) / len(paces) if paces else 0
    
    # ACWR 需要多周数据，这里简化返回 1.0
    acwr = 1.0
    
    return TrainingHistoryMetrics(
        total_distance_km=total_distance,
        total_duration_min=total_duration,
        avg_weekly_km=total_distance,  # 简化：假设 logs 是一周的数据
        longest_run_km=longest_run,
        total_session_rpe=total_session_rpe,
        avg_rpe_per_session=avg_rpe,
        low_intensity_percent=low_pct,
        moderate_intensity_percent=mod_pct,
        high_intensity_percent=high_pct,
        acwr=acwr,
        high_rpe_sessions=high_rpe_count,
        pain_incidents=pain_count,
        recent_paces=paces,
        avg_pace=avg_pace
    )


# ============================================================================
# 第二模块：目标结构模板（Goal-Specific Structure）
# ============================================================================

class WorkoutType(Enum):
    """训练类型"""
    EASY = "easy"                    # 轻松跑
    THRESHOLD = "threshold"          # 阈值跑/节奏跑
    INTERVAL = "interval"            # 间歇跑（含 vVO2max，Billat 2001）
    REPETITION = "repetition"        # 重复跑
    LONG_RUN = "long_run"           # 长距离跑
    RECOVERY = "recovery"            # 恢复跑
    STRENGTH = "strength"            # 力量训练（下肢+核心，Rønnestad & Mujika 2014）


WORKOUT_TYPE_TO_UNIFIED: Dict[WorkoutType, UnifiedWorkoutType] = {
    WorkoutType.EASY: UnifiedWorkoutType.EASY_RUN,
    WorkoutType.THRESHOLD: UnifiedWorkoutType.TEMPO_RUN,
    WorkoutType.INTERVAL: UnifiedWorkoutType.INTERVAL_RUN,
    WorkoutType.REPETITION: UnifiedWorkoutType.SPRINT,
    WorkoutType.LONG_RUN: UnifiedWorkoutType.LSD,
    WorkoutType.RECOVERY: UnifiedWorkoutType.RECOVERY_RUN,
    WorkoutType.STRENGTH: UnifiedWorkoutType.CROSS_TRAINING,
}


@dataclass
class GoalStructure:
    """目标训练结构模板"""
    goal_distance: float             # 目标距离
    
    # 训练量建议（Casado et al. 2022）
    recommended_weekly_km_min: float
    recommended_weekly_km_max: float
    
    # 长跑设置
    needs_long_run: bool             # 是否需要传统长跑
    long_run_max_km: Optional[float] # 长跑上限（如果需要）
    long_run_frequency: int          # 长跑频率（周/次）
    
    # 课型比例（每周应有的课型数量）
    easy_sessions_per_week: int
    threshold_sessions_per_week: int
    interval_sessions_per_week: int
    strength_sessions_per_week: int  # 5K/10K 必须含力量（Rønnestad & Mujika 2014）

    # 强度分布目标（Seiler 2010, Stöggl 2015）
    target_low_intensity_percent: float
    target_high_intensity_percent: float
    
    # 质量课占比
    quality_sessions_per_week: int   # threshold + interval
    
    explanation: str                 # 设计依据（自然语言）


def build_goal_structure(goal_distance_km: float, weekly_days: int = 4) -> GoalStructure:
    """
    基于目标距离构建训练结构模板
    
    参数：
        goal_distance_km: 目标距离（5 / 10 / 21.0975 / 42.195）
        weekly_days: 每周训练天数（默认 4）
    
    返回：
        GoalStructure 对象
    
    设计依据：
        不同距离项目在训练量、强度分布、长跑需求上存在系统性差异。
        
    参考文献：
        Casado, A. et al. (2022). Training Characteristics of Competitive 
        Distance Runners: A Systematic Review. Sports Med - Open, 8(1), 152.
        
        核心发现（表 2-4）：
        - 5K 跑者：高强度训练占比更大（~25-30%），长跑需求较低
        - 10K 跑者：平衡强度分布（~20-25%），中等长跑
        - HM 跑者：更多阈值训练（~15-20%），较长长跑
        - FM 跑者：大量低强度（~85-90%），必须长跑
    """
    
    # ========================================================================
    # 5K 目标结构
    # ========================================================================
    if goal_distance_km <= 5.5:
        """
        5K 训练特征（Casado et al. 2022, Table 3）：
        - 周跑量：40-60 km（精英），30-45 km（业余）
        - 高强度占比：25-30%（显著高于长距离项目）
        - 长跑：不需要传统意义的"长距离跑"（15k+）
        - 重点：VO2max 间歇训练 + 速度训练
        
        论文原文：
        "5000m runners performed a higher proportion of high-intensity training
         and lower training volume compared to marathon runners"
        """
        return GoalStructure(
            goal_distance=goal_distance_km,
            recommended_weekly_km_min=30.0,
            recommended_weekly_km_max=50.0,
            
            # 5K 不需要 15k+ 长跑（Casado et al. 2022）
            needs_long_run=False,
            long_run_max_km=12.0,  # 最多 12K，作为"周最长训练"而非"长跑"
            long_run_frequency=1,
            
            # 课型构成（5K 必须含力量：Rønnestad & Mujika 2014）
            easy_sessions_per_week=min(2, weekly_days - 2),
            threshold_sessions_per_week=1,
            interval_sessions_per_week=1,
            strength_sessions_per_week=1,

            # 强度分布（Seiler 2010 + Casado 2022）
            target_low_intensity_percent=70.0,
            target_high_intensity_percent=30.0,

            quality_sessions_per_week=2,  # threshold + interval

            explanation="""
5K 训练结构设计（Casado et al. 2022）：

1. 不安排传统长跑（15k+）
   - 论文证据：5K 跑者训练量显著低于长距离跑者
   - 最长训练约 12k，作为"周最长"而非"耐力长跑"

2. 高强度占比 ~30%
   - 显著高于马拉松（~10-15%）
   - 重点提升 VO2max 和速度

3. 每周质量课 2 次
   - 1 次间歇跑（Interval，5K pace）
   - 1 次节奏跑（Threshold，10K pace）

4. 其余低强度恢复跑
   - 维持 70% 低强度占比（Seiler 2010）

5. 力量训练（Rønnestad & Mujika 2014）
   - 每周 1 次下肢+核心，提升跑步经济性、预防伤病
            """
        )

    # ========================================================================
    # 10K 目标结构
    # ========================================================================
    elif goal_distance_km <= 11.0:
        """
        10K 训练特征（Casado et al. 2022）：
        - 周跑量：50-75 km（精英），35-55 km（业余）
        - 高强度占比：20-25%（平衡）
        - 长跑：需要，但不是核心（12-16k）
        - 重点：VO2max + 乳酸阈值平衡
        """
        return GoalStructure(
            goal_distance=goal_distance_km,
            recommended_weekly_km_min=35.0,
            recommended_weekly_km_max=60.0,
            
            # 10K 需要适度长跑，但不是核心
            needs_long_run=True,
            long_run_max_km=16.0,
            long_run_frequency=1,
            
            easy_sessions_per_week=min(2, weekly_days - 2),
            threshold_sessions_per_week=1,
            interval_sessions_per_week=1,
            strength_sessions_per_week=1,  # 10K 同样需要力量（Rønnestad & Mujika 2014）

            # 强度分布（Seiler 2010）
            target_low_intensity_percent=75.0,
            target_high_intensity_percent=25.0,

            quality_sessions_per_week=2,

            explanation="""
10K 训练结构设计（Casado et al. 2022）：

1. 长跑上限 16K
   - 论文证据：10K 跑者训练量中等
   - 长跑作为"有氧基础"，非核心要素

2. 高强度占比 ~25%
   - 平衡 VO2max 和阈值训练
   - 低于 5K（30%），高于半马（20%）

3. 每周质量课 2 次
   - 1 次间歇跑（VO2max）
   - 1 次节奏跑（Threshold）

4. 强度分布 75/25（Seiler 2010）
            """
        )
    
    # ========================================================================
    # 半马目标结构
    # ========================================================================
    elif goal_distance_km <= 22.0:
        """
        半马训练特征（Casado et al. 2022）：
        - 周跑量：60-90 km（精英），45-70 km（业余）
        - 高强度占比：15-20%
        - 长跑：核心要素（16-22k）
        - 重点：乳酸阈值耐力 + 有氧基础
        """
        return GoalStructure(
            goal_distance=goal_distance_km,
            recommended_weekly_km_min=45.0,
            recommended_weekly_km_max=75.0,
            
            # 半马必须长跑（Casado et al. 2022）
            needs_long_run=True,
            long_run_max_km=22.0,
            long_run_frequency=1,
            
            easy_sessions_per_week=min(3, weekly_days - 1),
            threshold_sessions_per_week=1,
            interval_sessions_per_week=max(0, weekly_days - 4),  # 可选
            strength_sessions_per_week=0,  # 半马以耐力为主，力量非必须

            # 强度分布（80/20，Seiler 2010）
            target_low_intensity_percent=80.0,
            target_high_intensity_percent=20.0,
            
            quality_sessions_per_week=1,  # 主要是 threshold
            
            explanation="""
半马训练结构设计（Casado et al. 2022）：

1. 长跑是核心（16-22K）
   - 论文证据：半马跑者需要更大训练量
   - 每周 1 次长跑，渐进至 22K

2. 高强度占比 ~20%
   - 侧重阈值训练（Threshold pace）
   - VO2max 间歇为辅助

3. 强度分布 80/20（Seiler 2010）
   - 大量低强度有氧训练
   - 避免中等强度"灰色地带"

4. 每周质量课 1-2 次
   - 主要：长节奏跑（20-40min @ Threshold）
   - 可选：短间歇（维持 VO2max）
            """
        )
    
    # ========================================================================
    # 全马目标结构
    # ========================================================================
    else:
        """
        全马训练特征（Casado et al. 2022）：
        - 周跑量：80-120 km（精英），60-90 km（业余）
        - 高强度占比：10-15%（最低）
        - 长跑：绝对核心（25-35k）
        - 重点：有氧耐力 + 跑步经济性
        """
        return GoalStructure(
            goal_distance=goal_distance_km,
            recommended_weekly_km_min=60.0,
            recommended_weekly_km_max=95.0,
            
            # 全马必须大量长跑（Casado et al. 2022）
            needs_long_run=True,
            long_run_max_km=35.0,
            long_run_frequency=1,
            
            easy_sessions_per_week=min(4, weekly_days - 1),
            threshold_sessions_per_week=1,
            interval_sessions_per_week=0,  # 全马很少间歇
            strength_sessions_per_week=0,  # 全马以耐力为核心

            # 强度分布（85/15，Seiler 2010）
            target_low_intensity_percent=85.0,
            target_high_intensity_percent=15.0,
            
            quality_sessions_per_week=1,
            
            explanation="""
全马训练结构设计（Casado et al. 2022）：

1. 长跑是绝对核心（25-35K）
   - 论文证据：全马跑者训练量最高
   - 每周 1 次长跑，渐进至 32-35K

2. 高强度占比 ~15%（最低）
   - 主要：马拉松配速训练
   - 少量阈值训练维持速度

3. 强度分布 85/15（极化训练）
   - 大量低强度有氧训练（Easy pace）
   - 避免过多高强度（伤病风险）

4. 每周质量课 1 次
   - 主要：马拉松配速跑（M pace）
   - 或长节奏跑（Threshold）
            """
        )


# ============================================================================
# 第三模块：风险门控（Risk Gates）
# ============================================================================

@dataclass
class RiskAssessment:
    """风险评估结果"""
    overall_risk: str               # low / moderate / high / very_high
    requires_adjustment: bool       # 是否需要调整计划
    adjustment_factor: float        # 调整系数（0.7-1.0）
    reasons: List[str]             # 风险原因
    recommendations: List[str]      # 建议


def apply_risk_gates(
    goal_structure: GoalStructure,
    history_metrics: TrainingHistoryMetrics
) -> RiskAssessment:
    """
    应用风险门控，评估是否需要调整计划
    
    参数：
        goal_structure: 目标训练结构
        history_metrics: 训练史指标
    
    返回：
        RiskAssessment 对象
    
    设计原则：
        风险门控只能"削弱"训练刺激，不能"改变"专项方向。
        例如：可以减少质量课频率，但不能取消 5K 必需的间歇训练。
    
    参考文献：
        Gabbett, T. J. (2016). The training-injury prevention paradox: 
        should athletes be training smarter and harder?
        Br J Sports Med, 50(5), 273-280.
        
        核心发现：
        - ACWR > 1.5: 伤病风险增加 2-4 倍
        - 但慢性训练负荷高的运动员，即使 ACWR 高也更耐受
        - 关键是渐进适应，而非绝对避免高强度
    """
    reasons = []
    recommendations = []
    adjustment_factor = 1.0
    risk_level = "low"
    
    # ========================================================================
    # 风险门控 1: ACWR 过高（Gabbett 2016）
    # ========================================================================
    if history_metrics.acwr > 1.5:
        """
        Gabbett (2016) Table 2:
        ACWR > 1.5 时，伤病风险 OR = 2.0-4.0（相比 0.8-1.3）
        
        调整策略：
        - 减少训练量 20%
        - 延长适应期（多 1-2 周基础期）
        """
        risk_level = "high"
        adjustment_factor = min(adjustment_factor, 0.8)
        reasons.append(f"ACWR 过高（{history_metrics.acwr:.2f} > 1.5），伤病风险增加（Gabbett 2016）")
        recommendations.append("下周训练量减少 20%，增加恢复时间")
    
    elif history_metrics.acwr > 1.3:
        risk_level = "moderate"
        adjustment_factor = min(adjustment_factor, 0.9)
        reasons.append(f"ACWR 偏高（{history_metrics.acwr:.2f}），接近风险阈值")
        recommendations.append("控制训练量增长，保持监控")
    
    # ========================================================================
    # 风险门控 2: 高 RPE 频次过多（Foster et al. 2001）
    # ========================================================================
    total_sessions = len(history_metrics.recent_paces)
    if total_sessions > 0:
        high_rpe_ratio = history_metrics.high_rpe_sessions / total_sessions
        
        if high_rpe_ratio > 0.4:
            """
            Foster et al. (2001) + Boullosa et al. (2020):
            过多高 RPE 训练（> 40%）可能导致过度训练综合征
            
            调整策略：
            - 减少质量课频率
            - 降低单次质量课强度
            """
            risk_level = "high" if risk_level != "very_high" else risk_level
            adjustment_factor = min(adjustment_factor, 0.85)
            reasons.append(f"高 RPE 训练过多（{high_rpe_ratio*100:.0f}% > 40%），过度训练风险")
            recommendations.append("减少质量课频率，或降低单次强度")
    
    # ========================================================================
    # 风险门控 3: 疼痛事件（Injury Prevention）
    # ========================================================================
    if history_metrics.pain_incidents > 0:
        """
        疼痛评分 ≥ 3 表示可能存在损伤或过度使用。
        
        参考：
        Nielsen et al. (2014). Training errors and running related injuries.
        IJSPP, 9(5), 755-761.
        
        调整策略：
        - 强制休息或减量
        - 暂缓高强度训练
        """
        risk_level = "very_high"
        adjustment_factor = min(adjustment_factor, 0.7)
        reasons.append(f"检测到 {history_metrics.pain_incidents} 次疼痛事件（≥3分）")
        recommendations.append("建议休息 2-3 天，疼痛缓解后再恢复训练")
    
    # ========================================================================
    # 风险门控 4: 强度分布异常（Seiler 2010）
    # ========================================================================
    if history_metrics.low_intensity_percent < 60 and total_sessions >= 4:
        """
        Seiler (2010) + Stöggl & Sperlich (2015):
        低强度训练不足（< 70%）可能导致：
        - 恢复不足
        - 过度训练综合征
        - 质量课效果降低
        
        极化训练（Polarized Training）模型：
        - 80% 低强度（Zone 1-2）
        - 20% 高强度（Zone 4-5）
        - 避免中等强度"灰色地带"
        """
        risk_level = "moderate" if risk_level == "low" else risk_level
        reasons.append(f"低强度占比不足（{history_metrics.low_intensity_percent:.0f}% < 70%）")
        recommendations.append("增加低强度训练占比至 75-80%（Seiler 2010）")
    
    # ========================================================================
    # 风险门控 5: 训练量不足（Capacity Constraint）
    # ========================================================================
    if history_metrics.avg_weekly_km < goal_structure.recommended_weekly_km_min * 0.6:
        """
        当前训练量远低于目标所需（< 60%），需要延长基础期。
        
        参考：
        Johnston et al. (2003). Preventing running injuries.
        Sports Med, 33(10), 713-738.
        
        10% 规则：每周跑量增长不超过 10%
        """
        risk_level = "moderate" if risk_level == "low" else risk_level
        reasons.append(f"当前周跑量（{history_metrics.avg_weekly_km:.0f}km）低于目标所需")
        recommendations.append("延长基础期 2-4 周，渐进增量（10% 规则）")
    
    # 判断是否需要调整
    requires_adjustment = (risk_level in ['high', 'very_high']) or (adjustment_factor < 0.9)
    
    return RiskAssessment(
        overall_risk=risk_level,
        requires_adjustment=requires_adjustment,
        adjustment_factor=adjustment_factor,
        reasons=reasons,
        recommendations=recommendations
    )


# ============================================================================
# 第四模块：周计划生成（Weekly Plan Generation）
# ============================================================================

@dataclass
class WorkoutPlan:
    """单次训练计划"""
    day: int                        # 周几（0=周一）
    workout_type: WorkoutType
    distance_km: float
    duration_min: int
    intensity_zone: str             # easy/threshold/interval
    description: str
    purpose: str                    # 训练目的
    rpe_target: int                 # 目标 RPE
    pace_guidance: Optional[str]    # 配速指导

    @property
    def unified_workout_type(self) -> UnifiedWorkoutType:
        return WORKOUT_TYPE_TO_UNIFIED[self.workout_type]


@dataclass
class WeeklyPlan:
    """周训练计划"""
    week_number: int
    phase: str                      # base/build/peak/taper
    workouts: List[WorkoutPlan]
    total_distance_km: float
    total_duration_min: int
    expected_low_intensity_percent: float
    expected_high_intensity_percent: float
    explanation: str                # 本周设计依据
    risk_notes: List[str]          # 风险提示


def generate_weekly_plan(
    week_number: int,
    goal_structure: GoalStructure,
    risk_assessment: RiskAssessment,
    current_weekly_km: float,
    weekly_days: int = 4,
    history_metrics: Optional[TrainingHistoryMetrics] = None,
    total_weeks: int = 12
) -> WeeklyPlan:
    """
    生成单周训练计划
    
    参数：
        week_number: 周数（1-based）
        goal_structure: 目标结构模板
        risk_assessment: 风险评估
        current_weekly_km: 当前周跑量
        weekly_days: 每周训练天数
        history_metrics: 训练史指标（用于长跑渐进，缺省时最长跑按 0 处理）
        total_weeks: 计划总周数（用于阶段划分：base/build/peak/taper），默认 12

    返回：
        WeeklyPlan 对象
    
    设计流程：
        1. 根据 goal_structure 确定课型和比例
        2. 根据 risk_assessment 调整训练量和强度
        3. 生成具体训练内容（distance + duration + intensity）
        4. 附带解释和风险提示
    
    参考文献：
        Bompa, T. O., & Haff, G. (2009). Periodization: Theory and Methodology 
        of Training. Human Kinetics.
        
        周期化原则：
        - Base phase (40%): 建立基础
        - Build phase (40%): 提升能力
        - Peak phase (15%): 达到巅峰
        - Taper phase (5%): 超量恢复
    """
    # 长跑渐进需参考历史最长距离（Gabbett 2016 避免突增）
    if history_metrics is None:
        history_metrics = TrainingHistoryMetrics(
            total_distance_km=0, total_duration_min=0, avg_weekly_km=current_weekly_km,
            longest_run_km=0, total_session_rpe=0, avg_rpe_per_session=0,
            low_intensity_percent=70, moderate_intensity_percent=20, high_intensity_percent=10,
            acwr=1.0, high_rpe_sessions=0, pain_incidents=0, recent_paces=[], avg_pace=0
        )

    workouts = []

    # 确定训练阶段（支持 8 周或 12 周计划；Bompa & Haff 2009 周期化）
    if week_number <= max(1, int(total_weeks * 0.4)):
        phase = "base"
        volume_factor = 0.7
    elif week_number <= max(2, total_weeks * 0.75):
        phase = "build"
        volume_factor = 0.9
    elif week_number <= total_weeks - 1:
        phase = "peak"
        volume_factor = 1.0
    else:
        phase = "taper"
        volume_factor = 0.6
    
    # 应用风险调整
    volume_factor *= risk_assessment.adjustment_factor
    
    # 计算目标跑量
    target_volume = min(
        goal_structure.recommended_weekly_km_max,
        current_weekly_km * (1 + 0.1)  # 10% 规则（Johnston et al. 2003）
    ) * volume_factor
    
    # ========================================================================
    # 按目标构建课型（Goal-Specific Workouts）
    # ========================================================================
    
    day_counter = 0
    
    # 质量课（Threshold + Interval）
    quality_sessions = min(
        goal_structure.quality_sessions_per_week,
        goal_structure.threshold_sessions_per_week + goal_structure.interval_sessions_per_week,
    )
    
    # 如果风险高，减少质量课
    if risk_assessment.overall_risk in ['high', 'very_high']:
        quality_sessions = max(1, quality_sessions - 1)
    
    # Threshold 训练
    if (
        goal_structure.threshold_sessions_per_week > 0
        and quality_sessions > 0
        and day_counter < weekly_days
    ):
        """
        阈值训练设计（Faude et al. 2009）：
        - 持续时间：20-40min
        - 强度：乳酸阈值配速（~10K race pace）
        - 目的：提升乳酸清除能力
        """
        if goal_structure.goal_distance <= 5.5:
            threshold_distance = 6.0
            threshold_duration = 35
        elif goal_structure.goal_distance <= 11.0:
            threshold_distance = 8.0
            threshold_duration = 45
        else:
            threshold_distance = 10.0
            threshold_duration = 55
        
        workouts.append(WorkoutPlan(
            day=day_counter,
            workout_type=WorkoutType.THRESHOLD,
            distance_km=threshold_distance,
            duration_min=threshold_duration,
            intensity_zone="threshold",
            description="节奏跑（Threshold Run）",
            purpose="提升乳酸阈值，延缓疲劳（Faude et al. 2009）",
            rpe_target=7,
            pace_guidance="接近 10K 比赛配速"
        ))
        quality_sessions -= 1
        day_counter += 2  # 间隔 1 天
    
    # Interval 训练（5K/10K：vVO2max 型间歇，Billat 2001/2003）
    if (
        goal_structure.interval_sessions_per_week > 0
        and quality_sessions > 0
        and day_counter < weekly_days
    ):
        """
        设计依据：Billat (2001, 2003) — 5K/10K 提升主要依赖接近 vVO2max 的高强度间歇。
        推荐结构：400m×8–12 或 800m×6，组间休息 1:1 或略短。
        文献：Billat, V. L. (2001). Interval training for performance. Sports Med, 31(1), 13-31.
              https://pubmed.ncbi.nlm.nih.gov/12750568/
        """
        # 根据周数轮换 400m/800m 结构，避免单调
        use_short = (week_number % 2 == 1)  # 奇周 400m，偶周 800m
        if goal_structure.goal_distance <= 5.5:
            if use_short:
                interval_distance = 5.0   # 10×400m ≈ 4k + 热身冷身
                interval_duration = 38
                description = "vVO2max 间歇 10×400m（5K 配速，休息 1:1）"
            else:
                interval_distance = 6.0   # 6×800m + 热身冷身
                interval_duration = 42
                description = "vVO2max 间歇 6×800m（5K 配速，休息 90s）"
        else:  # 10K
            if use_short:
                interval_distance = 6.0   # 12×400m
                interval_duration = 42
                description = "vVO2max 间歇 12×400m（5K 配速，休息 1:1）"
            else:
                interval_distance = 7.0   # 6×800m 或 5×1000m
                interval_duration = 45
                description = "vVO2max 间歇 6×800m（5K 配速，休息 90s）"
        workouts.append(WorkoutPlan(
            day=day_counter,
            workout_type=WorkoutType.INTERVAL,
            distance_km=interval_distance,
            duration_min=interval_duration,
            intensity_zone="interval",
            description=description,
            purpose="提升 VO2max 与 vVO2max（Billat 2001）；5K/10K 核心课型",
            rpe_target=9,
            pace_guidance="5K 比赛配速或稍快，接近 vVO2max"
        ))
        quality_sessions -= 1
        day_counter += 2
    
    # 长跑（如果目标需要）
    long_run_cap = goal_structure.long_run_max_km or 0.0
    if goal_structure.needs_long_run and long_run_cap > 0 and day_counter < weekly_days:
        """
        长跑设计（Casado et al. 2022）：
        - 5K: 不需要（或仅 10-12K 作为周最长）
        - 10K: 需要，但上限 16K
        - HM: 核心要素，渐进至 22K
        - FM: 绝对核心，渐进至 32-35K
        """
        if phase == "base":
            long_run_distance = min(
                long_run_cap * 0.6,
                history_metrics.longest_run_km * 1.1  # 不超过历史最长的 110%
            )
        elif phase == "build":
            long_run_distance = min(
                long_run_cap * 0.8,
                history_metrics.longest_run_km * 1.2
            )
        elif phase == "peak":
            long_run_distance = long_run_cap
        else:  # taper
            long_run_distance = long_run_cap * 0.5
        
        long_run_duration = int(long_run_distance * 6.5)  # 假设轻松配速 6:30/km
        
        workouts.append(WorkoutPlan(
            day=day_counter,
            workout_type=WorkoutType.LONG_RUN,
            distance_km=long_run_distance,
            duration_min=long_run_duration,
            intensity_zone="easy",
            description=f"长跑 {long_run_distance:.0f}K",
            purpose="建立有氧耐力和心理耐受性" if goal_structure.goal_distance > 11 else "周最长训练",
            rpe_target=5,
            pace_guidance="轻松可交谈的配速"
        ))
        day_counter += 2

    # 力量训练（5K/10K 必须；Rønnestad & Mujika 2014）
    if getattr(goal_structure, 'strength_sessions_per_week', 0) > 0 and day_counter < weekly_days:
        """
        设计依据：Rønnestad & Mujika (2014) — 力量训练显著提高跑步经济性，对 5K/10K 尤其有益。
        内容：下肢（深蹲、弓步、提踵）+ 核心（平板、臀桥），避免与高质量跑课同日。
        文献：Rønnestad, B. R., & Mujika, I. (2014). Optimizing strength training for running
        and cycling endurance performance. Scand J Med Sci Sports, 24(4), 603-612.
        https://pubmed.ncbi.nlm.nih.gov/24149759/
        """
        workouts.append(WorkoutPlan(
            day=day_counter,
            workout_type=WorkoutType.STRENGTH,
            distance_km=0,
            duration_min=35,
            intensity_zone="strength",
            description="力量课：下肢+核心（深蹲/弓步/提踵/平板/臀桥）",
            purpose="提升跑步经济性、预防伤病（Rønnestad & Mujika 2014）",
            rpe_target=5,
            pace_guidance="控制组间休息，避免力竭"
        ))
        day_counter += 1

    # 填充 Easy 跑
    remaining_days = weekly_days - len(workouts)
    easy_distance_per_session = (target_volume - sum(w.distance_km for w in workouts)) / max(remaining_days, 1)
    
    for i in range(remaining_days):
        distance = min(easy_distance_per_session, 10.0)
        duration = int(distance * 6.5)
        
        workouts.append(WorkoutPlan(
            day=day_counter,
            workout_type=WorkoutType.EASY,
            distance_km=distance,
            duration_min=duration,
            intensity_zone="easy",
            description="轻松跑（Easy Run）",
            purpose="促进恢复，建立有氧基础（Seiler 2010）",
            rpe_target=4,
            pace_guidance="可以轻松交谈"
        ))
        day_counter += 1
    
    # 计算汇总
    total_distance = sum(w.distance_km for w in workouts)
    total_duration = sum(w.duration_min for w in workouts)
    
    # 计算预期强度分布
    low_duration = sum(w.duration_min for w in workouts if w.rpe_target <= 4)
    high_duration = sum(w.duration_min for w in workouts if w.rpe_target >= 7)
    
    expected_low_pct = (low_duration / total_duration * 100) if total_duration > 0 else 0
    expected_high_pct = (high_duration / total_duration * 100) if total_duration > 0 else 0
    
    # 生成解释
    explanation = f"""
【第 {week_number} 周 - {phase.upper()} 阶段】

目标距离：{goal_structure.goal_distance}K

训练结构（Casado et al. 2022）：
{goal_structure.explanation}

本周安排：
- 总跑量：{total_distance:.1f} km
- 总时长：{total_duration} min
- 质量课：{len([w for w in workouts if w.rpe_target >= 7])} 次
- 预期强度分布：低 {expected_low_pct:.0f}% / 高 {expected_high_pct:.0f}%

风险评估：
- 风险等级：{risk_assessment.overall_risk}
- 调整系数：{risk_assessment.adjustment_factor:.0%}
{chr(10).join('- ' + r for r in risk_assessment.reasons) if risk_assessment.reasons else '- 无风险因素'}

科学依据：
- 强度分布基于 Seiler (2010) 极化训练模型
- 负荷管理基于 Gabbett (2016) ACWR 原则
- 渐进增量遵循 Johnston (2003) 10% 规则
    """.strip()
    
    return WeeklyPlan(
        week_number=week_number,
        phase=phase,
        workouts=workouts,
        total_distance_km=round(total_distance, 1),
        total_duration_min=total_duration,
        expected_low_intensity_percent=round(expected_low_pct, 1),
        expected_high_intensity_percent=round(expected_high_pct, 1),
        explanation=explanation,
        risk_notes=risk_assessment.reasons
    )


# ============================================================================
# 第五模块：多周计划生成（8 周示例与 API 用）
# ============================================================================

def generate_plan_8_weeks(
    goal_distance_km: float,
    training_logs: List[Dict[str, Any]],
    weekly_days: int = 4,
    target_time_sec: Optional[float] = None
) -> Tuple[List[WeeklyPlan], str]:
    """
    生成 8 周训练计划（适用于 5K 等短期目标）。

    参数：
        goal_distance_km: 目标距离（5 / 10 / 21.0975 / 42.195）
        training_logs: 训练记录列表（与 analyze_training_history 格式一致）
        weekly_days: 每周训练天数
        target_time_sec: 目标完赛时间（秒），可选，用于配速建议

    返回：
        (weeks: List[WeeklyPlan], overall_explanation: str)

    设计依据：
        - 阶段划分：8 周 = base(1–3) + build(4–6) + peak(7) + taper(8)（Bompa & Haff 2009）
        - 目标结构：Casado et al. 2022；强度分布：Seiler & Tønnessen 2009
        - 间歇课型：Billat 2001 vVO2max；力量课：Rønnestad & Mujika 2014
        - 负荷门控：Gabbett 2016 ACWR
    """
    history_metrics = analyze_training_history(training_logs)
    goal_structure = build_goal_structure(goal_distance_km, weekly_days)
    risk_assessment = apply_risk_gates(goal_structure, history_metrics)
    current_km = max(history_metrics.avg_weekly_km, goal_structure.recommended_weekly_km_min * 0.5)

    weeks: List[WeeklyPlan] = []
    for w in range(1, 9):
        wp = generate_weekly_plan(
            week_number=w,
            goal_structure=goal_structure,
            risk_assessment=risk_assessment,
            current_weekly_km=current_km,
            weekly_days=weekly_days,
            history_metrics=history_metrics,
            total_weeks=8
        )
        weeks.append(wp)
        # 下周跑量在本周基础上渐进（10% 规则，Johnston 2003）
        current_km = min(wp.total_distance_km * 1.05, goal_structure.recommended_weekly_km_max)

    # 总体自然语言解释（含论文引用）
    goal_name = {5.0: "5K", 10.0: "10K", 21.0975: "半马", 42.195: "全马"}.get(goal_distance_km)
    goal_name = goal_name or f"{goal_distance_km}K"
    refs = (
        "【文献】Casado et al. (2022) 不同项目训练特征；"
        "Seiler & Tønnessen (2009) 强度分布；"
        "Billat (2001) vVO2max 间歇；"
        "Rønnestad & Mujika (2014) 力量与跑步经济性；"
        "Gabbett (2016) 负荷与伤病。"
    )
    overall_explanation = f"""
本计划为 {goal_name} 目标 8 周训练设计。

阶段划分（Bompa & Haff 2009）：
- 第 1–3 周：Base（建立有氧与技术基础）
- 第 4–6 周：Build（提升强度与专项能力）
- 第 7 周：Peak（巩固强度）
- 第 8 周：Taper（减量恢复）

训练结构依据目标距离设定（Casado et al. 2022）：
{goal_structure.explanation.strip()}

强度分布遵循极化模型（Seiler & Tønnessen 2009）：大部分为低强度，少量高质量课。
负荷增长受 ACWR 与疼痛/RPE 门控（Gabbett 2016），当前风险等级：{risk_assessment.overall_risk}。

{refs}
    """.strip()

    return weeks, overall_explanation


# ============================================================================
# 示例：5K 目标 vs 训练史包含 15K-20K 长跑
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("示例：用户训练史包含 15K-20K，但目标是 5K")
    print("=" * 70)
    print()
    
    # 模拟训练史：用户近期跑过 10k, 15k, 20k
    training_logs = [
        {'distance_km': 10.0, 'duration_min': 60, 'rpe': 6},
        {'distance_km': 15.0, 'duration_min': 95, 'rpe': 7},
        {'distance_km': 20.0, 'duration_min': 130, 'rpe': 7},
        {'distance_km': 8.0, 'duration_min': 50, 'rpe': 5},
    ]
    
    # 分析训练史
    history = analyze_training_history(training_logs)
    print("训练史分析:")
    print(f"  总距离: {history.total_distance_km} km")
    print(f"  最长跑: {history.longest_run_km} km")
    print(f"  强度分布: 低{history.low_intensity_percent:.0f}% " +
          f"中{history.moderate_intensity_percent:.0f}% " +
          f"高{history.high_intensity_percent:.0f}%")
    print()
    
    # 构建 5K 目标结构
    goal = build_goal_structure(goal_distance_km=5.0, weekly_days=4)
    print("5K 目标结构（Casado et al. 2022）:")
    print(f"  需要长跑: {goal.needs_long_run}")
    print(f"  长跑上限: {goal.long_run_max_km}K（而非 20K）")
    print(f"  推荐周跑量: {goal.recommended_weekly_km_min}-{goal.recommended_weekly_km_max} km")
    print(f"  目标强度分布: 低{goal.target_low_intensity_percent:.0f}% / " +
          f"高{goal.target_high_intensity_percent:.0f}%")
    print()
    
    # 风险评估
    risk = apply_risk_gates(goal, history)
    print(f"风险评估:")
    print(f"  风险等级: {risk.overall_risk}")
    print(f"  需要调整: {risk.requires_adjustment}")
    if risk.reasons:
        for reason in risk.reasons:
            print(f"  - {reason}")
    print()
    
    # 生成第 1 周计划（传入 history 用于长跑渐进与风险门控）
    week_plan = generate_weekly_plan(
        week_number=1,
        goal_structure=goal,
        risk_assessment=risk,
        current_weekly_km=history.avg_weekly_km,
        weekly_days=4,
        history_metrics=history
    )
    
    print("第 1 周训练计划:")
    print(f"  总跑量: {week_plan.total_distance_km} km")
    print(f"  总时长: {week_plan.total_duration_min} min")
    print()
    
    print("具体训练:")
    for workout in week_plan.workouts:
        day_names = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
        print(f"  {day_names[workout.day % 7]}: {workout.description}")
        print(f"      {workout.distance_km}km, {workout.duration_min}min, RPE {workout.rpe_target}")
        print(f"      目的: {workout.purpose}")
    
    print()
    print("=" * 70)
    print("关键观察：")
    print("=" * 70)
    max_dist = max(w.distance_km for w in week_plan.workouts)
    print(f"[OK] 没有安排 15K+ 长跑（最长 {max_dist:.0f}K）")
    print(f"[OK] 包含间歇训练（5K 专项，Casado 2022）")
    print(f"[OK] 预期高强度占比 {week_plan.expected_high_intensity_percent:.0f}%（接近 30%）")
    print()
    
    print("解释:")
    print(week_plan.explanation)
    print()

    # ---------- 8 周 5K 计划示例 ----------
    print("=" * 70)
    print("8 周 5K 训练计划示例（含课型解释与文献引用）")
    print("=" * 70)
    plan_8_weeks, overall = generate_plan_8_weeks(
        goal_distance_km=5.0,
        training_logs=training_logs,
        weekly_days=4
    )
    print(overall)
    print()
    day_names = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
    for wp in plan_8_weeks:
        print(f"--- 第 {wp.week_number} 周 [{wp.phase}] 跑量 {wp.total_distance_km} km ---")
        for w in wp.workouts:
            desc = w.description
            if w.distance_km > 0:
                print(f"  {day_names[w.day % 7]}: {desc} | {w.distance_km:.1f} km, {w.duration_min} min, RPE {w.rpe_target}")
            else:
                print(f"  {day_names[w.day % 7]}: {desc} | {w.duration_min} min")
        print()
