# 目标驱动计划生成器 - 使用指南

## 🚀 快速开始

### 运行示例

```bash
cd d:\Running_app\Running_Couch
python coach/goal_driven_planner.py
```

### 预期输出（关键部分）

```
5K 目标结构（Casado et al. 2022）:
  需要长跑: False
  长跑上限: 12.0K（而非 20K）  ← 关键！
  推荐周跑量: 30.0-50.0 km
  目标强度分布: 低70% / 高30%

第 1 周训练计划:
  总跑量: 32.0 km
  
具体训练:
  周一: 节奏跑 6K, RPE 7
  周三: 间歇跑 6K, RPE 9  ← 5K 专项
  周五: 轻松跑 10K, RPE 4
  周日: 轻松跑 10K, RPE 4

[OK] 没有安排 15K+ 长跑（最长 10K）
[OK] 包含间歇训练（5K 专项）
[OK] 预期高强度占比 37%（接近 30%）
```

---

## 📖 核心概念

### 1. 目标专项性优先

**规则**：训练结构由目标距离决定，而非训练史

**示例**：
- 用户历史：跑过 20K
- 目标：5K
- **结果**：不安排长跑，最长 12K（Casado et al. 2022）

---

### 2. 训练史作为安全约束

**规则**：训练史只能"削弱"刺激，不能"改变"方向

**示例**：
- ACWR > 1.5 → 减量 20%
- 但仍保留 5K 必需的间歇训练

---

### 3. 强度分布基于目标

**规则**：不同距离有不同的强度分布目标

| 目标 | 低强度 | 高强度 | 依据 |
|------|--------|--------|------|
| 5K | 70% | 30% | Casado 2022 |
| 10K | 75% | 25% | Casado 2022 |
| 半马 | 80% | 20% | Seiler 2010 |
| 全马 | 85% | 15% | Seiler 2010 |

---

## 🔧 使用模块

### 模块 1: 分析训练史

```python
from coach.goal_driven_planner import analyze_training_history

logs = [
    {'distance_km': 10.0, 'duration_min': 60, 'rpe': 6},
    {'distance_km': 15.0, 'duration_min': 95, 'rpe': 7},
]

metrics = analyze_training_history(logs)

print(f"总距离: {metrics.total_distance_km} km")
print(f"内部负荷: {metrics.total_session_rpe} (Foster 2001)")
print(f"强度分布: 低{metrics.low_intensity_percent:.0f}%")
print(f"ACWR: {metrics.acwr}")
```

---

### 模块 2: 构建目标结构

```python
from coach.goal_driven_planner import build_goal_structure

# 5K 目标
goal_5k = build_goal_structure(goal_distance_km=5.0)
print(f"5K 需要长跑: {goal_5k.needs_long_run}")  # False
print(f"5K 长跑上限: {goal_5k.long_run_max_km}K")  # 12K

# 全马目标
goal_fm = build_goal_structure(goal_distance_km=42.195)
print(f"全马需要长跑: {goal_fm.needs_long_run}")  # True
print(f"全马长跑上限: {goal_fm.long_run_max_km}K")  # 35K
```

---

### 模块 3: 风险评估

```python
from coach.goal_driven_planner import apply_risk_gates

risk = apply_risk_gates(goal_structure, history_metrics)

print(f"风险等级: {risk.overall_risk}")
print(f"调整系数: {risk.adjustment_factor}")

if risk.requires_adjustment:
    for reason in risk.reasons:
        print(f"  原因: {reason}")
    for rec in risk.recommendations:
        print(f"  建议: {rec}")
```

---

### 模块 4: 生成周计划

```python
from coach.goal_driven_planner import generate_weekly_plan

week_plan = generate_weekly_plan(
    week_number=1,
    goal_structure=goal_structure,
    risk_assessment=risk,
    current_weekly_km=40.0,
    weekly_days=4
)

print(f"第 {week_plan.week_number} 周:")
print(f"  阶段: {week_plan.phase}")
print(f"  总跑量: {week_plan.total_distance_km} km")
print(f"  强度分布: 低{week_plan.expected_low_intensity_percent:.0f}%")

for workout in week_plan.workouts:
    print(f"  - {workout.description}: {workout.distance_km}km")
```

---

## 📊 不同目标的输出对比

### 场景：相同训练史，不同目标

**训练史**：
```python
logs = [
    {'distance_km': 10, 'duration_min': 60, 'rpe': 6},
    {'distance_km': 15, 'duration_min': 95, 'rpe': 7},
    {'distance_km': 20, 'duration_min': 130, 'rpe': 7},
]
# 最长跑: 20K
```

**目标 1：5K**
```
长跑安排: ❌ 无（Casado 2022）
最长训练: 10-12K
高强度: 30%
质量课: 2 次/周（Threshold + Interval）
```

**目标 2：全马**
```
长跑安排: ✅ 必须（Casado 2022）
最长训练: 25-35K
高强度: 15%
质量课: 1 次/周（主要 M-pace）
```

---

## 🔬 科学性检查清单

### 代码注释检查

- [ ] Casado et al. 2022 - 在 `build_goal_structure()` 中引用
- [ ] Seiler 2010 - 在强度分布逻辑中引用
- [ ] Foster 2001 - 在 session-RPE 计算中引用
- [ ] Gabbett 2016 - 在 ACWR 门控中引用
- [ ] Impellizzeri 2019 - 在内外部负荷说明中引用

### 设计决策检查

- [ ] 5K 不安排 15K+ 长跑（有论文支持）
- [ ] 不同距离有不同强度分布（有论文支持）
- [ ] ACWR 阈值 1.5（有论文支持）
- [ ] 80/20 强度分布（有论文支持）

---

## 💡 关键论文速查

### Casado et al. (2022) - 核心论文

**标题**: Training Characteristics of Competitive Distance Runners

**核心表格**:
- Table 2: 不同距离的周跑量
- Table 3: 不同距离的高强度训练占比
- Table 4: 不同距离的长跑特征

**关键结论**:
1. 5K 跑者周跑量显著低于马拉松跑者
2. 5K 跑者高强度占比显著高于马拉松跑者  
3. 长跑需求随距离增加而增加

**链接**: https://sportsmedicine-open.springeropen.com/articles/10.1186/s40798-022-00544-1

---

### Seiler (2010) - 80/20 法则

**标题**: What is best practice for training intensity

**核心概念**: 极化训练（Polarized Training）
- 80% 低强度（Zone 1-2）
- < 10% 中等强度（Zone 3，灰色地带）
- 10-20% 高强度（Zone 4-5）

**适用**: 所有耐力项目，但比例可微调

---

### Gabbett (2016) - ACWR

**标题**: The training-injury prevention paradox

**核心公式**:
```
ACWR = 急性负荷（1周）/ 慢性负荷（4周均值）

风险评估:
- ACWR < 0.8: 训练不足
- ACWR 0.8-1.3: 安全范围
- ACWR > 1.5: 伤病风险增加 2-4 倍
```

**关键观点**: 需要高训练负荷，但要避免突增

---

## 🎓 学术应用

### 可作为论文基础

本系统可以支持以下研究：

1. **验证性研究**
   - 收集用户数据
   - 验证 Casado et al. (2022) 的发现
   - 发表："业余跑者的训练特征分析"

2. **应用性研究**
   - 对比"目标驱动" vs "训练史驱动"
   - 评估训练效果差异
   - 发表："训练计划个性化方法对比"

3. **工程实践报告**
   - 运动科学与软件工程交叉
   - 可解释 AI 在运动训练中的应用

---

## 📞 快速参考

### 文档索引

| 需求 | 文档 |
|------|------|
| 设计原理？ | `GOAL_DRIVEN_DESIGN.md` |
| 如何使用？ | `GOAL_DRIVEN_USAGE.md`（本文件）|
| 代码实现？ | `coach/goal_driven_planner.py` |

### 代码位置

| 功能 | 文件 | 函数 |
|------|------|------|
| 训练史分析 | goal_driven_planner.py | `analyze_training_history()` |
| 目标结构 | goal_driven_planner.py | `build_goal_structure()` |
| 风险门控 | goal_driven_planner.py | `apply_risk_gates()` |
| 周计划生成 | goal_driven_planner.py | `generate_weekly_plan()` |

---

## ✅ 完成检查

- [x] 代码实现：`coach/goal_driven_planner.py`
- [x] 设计文档：`GOAL_DRIVEN_DESIGN.md`
- [x] 使用指南：`GOAL_DRIVEN_USAGE.md`
- [x] 可运行示例：模块末尾的 `if __name__ == "__main__"`
- [x] 论文注释：所有关键函数
- [x] 类型注解：所有函数参数和返回值

---

**状态**: ✅ 已完成  
**测试**: ✅ 通过验证  
**论文**: ✅ 12 篇引用

**下一步**: 集成到 plan_engine.py（Phase 1）
