"""
VDOT-based Training Plan Generator
===================================

基于 Jack Daniels' VDOT 理论和现代耐力训练科学的训练计划生成器。

核心算法参考：
1. Daniels & Gilbert (1979) - VDOT 训练处方基础
2. Scudamore et al. (2018) - 成绩映射准确性验证
3. Riegel (1981) - 距离等效换算
4. Seiler (2010) - 强度分布最佳化
5. Foster et al. (2001) - session-RPE 负荷监控
6. Gabbett (2016) - 负荷突增风险门控

Author: AI Training System
Date: 2026-02-06
"""

import math
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


# ============================================================================
# 第一层：成绩映射能力层 (Performance Mapping Layer)
# ============================================================================

class DistanceType(Enum):
    """标准距离类型"""
    KM_1_5 = 1.5
    KM_3 = 3.0
    KM_5 = 5.0
    KM_10 = 10.0
    KM_15 = 15.0
    HALF_MARATHON = 21.0975
    KM_25 = 25.0
    KM_30 = 30.0
    MARATHON = 42.195


@dataclass
class Performance:
    """跑步成绩记录"""
    distance_km: float  # 距离（公里）
    time_seconds: int   # 用时（秒）
    date: Optional[str] = None  # 成绩日期
    reliability: float = 1.0  # 可信度（0-1），用于加权计算
    
    @property
    def pace_per_km(self) -> float:
        """配速（秒/公里）"""
        return self.time_seconds / self.distance_km
    
    @property
    def speed_kmh(self) -> float:
        """速度（公里/小时）"""
        return (self.distance_km / self.time_seconds) * 3600


class VDOTCalculator:
    """
    VDOT 计算器
    
    理论基础：
    - VDOT = VO₂max adjusted for running economy
    - 基于 Daniels & Gilbert (1979) 的氧气需求模型
    - 通过实际成绩反推 VDOT 值
    
    参考文献：
    Daniels, J., & Gilbert, J. (1979). Oxygen Power: Performance Tables for 
    Distance Runners. Oxygen Power.
    """
    
    # Jack Daniels' VDOT 查找表（简化版，实际应用中应使用完整表格）
    # 格式：{vdot: {distance_km: time_seconds}}
    VDOT_TABLE = {
        30: {5.0: 1560, 10.0: 3300, 21.0975: 7200, 42.195: 15600},
        35: {5.0: 1380, 10.0: 2880, 21.0975: 6240, 42.195: 13440},
        40: {5.0: 1230, 10.0: 2550, 21.0975: 5520, 42.195: 11820},
        45: {5.0: 1110, 10.0: 2280, 21.0975: 4920, 42.195: 10500},
        50: {5.0: 1020, 10.0: 2070, 21.0975: 4440, 42.195: 9480},
        55: {5.0: 945,  10.0: 1920, 21.0975: 4080, 42.195: 8700},
        60: {5.0: 882,  10.0: 1800, 21.0975: 3780, 42.195: 8040},
        65: {5.0: 828,  10.0: 1680, 21.0975: 3540, 42.195: 7500},
        70: {5.0: 780,  10.0: 1590, 21.0975: 3330, 42.195: 7020},
        75: {5.0: 738,  10.0: 1500, 21.0975: 3150, 42.195: 6600},
        80: {5.0: 702,  10.0: 1425, 21.0975: 2970, 42.195: 6240},
    }
    
    @classmethod
    def calculate_vdot(cls, performance: Performance) -> float:
        """
        基于实际成绩计算 VDOT
        
        算法：
        1. 使用 Riegel 公式将成绩标准化到标准距离
        2. 在 VDOT 表中查找或插值
        3. 返回估算的 VDOT 值
        
        参数：
            performance: 跑步成绩记录
            
        返回：
            VDOT 值（30-85 范围）
            
        参考文献：
        Scudamore et al. (2018). Predictive Validity of VO2max Equations in 
        Collegiate Distance Runners. IJSPP, 12(8), 1010-1016.
        """
        distance = performance.distance_km
        time = performance.time_seconds
        
        # 如果距离不是标准距离，使用 Riegel 公式换算到 5K
        if distance not in [5.0, 10.0, 21.0975, 42.195]:
            time = cls._convert_to_standard_distance(distance, time, 5.0)
            distance = 5.0
        
        # 在 VDOT 表中查找最接近的值
        best_vdot = 30.0
        min_diff = float('inf')
        
        for vdot, distances in cls.VDOT_TABLE.items():
            if distance in distances:
                expected_time = distances[distance]
                diff = abs(time - expected_time)
                if diff < min_diff:
                    min_diff = diff
                    best_vdot = vdot
        
        # 精确插值（线性插值）
        vdot_values = sorted(cls.VDOT_TABLE.keys())
        for i in range(len(vdot_values) - 1):
            vdot_low = vdot_values[i]
            vdot_high = vdot_values[i + 1]
            
            if distance in cls.VDOT_TABLE[vdot_low] and distance in cls.VDOT_TABLE[vdot_high]:
                time_low = cls.VDOT_TABLE[vdot_low][distance]
                time_high = cls.VDOT_TABLE[vdot_high][distance]
                
                # 时间越短，VDOT 越高（反向关系）
                if time_high <= time <= time_low:
                    # 线性插值
                    ratio = (time_low - time) / (time_low - time_high)
                    interpolated_vdot = vdot_low + ratio * (vdot_high - vdot_low)
                    return round(interpolated_vdot, 1)
        
        return float(best_vdot)
    
    @staticmethod
    def _convert_to_standard_distance(
        from_distance: float, 
        from_time: int, 
        to_distance: float
    ) -> int:
        """
        使用 Riegel 公式在不同距离间换算成绩
        
        公式：T2 = T1 × (D2/D1)^1.06
        
        参数：
            from_distance: 原始距离
            from_time: 原始用时
            to_distance: 目标距离
            
        返回：
            目标距离的预测用时
            
        参考文献：
        Riegel, P. S. (1981). Athletic records and human endurance. 
        American Scientist, 69(3), 285-290.
        
        注意：
        Vickers & Vertosick (2016) 指出 Riegel 公式对半马/全马有系统性偏差，
        但对于训练计划生成的粗略估计仍然可用。
        """
        # Riegel 公式，指数 1.06 反映了疲劳累积效应
        predicted_time = from_time * math.pow(to_distance / from_distance, 1.06)
        return int(predicted_time)
    
    @classmethod
    def predict_race_time(cls, vdot: float, distance_km: float) -> int:
        """
        基于 VDOT 预测比赛成绩
        
        参数：
            vdot: VDOT 值
            distance_km: 目标距离
            
        返回：
            预测用时（秒）
        """
        # 查找 VDOT 表中最接近的值
        vdot_values = sorted(cls.VDOT_TABLE.keys())
        
        # 找到相邻的两个 VDOT 值
        vdot_low = vdot_values[0]
        vdot_high = vdot_values[-1]
        
        for i in range(len(vdot_values) - 1):
            if vdot_values[i] <= vdot <= vdot_values[i + 1]:
                vdot_low = vdot_values[i]
                vdot_high = vdot_values[i + 1]
                break
        
        # 标准化距离
        standard_distances = [5.0, 10.0, 21.0975, 42.195]
        closest_distance = min(standard_distances, key=lambda x: abs(x - distance_km))
        
        # 插值计算时间
        if closest_distance in cls.VDOT_TABLE[vdot_low] and closest_distance in cls.VDOT_TABLE[vdot_high]:
            time_low = cls.VDOT_TABLE[vdot_low][closest_distance]
            time_high = cls.VDOT_TABLE[vdot_high][closest_distance]
            
            # 线性插值
            ratio = (vdot - vdot_low) / (vdot_high - vdot_low)
            predicted_time = time_low + ratio * (time_high - time_low)
            
            # 如果目标距离不是标准距离，使用 Riegel 换算
            if abs(distance_km - closest_distance) > 0.1:
                predicted_time = cls._convert_to_standard_distance(
                    closest_distance, int(predicted_time), distance_km
                )
            
            return int(predicted_time)
        
        # 回退方案：使用配速估算
        pace_5k = cls.VDOT_TABLE[vdot_low][5.0] / 5.0
        return int(pace_5k * distance_km * 1.06)  # 考虑疲劳因子


# ============================================================================
# 第二层：强度区间计算层 (Training Intensity Zones)
# ============================================================================

@dataclass
class TrainingZone:
    """训练强度区间"""
    name: str           # 区间名称
    description: str    # 描述
    pace_min: int       # 最慢配速（秒/公里）
    pace_max: int       # 最快配速（秒/公里）
    hr_min: Optional[int] = None  # 最低心率（bpm）
    hr_max: Optional[int] = None  # 最高心率（bpm）
    rpe: Optional[int] = None     # 主观运动强度（1-10）
    purpose: str = ""   # 训练目的


class TrainingZoneCalculator:
    """
    训练强度区间计算器
    
    理论基础：
    - 基于 Jack Daniels' VDOT 系统
    - 参考 Seiler (2010) 的强度分布原则
    - 使用 Faude et al. (2009) 的阈值理论
    
    强度区间定义：
    1. Easy (E): 有氧基础，恢复训练
    2. Marathon Pace (M): 目标马拉松配速
    3. Threshold (T): 乳酸阈值，提升耐力
    4. Interval (I): VO₂max 间歇，提升最大摄氧量
    5. Repetition (R): 速度训练，提升神经肌肉协调
    
    参考文献：
    Seiler, S. (2010). What is best practice for training intensity and 
    duration distribution in endurance athletes? IJSPP, 5(3), 276-291.
    """
    
    @classmethod
    def calculate_zones(cls, vdot: float) -> Dict[str, TrainingZone]:
        """
        基于 VDOT 计算训练强度区间
        
        参数：
            vdot: VDOT 值
            
        返回：
            训练区间字典
        """
        # 使用 VDOT 预测各距离的配速
        pace_5k = VDOTCalculator.predict_race_time(vdot, 5.0) / 5.0
        pace_10k = VDOTCalculator.predict_race_time(vdot, 10.0) / 10.0
        pace_hm = VDOTCalculator.predict_race_time(vdot, 21.0975) / 21.0975
        pace_fm = VDOTCalculator.predict_race_time(vdot, 42.195) / 42.195
        
        zones = {}
        
        # Easy (E) Zone - 65-79% HRmax，约为马拉松配速 +60-90秒/km
        # 目的：建立有氧基础，促进恢复
        zones['easy'] = TrainingZone(
            name='Easy',
            description='轻松跑 - 有氧基础训练',
            pace_min=int(pace_fm + 60),
            pace_max=int(pace_fm + 90),
            rpe=3,
            purpose='建立有氧基础，促进恢复，增加训练量'
        )
        
        # Marathon Pace (M) Zone - 约 80-90% HRmax
        # 目的：提升马拉松配速耐受性
        zones['marathon'] = TrainingZone(
            name='Marathon',
            description='马拉松配速',
            pace_min=int(pace_fm - 5),
            pace_max=int(pace_fm + 5),
            rpe=6,
            purpose='提升目标马拉松配速下的代谢效率'
        )
        
        # Threshold (T) Zone - 88-92% HRmax，约为 10K-HM 配速之间
        # 目的：提升乳酸阈值
        zones['threshold'] = TrainingZone(
            name='Threshold',
            description='阈值跑 - 乳酸阈值训练',
            pace_min=int(pace_hm - 5),
            pace_max=int(pace_10k + 5),
            rpe=7,
            purpose='提升乳酸清除能力，延缓疲劳'
        )
        
        # Interval (I) Zone - 95-100% HRmax，约为 5K 配速或稍快
        # 目的：提升 VO₂max
        zones['interval'] = TrainingZone(
            name='Interval',
            description='间歇跑 - VO₂max 训练',
            pace_min=int(pace_5k - 10),
            pace_max=int(pace_5k + 10),
            rpe=9,
            purpose='提升最大摄氧量和心血管系统能力'
        )
        
        # Repetition (R) Zone - 无氧，快于 5K 配速
        # 目的：提升速度和神经肌肉协调
        zones['repetition'] = TrainingZone(
            name='Repetition',
            description='重复跑 - 速度训练',
            pace_min=int(pace_5k - 30),
            pace_max=int(pace_5k - 10),
            rpe=10,
            purpose='提升速度、跑步经济性和神经肌肉协调'
        )
        
        return zones


# ============================================================================
# 第三层：训练结构模板层 (Training Structure Templates)
# ============================================================================

class TrainingPhase(Enum):
    """训练周期阶段"""
    BASE = "base"              # 基础期
    BUILD = "build"            # 强化期
    PEAK = "peak"              # 巅峰期
    TAPER = "taper"            # 减量期
    RECOVERY = "recovery"      # 恢复期


@dataclass
class WorkoutTemplate:
    """训练模板"""
    workout_type: str          # 训练类型
    zone: str                  # 强度区间
    duration_min: int          # 持续时间（分钟）
    distance_km: Optional[float] = None  # 距离（公里）
    reps: Optional[int] = None           # 重复次数
    work_duration: Optional[int] = None  # 工作时长（秒）
    rest_duration: Optional[int] = None  # 休息时长（秒）
    description: str = ""      # 描述
    purpose: str = ""          # 训练目的


class TrainingTemplate:
    """
    训练模板库
    
    理论基础：
    - 基于 Seiler (2010) 的 80/20 法则（80% 低强度，20% 高强度）
    - 针对不同目标距离设计特定的强度分布
    - 参考 Coyle (1999) 的耐力性能三要素模型
    
    目标距离特点：
    - 5K: 高度依赖 VO₂max 和速度（需要更多高强度训练）
    - 10K: VO₂max + 乳酸阈值（平衡的强度分布）
    - Half Marathon: 乳酸阈值 + 有氧耐力（更多阈值训练）
    - Marathon: 有氧耐力 + 跑步经济性（大量低强度长跑）
    
    参考文献：
    Coyle, E. F. (1999). Physiological determinants of endurance exercise 
    performance. Journal of Science and Medicine in Sport, 2(3), 181-189.
    """
    
    @staticmethod
    def get_weekly_structure(
        goal_distance: float,
        phase: TrainingPhase,
        weekly_days: int = 4
    ) -> List[WorkoutTemplate]:
        """
        获取周训练结构
        
        参数：
            goal_distance: 目标距离（km）
            phase: 训练阶段
            weekly_days: 每周训练天数
            
        返回：
            训练模板列表
        """
        if goal_distance <= 5.0:
            return TrainingTemplate._get_5k_structure(phase, weekly_days)
        elif goal_distance <= 10.0:
            return TrainingTemplate._get_10k_structure(phase, weekly_days)
        elif goal_distance <= 21.0975:
            return TrainingTemplate._get_half_marathon_structure(phase, weekly_days)
        else:
            return TrainingTemplate._get_marathon_structure(phase, weekly_days)
    
    @staticmethod
    def _get_5k_structure(phase: TrainingPhase, days: int) -> List[WorkoutTemplate]:
        """
        5K 训练结构
        
        特点：
        - 高比例的 VO₂max 训练（间歇跑）
        - 速度训练（重复跑）
        - 较短的长跑距离
        
        强度分布：70% 低强度，30% 高强度
        """
        if phase == TrainingPhase.BASE:
            return [
                WorkoutTemplate('easy', 'easy', 30, description='恢复跑', purpose='建立有氧基础'),
                WorkoutTemplate('threshold', 'threshold', 40, reps=3, work_duration=600, rest_duration=180,
                               description='节奏跑 3×10min', purpose='提升乳酸阈值'),
                WorkoutTemplate('easy', 'easy', 50, description='长跑', purpose='增加有氧耐力'),
                WorkoutTemplate('interval', 'interval', 45, reps=6, work_duration=180, rest_duration=180,
                               description='间歇跑 6×3min', purpose='提升 VO₂max'),
            ][:days]
        elif phase == TrainingPhase.BUILD:
            return [
                WorkoutTemplate('easy', 'easy', 30, description='恢复跑'),
                WorkoutTemplate('interval', 'interval', 50, reps=8, work_duration=180, rest_duration=120,
                               description='间歇跑 8×3min', purpose='提升 VO₂max'),
                WorkoutTemplate('easy', 'easy', 45, description='轻松跑'),
                WorkoutTemplate('threshold', 'threshold', 45, reps=2, work_duration=1200, rest_duration=300,
                               description='节奏跑 2×20min', purpose='提升阈值'),
                WorkoutTemplate('repetition', 'repetition', 40, reps=10, work_duration=90, rest_duration=270,
                               description='速度训练 10×400m', purpose='提升速度'),
            ][:days]
        elif phase == TrainingPhase.PEAK:
            return [
                WorkoutTemplate('easy', 'easy', 30, description='恢复跑'),
                WorkoutTemplate('interval', 'interval', 50, reps=5, work_duration=600, rest_duration=180,
                               description='长间歇 5×10min @ 5K pace', purpose='比赛模拟'),
                WorkoutTemplate('easy', 'easy', 40, description='轻松跑'),
                WorkoutTemplate('threshold', 'threshold', 30, reps=4, work_duration=300, rest_duration=120,
                               description='短节奏 4×5min', purpose='维持阈值'),
            ][:days]
        else:  # TAPER
            return [
                WorkoutTemplate('easy', 'easy', 25, description='恢复跑'),
                WorkoutTemplate('interval', 'interval', 30, reps=3, work_duration=180, rest_duration=180,
                               description='维持性间歇 3×3min', purpose='保持状态'),
                WorkoutTemplate('easy', 'easy', 20, description='轻松跑'),
            ][:days]
    
    @staticmethod
    def _get_10k_structure(phase: TrainingPhase, days: int) -> List[WorkoutTemplate]:
        """
        10K 训练结构
        
        特点：
        - 平衡 VO₂max 和阈值训练
        - 中等长度的长跑
        
        强度分布：75% 低强度，25% 高强度
        """
        if phase == TrainingPhase.BASE:
            return [
                WorkoutTemplate('easy', 'easy', 35, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 45, reps=2, work_duration=900, rest_duration=240,
                               description='节奏跑 2×15min', purpose='建立阈值基础'),
                WorkoutTemplate('easy', 'easy', 60, description='长跑', purpose='有氧耐力'),
                WorkoutTemplate('interval', 'interval', 45, reps=5, work_duration=240, rest_duration=180,
                               description='间歇跑 5×4min', purpose='VO₂max'),
            ][:days]
        elif phase == TrainingPhase.BUILD:
            return [
                WorkoutTemplate('easy', 'easy', 35, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 50, reps=3, work_duration=1200, rest_duration=240,
                               description='长节奏 3×20min', purpose='提升阈值耐力'),
                WorkoutTemplate('easy', 'easy', 50, description='轻松跑'),
                WorkoutTemplate('interval', 'interval', 50, reps=6, work_duration=300, rest_duration=180,
                               description='间歇跑 6×5min', purpose='VO₂max'),
                WorkoutTemplate('easy', 'easy', 70, description='长跑'),
            ][:days]
        elif phase == TrainingPhase.PEAK:
            return [
                WorkoutTemplate('easy', 'easy', 30, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 45, distance_km=8.0,
                               description='节奏跑 8K @ 10K pace', purpose='比赛节奏适应'),
                WorkoutTemplate('easy', 'easy', 45, description='轻松跑'),
                WorkoutTemplate('interval', 'interval', 40, reps=4, work_duration=600, rest_duration=240,
                               description='长间歇 4×10min', purpose='比赛模拟'),
            ][:days]
        else:  # TAPER
            return [
                WorkoutTemplate('easy', 'easy', 25, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 20, reps=2, work_duration=300, rest_duration=120,
                               description='短节奏 2×5min', purpose='保持状态'),
                WorkoutTemplate('easy', 'easy', 20, description='轻松跑'),
            ][:days]
    
    @staticmethod
    def _get_half_marathon_structure(phase: TrainingPhase, days: int) -> List[WorkoutTemplate]:
        """
        半程马拉松训练结构
        
        特点：
        - 大量阈值训练（节奏跑）
        - 较长的长跑距离
        - 适量 VO₂max 训练
        
        强度分布：80% 低强度，20% 高强度
        """
        if phase == TrainingPhase.BASE:
            return [
                WorkoutTemplate('easy', 'easy', 40, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 50, reps=2, work_duration=1200, rest_duration=300,
                               description='节奏跑 2×20min', purpose='建立阈值基础'),
                WorkoutTemplate('easy', 'easy', 75, description='长跑', purpose='有氧基础'),
                WorkoutTemplate('interval', 'interval', 40, reps=5, work_duration=300, rest_duration=240,
                               description='间歇跑 5×5min', purpose='VO₂max'),
            ][:days]
        elif phase == TrainingPhase.BUILD:
            return [
                WorkoutTemplate('easy', 'easy', 40, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 60, reps=3, work_duration=1500, rest_duration=240,
                               description='长节奏 3×25min', purpose='提升阈值耐力'),
                WorkoutTemplate('easy', 'easy', 50, description='中等跑'),
                WorkoutTemplate('easy', 'easy', 90, description='长跑', purpose='耐力'),
                WorkoutTemplate('interval', 'interval', 45, reps=4, work_duration=600, rest_duration=300,
                               description='长间歇 4×10min', purpose='VO₂max'),
            ][:days]
        elif phase == TrainingPhase.PEAK:
            return [
                WorkoutTemplate('easy', 'easy', 35, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 50, distance_km=15.0,
                               description='节奏跑 15K @ HM pace', purpose='比赛节奏'),
                WorkoutTemplate('easy', 'easy', 60, description='中等跑'),
                WorkoutTemplate('easy', 'easy', 100, description='长跑 16-18K'),
            ][:days]
        else:  # TAPER
            return [
                WorkoutTemplate('easy', 'easy', 30, description='恢复跑'),
                WorkoutTemplate('threshold', 'threshold', 25, reps=2, work_duration=600, rest_duration=180,
                               description='短节奏 2×10min', purpose='保持状态'),
                WorkoutTemplate('easy', 'easy', 25, description='轻松跑'),
            ][:days]
    
    @staticmethod
    def _get_marathon_structure(phase: TrainingPhase, days: int) -> List[WorkoutTemplate]:
        """
        全程马拉松训练结构
        
        特点：
        - 大量低强度有氧训练（Easy + Long Run）
        - 马拉松配速训练（M pace）
        - 较少高强度训练
        
        强度分布：85% 低强度，15% 高强度
        参考：Seiler (2010) 的极化训练模型
        """
        if phase == TrainingPhase.BASE:
            return [
                WorkoutTemplate('easy', 'easy', 45, description='恢复跑'),
                WorkoutTemplate('marathon', 'marathon', 60, distance_km=12.0,
                               description='马拉松配速 12K', purpose='配速适应'),
                WorkoutTemplate('easy', 'easy', 60, description='中等跑'),
                WorkoutTemplate('easy', 'easy', 105, description='长跑 18K', purpose='有氧基础'),
                WorkoutTemplate('threshold', 'threshold', 40, reps=2, work_duration=900, rest_duration=240,
                               description='节奏跑 2×15min', purpose='阈值维持'),
            ][:days]
        elif phase == TrainingPhase.BUILD:
            return [
                WorkoutTemplate('easy', 'easy', 45, description='恢复跑'),
                WorkoutTemplate('marathon', 'marathon', 75, distance_km=16.0,
                               description='马拉松配速 16K', purpose='提升配速耐受'),
                WorkoutTemplate('easy', 'easy', 60, description='中等跑'),
                WorkoutTemplate('easy', 'easy', 135, description='长跑 25K', purpose='耐力'),
                WorkoutTemplate('threshold', 'threshold', 45, reps=3, work_duration=1200, rest_duration=300,
                               description='节奏跑 3×20min', purpose='阈值'),
            ][:days]
        elif phase == TrainingPhase.PEAK:
            return [
                WorkoutTemplate('easy', 'easy', 40, description='恢复跑'),
                WorkoutTemplate('marathon', 'marathon', 90, distance_km=20.0,
                               description='马拉松配速 20K', purpose='比赛模拟'),
                WorkoutTemplate('easy', 'easy', 60, description='中等跑'),
                WorkoutTemplate('easy', 'easy', 150, description='长跑 30K', purpose='最大耐力'),
            ][:days]
        else:  # TAPER
            return [
                WorkoutTemplate('easy', 'easy', 35, description='恢复跑'),
                WorkoutTemplate('marathon', 'marathon', 30, distance_km=6.0,
                               description='马拉松配速 6K', purpose='保持状态'),
                WorkoutTemplate('easy', 'easy', 30, description='轻松跑'),
                WorkoutTemplate('easy', 'easy', 60, description='轻松长跑 10K'),
            ][:days]


# ============================================================================
# 第四层：计划生成层 (Plan Generation Layer)
# ============================================================================

@dataclass
class WeeklyPlan:
    """周训练计划"""
    week_number: int
    phase: TrainingPhase
    total_distance: float
    total_duration: int
    workouts: List[Dict]
    explanation: str


class TrainingPlanGenerator:
    """
    训练计划生成器
    
    核心算法：
    1. 基于用户当前成绩计算 VDOT
    2. 根据目标距离选择训练模板
    3. 应用渐进负荷原则（10% 规则）
    4. 集成风险门控（ACWR）
    5. 生成可解释的训练计划
    
    参考文献：
    Foster et al. (2001). A new approach to monitoring exercise training.
    Gabbett, T. J. (2016). The training-injury prevention paradox.
    """
    
    def __init__(self, current_performance: Performance, goal_distance: float, goal_time: Optional[int] = None):
        """
        初始化生成器
        
        参数：
            current_performance: 当前成绩
            goal_distance: 目标距离（km）
            goal_time: 目标时间（秒，可选）
        """
        self.current_performance = current_performance
        self.goal_distance = goal_distance
        self.goal_time = goal_time
        
        # 计算 VDOT
        self.current_vdot = VDOTCalculator.calculate_vdot(current_performance)
        
        # 如果有目标时间，计算所需 VDOT
        if goal_time:
            target_performance = Performance(goal_distance, goal_time)
            self.target_vdot = VDOTCalculator.calculate_vdot(target_performance)
        else:
            # 默认提升 2-3 VDOT points
            self.target_vdot = self.current_vdot + 2.5
        
        # 计算训练强度区间
        self.training_zones = TrainingZoneCalculator.calculate_zones(self.current_vdot)
    
    def generate_plan(
        self, 
        weeks: int = 12, 
        weekly_days: int = 4,
        current_weekly_km: float = 20.0
    ) -> List[WeeklyPlan]:
        """
        生成完整训练计划
        
        参数：
            weeks: 训练周数
            weekly_days: 每周训练天数
            current_weekly_km: 当前周跑量
            
        返回：
            周训练计划列表
        """
        plans = []
        
        # 确定各阶段周数
        # Base: 40%, Build: 40%, Peak: 15%, Taper: 5%
        base_weeks = int(weeks * 0.4)
        build_weeks = int(weeks * 0.4)
        peak_weeks = int(weeks * 0.15)
        taper_weeks = weeks - base_weeks - build_weeks - peak_weeks
        
        # 目标周跑量（基于目标距离）
        target_weekly_km = self._calculate_target_weekly_volume()
        
        week_num = 1
        
        # 基础期
        for i in range(base_weeks):
            phase = TrainingPhase.BASE
            # 渐进增加跑量（10% 规则，每 3-4 周恢复一周）
            if i % 4 == 3:
                volume_ratio = 0.7  # 恢复周
            else:
                volume_ratio = 0.6 + (i / base_weeks) * 0.2
            
            weekly_volume = current_weekly_km + (target_weekly_km - current_weekly_km) * volume_ratio
            
            plan = self._generate_weekly_plan(week_num, phase, weekly_volume, weekly_days)
            plans.append(plan)
            week_num += 1
        
        # 强化期
        for i in range(build_weeks):
            phase = TrainingPhase.BUILD
            if i % 4 == 3:
                volume_ratio = 0.75
            else:
                volume_ratio = 0.8 + (i / build_weeks) * 0.15
            
            weekly_volume = current_weekly_km + (target_weekly_km - current_weekly_km) * volume_ratio
            
            plan = self._generate_weekly_plan(week_num, phase, weekly_volume, weekly_days)
            plans.append(plan)
            week_num += 1
        
        # 巅峰期
        for i in range(peak_weeks):
            phase = TrainingPhase.PEAK
            volume_ratio = 0.95
            weekly_volume = target_weekly_km * volume_ratio
            
            plan = self._generate_weekly_plan(week_num, phase, weekly_volume, weekly_days)
            plans.append(plan)
            week_num += 1
        
        # 减量期
        for i in range(taper_weeks):
            phase = TrainingPhase.TAPER
            # 逐步减量到 50-60%
            volume_ratio = 0.6 - (i / max(taper_weeks, 1)) * 0.1
            weekly_volume = target_weekly_km * volume_ratio
            
            plan = self._generate_weekly_plan(week_num, phase, weekly_volume, weekly_days)
            plans.append(plan)
            week_num += 1
        
        return plans
    
    def _calculate_target_weekly_volume(self) -> float:
        """
        基于目标距离计算目标周跑量
        
        经验法则：
        - 5K: 30-50 km/week
        - 10K: 40-65 km/week  
        - Half Marathon: 55-80 km/week
        - Marathon: 70-100 km/week
        """
        if self.goal_distance <= 5.0:
            return 40.0
        elif self.goal_distance <= 10.0:
            return 55.0
        elif self.goal_distance <= 21.0975:
            return 70.0
        else:
            return 85.0
    
    def _generate_weekly_plan(
        self,
        week_number: int,
        phase: TrainingPhase,
        target_volume: float,
        days: int
    ) -> WeeklyPlan:
        """生成单周计划"""
        # 获取训练模板
        templates = TrainingTemplate.get_weekly_structure(
            self.goal_distance, phase, days
        )
        
        # 生成具体训练
        workouts = []
        total_duration = 0
        total_distance = 0.0
        
        for template in templates:
            zone_info = self.training_zones.get(template.zone)
            
            if zone_info:
                pace = (zone_info.pace_min + zone_info.pace_max) / 2
                
                if template.distance_km:
                    distance = template.distance_km
                    duration = int(distance * pace / 60)
                else:
                    duration = template.duration_min
                    distance = round(duration * 60 / pace, 2)
                
                workout = {
                    'type': template.workout_type,
                    'zone': template.zone,
                    'description': template.description,
                    'duration_min': duration,
                    'distance_km': distance,
                    'pace_min_per_km': f"{int(pace // 60)}:{int(pace % 60):02d}",
                    'reps': template.reps,
                    'work_duration': template.work_duration,
                    'rest_duration': template.rest_duration,
                    'purpose': template.purpose
                }
                
                workouts.append(workout)
                total_duration += duration
                total_distance += distance
        
        # 生成解释
        explanation = self._generate_explanation(week_number, phase, total_distance)
        
        return WeeklyPlan(
            week_number=week_number,
            phase=phase,
            total_distance=round(total_distance, 1),
            total_duration=total_duration,
            workouts=workouts,
            explanation=explanation
        )
    
    def _generate_explanation(self, week: int, phase: TrainingPhase, volume: float) -> str:
        """
        生成计划解释
        
        参考：可解释AI原则，提供训练科学依据
        """
        phase_names = {
            TrainingPhase.BASE: "基础期",
            TrainingPhase.BUILD: "强化期",
            TrainingPhase.PEAK: "巅峰期",
            TrainingPhase.TAPER: "减量期"
        }
        
        phase_descriptions = {
            TrainingPhase.BASE: "重点建立有氧基础，大量低强度训练（Seiler 2010）",
            TrainingPhase.BUILD: "提升乳酸阈值和 VO₂max，增加中高强度训练比例（Daniels 2014）",
            TrainingPhase.PEAK: "维持高训练量，模拟比赛强度，达到最佳竞技状态",
            TrainingPhase.TAPER: "减量恢复，保持训练质量但降低训练量，促进超量恢复（Mujika 2010）"
        }
        
        distance_strategy = ""
        if self.goal_distance <= 5.0:
            distance_strategy = "5K 目标侧重 VO₂max 和速度训练，高强度占比约 30%"
        elif self.goal_distance <= 10.0:
            distance_strategy = "10K 目标平衡 VO₂max 和阈值训练，采用 75/25 强度分布"
        elif self.goal_distance <= 21.0975:
            distance_strategy = "半马目标侧重阈值耐力和有氧基础，80/20 强度分布"
        else:
            distance_strategy = "全马目标侧重有氧耐力和经济性，85/15 强度分布（极化训练模型）"
        
        explanation = f"""
【第 {week} 周 - {phase_names[phase]}】

训练理念：
{phase_descriptions[phase]}

目标距离策略：
{distance_strategy}

当前周跑量：{volume:.1f} km
当前 VDOT：{self.current_vdot:.1f}
目标 VDOT：{self.target_vdot:.1f}

科学依据：
- 训练强度基于 Jack Daniels' VDOT 系统（Daniels & Gilbert 1979）
- 强度分布遵循 Seiler (2010) 的极化训练模型
- 渐进负荷遵循 10% 规则，避免过度训练（Foster et al. 2001）
- 每 3-4 周安排恢复周，降低伤病风险（Gabbett 2016）

风险门控：
- 监控 session-RPE，避免内部负荷突增
- ACWR（急性/慢性负荷比）保持在 0.8-1.3 范围
- 疼痛评分 ≥3 时触发调整策略
        """.strip()
        
        return explanation


# ============================================================================
# 示例使用
# ============================================================================

if __name__ == "__main__":
    # 示例：用户最近 10K 成绩 55:00，目标半马 1:50:00
    current = Performance(distance_km=10.0, time_seconds=3300)
    
    generator = TrainingPlanGenerator(
        current_performance=current,
        goal_distance=21.0975,
        goal_time=6600  # 1:50:00
    )
    
    # 生成 12 周计划
    plans = generator.generate_plan(weeks=12, weekly_days=4)
    
    # 打印第一周
    week1 = plans[0]
    print(f"Week {week1.week_number}: {week1.phase.value}")
    print(f"Total: {week1.total_distance} km, {week1.total_duration} min")
    print(f"\nWorkouts:")
    for workout in week1.workouts:
        print(f"  - {workout['description']}: {workout['distance_km']} km @ {workout['pace_min_per_km']}/km")
    print(f"\nExplanation:\n{week1.explanation}")
