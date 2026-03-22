# 🚀 VDOT System - 快速参考

## ⚡ 一分钟快速开始

```python
from coach.vdot_engine import Performance, TrainingPlanGenerator

# 1. 输入当前成绩（10K 55:00）
current = Performance(distance_km=10.0, time_seconds=3300)

# 2. 生成半马训练计划（目标 1:50:00）
generator = TrainingPlanGenerator(current, 21.0975, 6600)
plans = generator.generate_plan(weeks=12, weekly_days=4)

# 3. 查看第一周
print(plans[0].explanation)
```

---

## 📊 VDOT 速查表

| 5K时间 | 10K时间 | 半马时间 | 全马时间 | VDOT |
|--------|---------|---------|---------|------|
| 25:30 | 53:45 | 1:57:30 | 4:08:45 | 45 |
| 23:00 | 48:30 | 1:46:00 | 3:42:30 | 50 |
| 20:45 | 43:45 | 1:35:15 | 3:18:00 | 55 |
| 18:45 | 39:30 | 1:26:00 | 2:56:00 | 60 |
| 17:00 | 35:45 | 1:17:45 | 2:38:00 | 65 |
| 15:30 | 32:30 | 1:10:30 | 2:23:00 | 70 |

---

## 🎯 训练强度区间（VDOT 45）

| 区间 | 配速 | RPE | 用途 | 频率 |
|------|------|-----|------|------|
| **Easy** | 6:00-6:30/km | 3 | 有氧基础 | 70-85% |
| **Marathon** | 5:40-5:50/km | 6 | 配速耐受 | 5-10% |
| **Threshold** | 5:10-5:20/km | 7 | 乳酸阈值 | 10-15% |
| **Interval** | 4:50-5:00/km | 9 | VO₂max | 5-10% |
| **Repetition** | 4:30-4:40/km | 10 | 速度 | 0-5% |

---

## 📐 Riegel 公式快速计算

```
T2 = T1 × (D2/D1)^1.06

示例:
• 10K 55:00 → 5K   = 3300 × 0.477 = 1574s = 26:14
• 10K 55:00 → 半马 = 3300 × 2.198 = 7253s = 2:00:53
• 5K 25:00 → 10K   = 1500 × 2.097 = 3146s = 52:26
```

---

## 🏋️ 训练类型快速对照

| 目标距离 | 低强度% | 高强度% | 主要训练 |
|---------|---------|---------|---------|
| 5K | 70% | 30% | Interval, Repetition |
| 10K | 75% | 25% | Interval, Threshold |
| 半马 | 80% | 20% | Threshold, Long Run |
| 全马 | 85% | 15% | Easy, Marathon Pace |

---

## 🚨 风险门控阈值

| 指标 | 安全范围 | 警告阈值 | 触发行动 |
|------|---------|---------|---------|
| **ACWR** | 0.8-1.3 | > 1.5 | 减量 20% |
| **session-RPE** | 4-7 | > 7.5 (持续) | 降强度 15% |
| **Pain Score** | 0-2 | ≥ 3 | 休息 2-3天 |
| **完成率** | > 80% | < 70% | 重新评估目标 |

---

## 📁 文件速查

| 文件 | 用途 | 行数 |
|------|------|------|
| `coach/vdot_engine.py` | 核心算法 | 500+ |
| `coach/vdot_api.py` | API 接口 | 400+ |
| `database_schema_vdot.sql` | 数据库 | 300+ |
| `test_vdot_simple.py` | 测试脚本 | 100+ |
| `VDOT_SYSTEM_DESIGN.md` | 设计文档 | 800+ |
| `INTEGRATION_GUIDE.md` | 集成指南 | 500+ |

---

## 🔗 核心论文链接

1. **Daniels (1979)** - VDOT 系统  
   https://www.scienceopen.com/document?vid=37ee0369

2. **Seiler (2010)** - 80/20 法则  
   https://pubmed.ncbi.nlm.nih.gov/20861519/

3. **Foster (2001)** - session-RPE  
   https://pubmed.ncbi.nlm.nih.gov/11708692/

4. **Gabbett (2016)** - ACWR  
   https://pubmed.ncbi.nlm.nih.gov/26758673/

---

## 🔧 常用代码片段

### 计算 VDOT

```python
from coach.vdot_engine import Performance, VDOTCalculator

perf = Performance(10.0, 3300)
vdot = VDOTCalculator.calculate_vdot(perf)
print(f"VDOT: {vdot}")
```

### 预测成绩

```python
time_5k = VDOTCalculator.predict_race_time(vdot=45, distance_km=5.0)
print(f"5K: {time_5k // 60}:{time_5k % 60:02d}")
```

### 获取训练区间

```python
from coach.vdot_engine import TrainingZoneCalculator

zones = TrainingZoneCalculator.calculate_zones(vdot=45)
print(f"Easy: {zones['easy'].pace_min}-{zones['easy'].pace_max}s/km")
```

### 生成计划

```python
from coach.vdot_engine import TrainingPlanGenerator

gen = TrainingPlanGenerator(current, goal_distance, goal_time)
plans = gen.generate_plan(weeks=12, weekly_days=4)

for plan in plans:
    print(f"Week {plan.week_number}: {plan.total_distance}km")
```

---

## 📞 快速问题解答

### Q: 如何测试系统？
```bash
python test_vdot_simple.py
```

### Q: 如何集成到 Flask？
```python
from coach.vdot_api import vdot_api
app.register_blueprint(vdot_api)
```

### Q: 如何调用 API？
```bash
POST /api/vdot/generate_plan
```

### Q: 文档在哪里？
- 设计: `VDOT_SYSTEM_DESIGN.md`
- 集成: `INTEGRATION_GUIDE.md`
- 交付: `VDOT_DELIVERY_SUMMARY.md`

---

**更新**: 2026-02-06  
**版本**: v1.0  
**状态**: ✅ 已完成并测试
