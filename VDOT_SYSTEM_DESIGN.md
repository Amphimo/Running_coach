# 🏃 VDOT-based Training System - 设计文档

## 📋 目录

1. [系统概述](#系统概述)
2. [架构设计](#架构设计)
3. [算法详解](#算法详解)
4. [数据库设计](#数据库设计)
5. [API 接口](#api-接口)
6. [科学依据](#科学依据)
7. [使用示例](#使用示例)

---

## 系统概述

### 核心功能

实现"任意距离成绩 → 智能训练计划"的自动化生成系统，具备：

- ✅ **通用性**：支持 5K、10K、半马、全马四类目标
- ✅ **科学性**：基于 VDOT 系统和现代耐力训练理论
- ✅ **可解释性**：每个决策都有科学依据和论文引用
- ✅ **自适应性**：基于训练反馈动态调整计划
- ✅ **安全性**：集成负荷监控和伤病预防机制

### 设计目标

1. **算法可信**：基于高质量运动科学论文
2. **工程可用**：代码清晰，易于集成和扩展
3. **用户友好**：输出可解释，提供明确指导
4. **风险可控**：内置安全门控，避免过度训练

---

## 架构设计

### 五层架构

```
┌─────────────────────────────────────────────────────────┐
│                     第五层：解释层                        │
│  ┌──────────────────────────────────────────────────┐  │
│  │ • 生成自然语言解释                                │  │
│  │ • 引用科学文献                                    │  │
│  │ • 提供训练建议                                    │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
                           ↑
┌─────────────────────────────────────────────────────────┐
│                  第四层：计划生成层                       │
│  ┌──────────────────────────────────────────────────┐  │
│  │ • 渐进负荷规划                                    │  │
│  │ • 周期化安排（Base/Build/Peak/Taper）            │  │
│  │ • 风险门控（ACWR, pain, RPE）                    │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
                           ↑
┌─────────────────────────────────────────────────────────┐
│              第三层：训练结构模板层                       │
│  ┌──────────────────────────────────────────────────┐  │
│  │ • 5K 模板（高强度 30%）                          │  │
│  │ • 10K 模板（平衡 75/25）                         │  │
│  │ • 半马模板（阈值主导 80/20）                     │  │
│  │ • 全马模板（有氧为主 85/15）                     │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
                           ↑
┌─────────────────────────────────────────────────────────┐
│              第二层：强度区间计算层                       │
│  ┌──────────────────────────────────────────────────┐  │
│  │ VDOT → Training Zones                            │  │
│  │ • Easy (E)                                       │  │
│  │ • Marathon (M)                                   │  │
│  │ • Threshold (T)                                  │  │
│  │ • Interval (I)                                   │  │
│  │ • Repetition (R)                                 │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
                           ↑
┌─────────────────────────────────────────────────────────┐
│              第一层：成绩映射能力层                       │
│  ┌──────────────────────────────────────────────────┐  │
│  │ Performance → VDOT                               │  │
│  │ • Riegel 公式距离换算                            │  │
│  │ • VDOT 表查找与插值                              │  │
│  │ • Critical Speed 计算（可选）                    │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

### 模块关系

```python
Performance (距离 + 时间)
    ↓
VDOTCalculator.calculate_vdot()
    ↓
VDOT Score (45.2)
    ↓
TrainingZoneCalculator.calculate_zones()
    ↓
Training Zones (Easy/Threshold/Interval/...)
    ↓
TrainingTemplate.get_weekly_structure()
    ↓
Workout Templates (按距离和阶段)
    ↓
TrainingPlanGenerator.generate_plan()
    ↓
Weekly Plans + Explanations
```

---

## 算法详解

### 1. 成绩 → VDOT 转换

**算法：**
1. 如果输入距离不是标准距离，使用 Riegel 公式换算到 5K
2. 在 VDOT 查找表中进行线性插值
3. 返回估算的 VDOT 值

**Riegel 公式：**
```
T2 = T1 × (D2/D1)^1.06

其中：
- T1: 已知距离用时
- D1: 已知距离
- T2: 预测距离用时
- D2: 预测距离
- 1.06: 疲劳指数（反映长距离配速下降）
```

**参考文献：**
- **Riegel (1981)**: Athletic records and human endurance
- **Vickers & Vertosick (2016)**: 验证了 Riegel 公式的准确性，指出对半马/全马有约 ±5% 的系统偏差

**代码示例：**
```python
# 10K 55:00 → 推算 5K
distance = 10.0
time = 3300  # 55:00
predicted_5k = time * math.pow(5.0 / distance, 1.06)
# = 3300 × 0.477 = 1574 秒 = 26:14
```

---

### 2. VDOT → 训练强度区间

**理论基础：**

训练强度区间基于生理学指标划分：

| 区间 | 生理目标 | %HRmax | %VDOT | 配速参考 |
|------|---------|--------|-------|---------|
| **Easy (E)** | 有氧基础 | 65-79% | - | M pace + 60-90s/km |
| **Marathon (M)** | 配速耐受 | 80-90% | 88-92% | FM race pace |
| **Threshold (T)** | 乳酸阈值 | 88-92% | 83-88% | 10K-HM 之间 |
| **Interval (I)** | VO₂max | 95-100% | 95-100% | 5K pace ±10s/km |
| **Repetition (R)** | 速度/神经肌肉 | - | >100% | < 5K pace |

**参考文献：**
- **Daniels & Gilbert (1979)**: 建立了 VDOT 与训练配速的关系
- **Seiler (2010)**: 验证了 80/20 强度分布的有效性
- **Faude et al. (2009)**: 阈值训练的生理机制

**代码实现：**
```python
# 基于 VDOT 45 计算训练区间
zones = TrainingZoneCalculator.calculate_zones(vdot=45.0)

# Easy Zone
zones['easy'].pace_range  # 6:00-6:30/km
zones['easy'].purpose     # "建立有氧基础，促进恢复"

# Threshold Zone  
zones['threshold'].pace_range  # 5:10-5:20/km
zones['threshold'].purpose     # "提升乳酸清除能力"
```

---

### 3. 距离特定训练模板

**理论依据：**

不同距离比赛对生理系统的要求不同（Coyle 1999）：

| 距离 | 主要决定因素 | 训练侧重 | 强度分布 |
|------|-------------|---------|---------|
| **5K** | VO₂max (60%) + 速度 (25%) | 间歇跑、重复跑 | 70/30 |
| **10K** | VO₂max (40%) + 阈值 (40%) | 平衡高低强度 | 75/25 |
| **半马** | 阈值 (50%) + 有氧 (40%) | 节奏跑、长跑 | 80/20 |
| **全马** | 有氧 (60%) + 经济性 (30%) | 大量低强度 | 85/15 |

**训练结构示例（半马，强化期，4天/周）：**

```python
[
    {
        "day": 1,
        "type": "easy",
        "duration": 40min,
        "zone": "Easy",
        "purpose": "恢复跑"
    },
    {
        "day": 2,
        "type": "threshold",
        "duration": 60min,
        "structure": "3×25min @ Threshold pace, 4min rest",
        "purpose": "提升乳酸阈值耐力"
    },
    {
        "day": 3,
        "type": "easy",
        "duration": 50min,
        "purpose": "中等跑"
    },
    {
        "day": 4,
        "type": "long_run",
        "duration": 90min,
        "zone": "Easy",
        "distance": "18K",
        "purpose": "建立有氧耐力"
    }
]
```

**参考文献：**
- **Coyle (1999)**: Physiological determinants of endurance exercise performance
- **Seiler (2010)**: 80/20 强度分布在精英耐力运动员中的应用

---

### 4. 渐进负荷与周期化

**10% 规则（Johnston et al. 2003）：**
- 每周训练量增加不超过 10%
- 每 3-4 周安排恢复周（降至 70-75%）
- 避免突然大幅增量

**周期化模型：**

```
周数分配：
- Base（40%）：建立有氧基础
- Build（40%）：提升专项能力
- Peak（15%）：达到竞技巅峰
- Taper（5%）：减量恢复

跑量变化示例（12 周半马计划）：
Week 1-4 (Base):    30 → 35 → 40 → 32 km (恢复周)
Week 5-8 (Build):   42 → 47 → 52 → 40 km (恢复周)
Week 9-10 (Peak):   50 → 52 km
Week 11-12 (Taper): 35 → 25 km
```

**参考文献：**
- **Bompa & Haff (2009)**: Periodization: Theory and Methodology of Training
- **Mujika & Padilla (2003)**: Scientific bases for precompetition tapering strategies

---

### 5. 负荷监控与风险门控

**ACWR（急性/慢性负荷比）：**

```
ACWR = 急性负荷（近 1 周）/ 慢性负荷（近 4 周平均）

风险评估：
- ACWR < 0.8: 训练不足
- ACWR 0.8-1.3: 安全范围（最佳）
- ACWR 1.3-1.5: 风险升高
- ACWR > 1.5: 高风险（伤病概率增加 2-4 倍）
```

**session-RPE 内部负荷（Foster 2001）：**

```
内部负荷 = session-RPE × 训练时长（分钟）

示例：
- 60 分钟轻松跑，RPE=4 → 负荷 = 240
- 45 分钟间歇跑，RPE=8 → 负荷 = 360

周负荷 = Σ(每次训练的内部负荷)
```

**风险门控规则：**

```python
# 规则 1: ACWR 过高
if acwr > 1.5:
    → 触发：reduce_volume
    → 行动：下周训练量 -20%
    → 依据：Gabbett (2016)

# 规则 2: 疼痛评分高
if pain_score >= 3:
    → 触发：add_rest
    → 行动：休息 2-3 天
    → 依据：Injury prevention best practice

# 规则 3: session-RPE 持续过高
if avg_rpe > 7.5 for 2+ weeks:
    → 触发：reduce_intensity
    → 行动：降低质量课强度
    → 依据：Foster (2001)

# 规则 4: 完成率低
if completion_rate < 0.7:
    → 触发：modify_plan
    → 行动：目标过于激进，调整计划
    → 依据：可行性原则
```

**参考文献：**
- **Foster et al. (2001)**: A new approach to monitoring exercise training
- **Gabbett (2016)**: The training-injury prevention paradox: should athletes be training smarter and harder?

---

## 数据库设计

### 核心表结构

#### 1. user_performances（用户历史成绩）

```sql
CREATE TABLE user_performances (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    distance_km REAL NOT NULL,        -- 5.0, 10.0, 21.0975, 42.195
    time_seconds INTEGER NOT NULL,    -- 用时（秒）
    performance_date TEXT NOT NULL,   -- 成绩日期
    vdot_score REAL,                  -- 计算得出的 VDOT
    reliability REAL DEFAULT 1.0,     -- 可信度权重
    source TEXT,                      -- race/training/test
    notes TEXT,
    created_at TEXT NOT NULL
);
```

**设计理由：**
- 存储原始成绩数据，避免信息丢失
- `reliability` 字段：比赛成绩 1.0，训练测试 0.8，估算 0.5
- `vdot_score` 冗余存储：避免重复计算

#### 2. vdot_plans（VDOT 训练计划）

```sql
CREATE TABLE vdot_plans (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    plan_id TEXT NOT NULL,
    goal_distance_km REAL NOT NULL,
    goal_time_seconds INTEGER,
    current_vdot REAL NOT NULL,       -- 起始能力
    target_vdot REAL NOT NULL,        -- 目标能力
    start_date TEXT NOT NULL,
    weeks INTEGER NOT NULL,
    plan_json TEXT NOT NULL,          -- 完整计划
    explanation_json TEXT NOT NULL,   -- 每周解释
    scientific_basis TEXT,            -- 引用文献
    created_at TEXT NOT NULL
);
```

**设计理由：**
- 存储完整计划和解释，支持可追溯性
- `scientific_basis` 字段：记录引用的论文，提升可信度
- JSON 存储：灵活应对计划结构变化

#### 3. vdot_workout_logs（训练执行记录）

```sql
CREATE TABLE vdot_workout_logs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    workout_id TEXT NOT NULL,
    workout_date TEXT NOT NULL,
    
    -- 计划 vs 实际（分离存储）
    planned_distance_km REAL,
    actual_distance_km REAL,
    planned_duration_min INTEGER,
    actual_duration_min INTEGER,
    
    -- 主观反馈
    session_rpe INTEGER,              -- Foster 2001
    pain_score INTEGER,               -- 0-10
    fatigue_level INTEGER,
    
    -- 计算字段
    internal_load INTEGER,            -- RPE × duration
    
    completion_status TEXT,
    created_at TEXT NOT NULL
);
```

**设计理由：**
- 分离 planned 和 actual：便于对比分析
- `internal_load` 冗余计算：提高查询性能
- 支持 session-RPE 监控（Foster 2001）

#### 4. load_monitoring（负荷监控）

```sql
CREATE TABLE load_monitoring (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    week_start_date TEXT NOT NULL,
    
    acute_load_km REAL,               -- 急性负荷（1周）
    chronic_load_km REAL,             -- 慢性负荷（4周均值）
    acwr_distance REAL,               -- ACWR
    acwr_internal REAL,               -- 基于 RPE 的 ACWR
    
    risk_level TEXT,                  -- low/moderate/high
    risk_explanation TEXT,
    
    workouts_completed INTEGER,
    completion_rate REAL,
    avg_session_rpe REAL,
    pain_incidents INTEGER,
    
    created_at TEXT NOT NULL
);
```

**设计理由：**
- 每周自动计算 ACWR
- `risk_level` 字段：用于快速筛选高风险用户
- 同时监控距离负荷和内部负荷（更全面）

---

## API 接口

### API 设计原则

1. **RESTful 风格**：清晰的资源命名
2. **可解释响应**：每个结果都附带解释和依据
3. **错误友好**：详细的错误信息
4. **版本化**：`/api/vdot/v1/...`（未来扩展）

### 核心 API

#### 1. POST /api/vdot/performance - 提交成绩

**用途**：提交历史成绩，计算 VDOT

**请求体：**
```json
{
    "distance_km": 10.0,
    "hours": 0,
    "minutes": 55,
    "seconds": 0,
    "performance_date": "2026-01-15",
    "source": "race"
}
```

**响应体：**
```json
{
    "ok": true,
    "vdot": 45.2,
    "predicted_times": {
        "5k": "25:30",
        "10k": "53:45",
        "half_marathon": "1:57:30",
        "marathon": "4:08:45"
    },
    "explanation": "基于你的 10K 成绩 55:00，VDOT 45.2..."
}
```

#### 2. POST /api/vdot/generate_plan - 生成训练计划

**用途**：基于当前能力和目标生成详细训练计划

**请求体：**
```json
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
    "weekly_days": 4
}
```

**响应体：**
```json
{
    "ok": true,
    "plan_id": "abc123",
    "current_vdot": 45.2,
    "target_vdot": 47.8,
    "weekly_plans": [
        {
            "week": 1,
            "phase": "base",
            "volume_km": 32.5,
            "workouts": [...],
            "explanation": "【第 1 周 - 基础期】...",
            "scientific_rationale": ["Seiler 2010", "Daniels 1979"]
        }
    ],
    "overall_explanation": "完整的计划解释...",
    "feasibility_assessment": {
        "feasible": true,
        "confidence": 0.85,
        "warnings": []
    }
}
```

#### 3. POST /api/vdot/workout_feedback - 提交训练反馈

**用途**：记录训练执行情况，触发自适应调整

**请求体：**
```json
{
    "workout_id": "2026-02-06_easy_1",
    "workout_date": "2026-02-06",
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
```

**响应体：**
```json
{
    "ok": true,
    "internal_load": 288,
    "load_analysis": {
        "acwr": 1.10,
        "risk_level": "moderate"
    },
    "adjustment_needed": false,
    "insights": ["本周完成率良好"]
}
```

#### 4. GET /api/vdot/zones?vdot=45 - 获取训练区间

**用途**：查询当前训练强度区间

**响应体：**
```json
{
    "ok": true,
    "vdot": 45.0,
    "zones": {
        "easy": {
            "pace_range": "6:00-6:30/km",
            "rpe": 3,
            "purpose": "建立有氧基础"
        },
        "threshold": {
            "pace_range": "5:10-5:20/km",
            "rpe": 7,
            "purpose": "提升乳酸阈值"
        }
    }
}
```

---

## 科学依据

### 核心论文列表

#### 1. VDOT 系统与成绩映射

**Daniels, J., & Gilbert, J. (1979).**  
*Oxygen Power: Performance Tables for Distance Runners.*  
建立了 VDOT 与跑步成绩、训练配速的关系。

**Scudamore et al. (2018).**  
*Predictive Validity of VO2max Equations in Collegiate Distance Runners.*  
IJSPP, 12(8), 1010-1016.  
验证了使用成绩推算 VO₂max/VDOT 的准确性。

#### 2. 距离等效与成绩预测

**Riegel, P. S. (1981).**  
*Athletic records and human endurance.*  
American Scientist, 69(3), 285-290.  
提出了 T2 = T1 × (D2/D1)^1.06 公式。

**Vickers, A. J., & Vertosick, E. A. (2016).**  
*An empirical study of race times in recreational endurance runners.*  
BMC Sports Sci Med Rehabil, 8, 26.  
验证了 Riegel 公式的准确性和局限性。

#### 3. 训练强度分布

**Seiler, S. (2010).**  
*What is best practice for training intensity and duration distribution.*  
IJSPP, 5(3), 276-291.  
提出了 80/20 法则（极化训练模型）。

**Stöggl, T., & Sperlich, B. (2014).**  
*Polarized training has greater impact on key endurance variables.*  
Front Physiol, 5, 33.  
验证了极化训练相比均匀训练的优势。

#### 4. 阈值训练

**Faude, O., et al. (2009).**  
*Lactate threshold concepts.*  
Sports Med, 39(6), 469-490.  
综述了乳酸阈值的生理机制和训练方法。

#### 5. 负荷监控

**Foster, C., et al. (2001).**  
*A new approach to monitoring exercise training.*  
J Sports Sci, 19(11), 781-790.  
提出了 session-RPE 作为训练负荷监控工具。

**Gabbett, T. J. (2016).**  
*The training-injury prevention paradox.*  
Br J Sports Med, 50(5), 273-280.  
证明 ACWR > 1.5 时伤病风险显著增加。

#### 6. 周期化与减量

**Mujika, I., & Padilla, S. (2003).**  
*Scientific bases for precompetition tapering strategies.*  
Med Sci Sports Exerc, 35(7), 1182-1187.  
减量期设计的科学依据。

---

## 使用示例

### 示例 1: 从 10K 55:00 到半马 1:50:00

```python
from coach.vdot_engine import Performance, TrainingPlanGenerator

# 当前成绩
current = Performance(distance_km=10.0, time_seconds=3300)

# 生成半马训练计划
generator = TrainingPlanGenerator(
    current_performance=current,
    goal_distance=21.0975,
    goal_time=6600  # 1:50:00
)

# 生成 12 周计划
plans = generator.generate_plan(weeks=12, weekly_days=4)

# 第 1 周
week1 = plans[0]
print(f"Week {week1.week_number}: {week1.phase.value}")
print(f"Volume: {week1.total_distance} km")
print(f"\nWorkouts:")
for w in week1.workouts:
    print(f"  {w['description']}: {w['distance_km']}km @ {w['pace_min_per_km']}/km")

print(f"\n解释:\n{week1.explanation}")
```

**输出：**
```
Week 1: base
Volume: 32.5 km

Workouts:
  恢复跑: 6.5km @ 6:10/km
  节奏跑 2×20min: 8.0km @ 5:15/km
  轻松跑: 8.0km @ 6:20/km
  长跑 18K: 10.0km @ 6:15/km

解释:
【第 1 周 - 基础期】

训练理念：
重点建立有氧基础，大量低强度训练（Seiler 2010）

目标距离策略：
半马目标侧重阈值耐力和有氧基础，80/20 强度分布

当前周跑量：32.5 km
当前 VDOT：45.2
目标 VDOT：47.8

科学依据：
- 训练强度基于 Jack Daniels' VDOT 系统（Daniels & Gilbert 1979）
- 强度分布遵循 Seiler (2010) 的极化训练模型
- 渐进负荷遵循 10% 规则，避免过度训练（Foster et al. 2001）
- 每 3-4 周安排恢复周，降低伤病风险（Gabbett 2016）
```

### 示例 2: 计算 VDOT 和预测成绩

```python
from coach.vdot_engine import Performance, VDOTCalculator

# 提交 10K 成绩
perf = Performance(distance_km=10.0, time_seconds=3300)
vdot = VDOTCalculator.calculate_vdot(perf)

print(f"VDOT: {vdot}")  # 45.2

# 预测其他距离
time_5k = VDOTCalculator.predict_race_time(vdot, 5.0)
time_hm = VDOTCalculator.predict_race_time(vdot, 21.0975)
time_fm = VDOTCalculator.predict_race_time(vdot, 42.195)

print(f"预测 5K: {time_5k // 60}:{time_5k % 60:02d}")      # 25:30
print(f"预测半马: {time_hm // 3600}:{(time_hm % 3600) // 60:02d}")  # 1:57
print(f"预测全马: {time_fm // 3600}:{(time_fm % 3600) // 60:02d}")  # 4:08
```

### 示例 3: 获取训练强度区间

```python
from coach.vdot_engine import TrainingZoneCalculator

# 基于 VDOT 45 计算区间
zones = TrainingZoneCalculator.calculate_zones(vdot=45.0)

for zone_name, zone in zones.items():
    pace_min = f"{zone.pace_min // 60}:{zone.pace_min % 60:02d}"
    pace_max = f"{zone.pace_max // 60}:{zone.pace_max % 60:02d}"
    print(f"{zone.name}: {pace_min}-{pace_max}/km (RPE {zone.rpe})")
    print(f"  目的: {zone.purpose}\n")
```

**输出：**
```
Easy: 6:00-6:30/km (RPE 3)
  目的: 建立有氧基础，促进恢复

Marathon: 5:40-5:50/km (RPE 6)
  目的: 提升目标马拉松配速下的代谢效率

Threshold: 5:10-5:20/km (RPE 7)
  目的: 提升乳酸清除能力，延缓疲劳

Interval: 4:50-5:00/km (RPE 9)
  目的: 提升最大摄氧量和心血管系统能力

Repetition: 4:30-4:40/km (RPE 10)
  目的: 提升速度、跑步经济性和神经肌肉协调
```

---

## 集成到现有系统

### Step 1: 添加数据库表

```python
# 在 db.py 中添加
def run_migrations():
    # ... 现有迁移 ...
    
    if current < 3:
        # 执行 database_schema_vdot.sql
        with open('database_schema_vdot.sql', 'r') as f:
            sql_script = f.read()
            conn.executescript(sql_script)
        
        cursor.execute("INSERT OR REPLACE INTO schema_version (version) VALUES (3)")
```

### Step 2: 注册 Blueprint

```python
# 在 app.py 中添加
from coach.vdot_api import vdot_api

app.register_blueprint(vdot_api)
```

### Step 3: 修改表单处理

```python
# 在 app.py 的 index() 函数中
if request.method == "POST":
    # ... 解析表单 ...
    
    # 使用新的 VDOT 引擎
    if request.form.get("use_vdot_engine") == "on":
        from coach.vdot_engine import Performance, TrainingPlanGenerator
        
        # 构建当前成绩
        current_perf = Performance(
            distance_km=float(request.form.get("current_run_distance")),
            time_seconds=total_seconds
        )
        
        # 生成计划
        generator = TrainingPlanGenerator(
            current_performance=current_perf,
            goal_distance=goal_distance,
            goal_time=goal_time
        )
        
        vdot_plans = generator.generate_plan(
            weeks=deadline_weeks,
            weekly_days=weekly_days
        )
        
        # 保存计划...
```

---

## 性能与扩展

### 性能优化

1. **VDOT 表缓存**：预加载到内存
2. **批量计算**：一次请求计算多周
3. **数据库索引**：优化查询性能

### 未来扩展

1. **Critical Speed 模型**
   - 如果用户有 ≥2 条可靠成绩，计算 CS 和 D'
   - 更精确的疲劳预测

2. **个性化系数**
   - 学习用户的恢复能力
   - 调整 Riegel 指数（1.06 → 个性化值）

3. **机器学习增强**
   - 基于历史数据预测最优训练量
   - 个性化风险阈值

4. **实时设备集成**
   - Garmin/Polar API 同步
   - 自动导入训练数据

---

## 总结

### 系统优势

1. **科学严谨**：基于 8+ 篇高质量论文
2. **工程完善**：模块化设计，易于维护
3. **用户友好**：可解释输出，明确指导
4. **安全第一**：多层风险门控

### 关键创新

1. **通用化**：一套系统适配 5K-全马
2. **可解释**：每个决策都有科学依据
3. **自适应**：基于反馈动态调整
4. **风险控制**：ACWR + RPE + Pain 三维监控

---

**文档版本**：v1.0  
**最后更新**：2026-02-06  
**作者**：AI Training System

**引用本文档：**
```
AI Training System. (2026). VDOT-based Training System Design Document.
Internal Technical Documentation, v1.0.
```
