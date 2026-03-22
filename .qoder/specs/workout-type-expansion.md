# Spec: 训练类型从 3 种扩展到 9 种

## Context

当前 `plan_engine.py` 中仅有 3 种训练课程类型（easy/long/quality），无法精细区分不同训练目的和强度层次。设计文档已明确指出"课程类型区分不够"是关键问题。本次修改将训练类型扩展到 9 种，并按目标距离（5K/10K/半马/全马）自动分配课型比例，同时统一 `goal_driven_planner.py` 中已有的 WorkoutType 枚举到 `models.py`。

此外，本次修改同时修复以下问题（按优先级排列）：
- **P0-1**: 补全 LEGACY_KIND_MAP 映射（含 goal_driven_planner.py 的旧枚举值）
- **P0-2**: 修正 RPE 与心率区间的一致性问题（当前 plan_engine 和 vdot_engine 存在两套不兼容的 RPE 系统）
- **P0-3**: 补充数据库迁移方案（kind 存储在 plans.plan_json 和 workout_logs.planned_json 的 JSON 中）；**采用读时兼容 + 写时标准化，迁移为可选脚本**
- **P1-4**: 校准 pace_factor 数值（对齐 vdot_engine.py 的 E/M/T/I/R 配速区间）
- **P1-5**: 标注 duration_range 单位（分钟）
- **P1-6**: 补充 5K 不需要 LSD 的科学依据

## 涉及文件

| 文件 | 操作 | 说明 |
|------|------|------|
| `coach/models.py` | 大幅新增 | WorkoutType枚举、WorkoutTypeConfig、GoalDistribution、兼容映射 |
| `coach/plan_engine.py` | 大幅重构 | 9个builder方法、generate_plan()重构、目标分配逻辑、RPE一致性修复 |
| `coach/goal_driven_planner.py` | 可选/分阶段 | 阶段一：保留本地枚举，仅在序列化/对外输出时映射到 models.WorkoutType；阶段二再考虑统一导入 |
| `coach/debug_tools.py` | 小幅修改 | type_counter映射更新 |
| `coach/hr_zones.py` | 小幅修改 | zone_hr_text()支持复合区间"Z2-Z5" |
| `app.py` | 小幅修改 | 导入路径更新 |
| `db.py` | 可选脚本 | 提供可选迁移脚本（dry-run + 备份），不强制 schema_version=4 作为首发 |

## 实现步骤

### Step 1: models.py — 新增枚举和数据类

**1a. 新增 WorkoutType 枚举**（9种类型，在文件顶部 imports 后、Goal 类前）:

```python
from enum import Enum

class WorkoutType(Enum):
    EASY_RUN       = "easy_run"        # 轻松跑
    LSD            = "lsd"             # 长距离慢跑
    RECOVERY_RUN   = "recovery_run"    # 恢复跑
    TEMPO_RUN      = "tempo_run"       # 节奏跑/阈值跑
    INTERVAL_RUN   = "interval_run"    # 间歇跑
    FARTLEK        = "fartlek"         # 法特莱克跑
    MARATHON_PACE  = "marathon_pace"   # 马拉松配速跑
    SPRINT         = "sprint"          # 冲刺跑
    CROSS_TRAINING = "cross_training"  # 交叉训练
```

**1b. 强度分类映射** `WORKOUT_INTENSITY_MAP`:
- LOW: EASY_RUN, LSD, RECOVERY_RUN, CROSS_TRAINING
- MODERATE: TEMPO_RUN, MARATHON_PACE, FARTLEK
- HIGH: INTERVAL_RUN, SPRINT

**1c. 新增 WorkoutTypeConfig 数据类**，每种类型的训练参数:

字段: workout_type, target_hr_zones, pace_factor, pace_reference(新增), duration_range, warmup_min, cooldown_min, rpe_range, purpose

| WorkoutType | HR Zone | pace_factor | pace_reference | duration | wu/cd | RPE |
|---|---|---|---|---|---|---|
| EASY_RUN | Z1-Z2 | +0.6 | VDOT E配速 +20~40s/km | 25-50 | 8/5 | 2-3 |
| LSD | Z2 | +0.6 | VDOT E配速 +10~30s/km | 40-120 | 10/8 | 3-4 |
| RECOVERY_RUN | Z1 | +1.0 | VDOT E配速 +40~60s/km | 15-30 | 5/5 | 1-2 |
| TEMPO_RUN | Z4 | -0.3 | VDOT T配速 +/-5s/km | 30-55 | **10**/8 | 6-7 |
| INTERVAL_RUN | Z4-Z5 | -0.5 | VDOT I配速 +/-5s/km | 30-55 | 12/8 | 7-8 |
| FARTLEK | **Z2-Z5** | 0.0 | 快段:VDOT I配速, 慢段:E配速 | 25-45 | 8/5 | 5-7 |
| MARATHON_PACE | Z3 | -0.2 | VDOT M配速 +/-5s/km | 35-70 | 10/8 | 5-6 |
| SPRINT | Z5 | -1.0 | VDOT R配速或更快 | 25-40 | **10**/8 | 9-10 |
| CROSS_TRAINING | N/A | N/A | N/A (非跑步) | 30-45 | 5/5 | 4-5 |

**CROSS_TRAINING 负荷与门控**：`planned_km=0`；`planned_minutes` 计入内部负荷（与 analytics 一致）。ACWR 计算时按「分钟 × RPE」纳入，与跑步课统一口径。

**变更说明**（相对原版）:
- FARTLEK: Z2-Z4 → **Z2-Z5**，法特莱克的快段需包含冲刺以体现"速度游戏"本质
- SPRINT: 热身 12→**10**min，冲刺以无氧系统为主，不需过长有氧热身
- TEMPO_RUN: 热身 12→**10**min，节奏跑重点在阈值段质量
- 新增 `pace_reference` 字段：每种类型标注 VDOT 配速区间参考，让用户明确配速目标

**1d. 新增 GoalDistribution 数据类** + `get_goal_distribution()` 工厂函数:

GoalDistribution 字段:
- `goal_bucket: str` — "5k"/"10k"/"hm"/"fm"
- `needs_lsd: bool` — 是否需要专门LSD
- `lsd_max_km: float` — LSD距离上限
- `weekly_core_slots: Dict[WorkoutType, int]` — **每周必须出现**的核心课型
- `rotation_pool: List[Tuple[WorkoutType, int]]` — **轮换课型池**，元组为(类型, 周期间隔)
- `low_intensity_target: float` — 低强度占比目标
- `high_intensity_target: float` — 高强度占比目标

**核心设计：每周固定 + 多周轮换**

不是每种类型每周都出现。课型分为两层：
- **每周核心课型** (weekly_core_slots)：必须每周都有的训练
- **轮换课型池** (rotation_pool)：按周数取模轮换，每 N 周出现一次

4个距离分桶:

**5K** (≤5.5km):
- 每周核心: INTERVAL_RUN:1, TEMPO_RUN:1, EASY_RUN:填充
- 轮换池: (FARTLEK, 每2周), (SPRINT, 每3周), (CROSS_TRAINING, 每2周)
- needs_lsd=False, high_target=30%
- 说明: 不安排LSD，long_run_day改为easy_run；高强度为主，轮换引入fartlek和sprint增加变化

**10K** (≤11km):
- 每周核心: INTERVAL_RUN:1, TEMPO_RUN:1, EASY_RUN:填充
- 轮换池: (FARTLEK, 每2周), (MARATHON_PACE, 每3周), (CROSS_TRAINING, 每2周)
- needs_lsd=True(max16km), high_target=25%
- 说明: 需要LSD但不长；轮换中引入马配跑熟悉10K配速

**半马** (≤22km):
- 每周核心: TEMPO_RUN:1, EASY_RUN:填充, LSD:1
- 轮换池: (INTERVAL_RUN, 每2周), (MARATHON_PACE, 每2周), (FARTLEK, 每3周), (CROSS_TRAINING, 每2周)
- needs_lsd=True(max22km), high_target=20%
- 说明: 以阈值耐力为核心，间歇和马配跑隔周交替

**全马** (>22km):
- 每周核心: MARATHON_PACE:1, EASY_RUN:填充, LSD:1
- 轮换池: (TEMPO_RUN, 每2周), (FARTLEK, 每3周), (RECOVERY_RUN, 每2周), (CROSS_TRAINING, 每2周)
- needs_lsd=True(max35km), high_target=15%
- 说明: 马配跑为核心质量课，节奏跑隔周补充；全马训练量大，轮换加入恢复跑

**轮换选择逻辑** (在 `_resolve_week_types()` 中):
```
对于 rotation_pool 中每个 (type, cycle_weeks):
    if wk % cycle_weeks == 0 and 剩余可用天数 > 0:
        本周加入该类型（替换一个EASY_RUN槽位）
每周最多从轮换池中选取 1-2 个类型，避免过度复杂
```

**低训练天数降级规则**（必须实现，避免 2/3 天计划无法满足核心+轮换）:
- `weekly_days == 2`: 不安排任何 HIGH/MODERATE，仅 EASY_RUN + (若 needs_lsd) 1 次 LSD；轮换池不插入
- `weekly_days == 3`: 每周最多 1 个质量课（INTERVAL 或 TEMPO 二选一）；轮换池最多选 1 个类型插入
- `weekly_days >= 4`: 按上述核心+轮换正常执行

**1e. 向后兼容常量 [P0-1]**:

`LEGACY_KIND_MAP` 需覆盖两套旧值:

来自 plan_engine.py 的旧值（存储在数据库 JSON 中）:
- `"easy" → WorkoutType.EASY_RUN`
- `"long" → WorkoutType.LSD`
- `"quality" → WorkoutType.INTERVAL_RUN`

来自 goal_driven_planner.py 的旧枚举值（可能通过 vdot_api 写入）:
- `"easy" → WorkoutType.EASY_RUN` (同上)
- `"threshold" → WorkoutType.TEMPO_RUN`
- `"interval" → WorkoutType.INTERVAL_RUN`
- `"repetition" → WorkoutType.SPRINT`
- `"long_run" → WorkoutType.LSD`
- `"recovery" → WorkoutType.RECOVERY_RUN`
- `"strength" → WorkoutType.CROSS_TRAINING`

完整映射（去重后）:
```python
LEGACY_KIND_MAP: Dict[str, WorkoutType] = {
    # plan_engine.py 旧值
    "easy":       WorkoutType.EASY_RUN,
    "long":       WorkoutType.LSD,
    "quality":    WorkoutType.INTERVAL_RUN,
    # goal_driven_planner.py 旧枚举值
    "threshold":  WorkoutType.TEMPO_RUN,
    "interval":   WorkoutType.INTERVAL_RUN,
    "repetition": WorkoutType.SPRINT,
    "long_run":   WorkoutType.LSD,
    "recovery":   WorkoutType.RECOVERY_RUN,
    "strength":   WorkoutType.CROSS_TRAINING,
}
```

其他兼容常量:
- `WORKOUT_DISPLAY_NAMES`: 中文显示名映射（含所有旧值兼容）
- `AUDIT_TYPE_MAP`: 新kind→审计分类映射（供debug_tools使用）

**1f. Workout 类增加便利属性** (不改变 to_dict/from_dict):
- `@property workout_type` → 从 kind 字符串解析为 WorkoutType（通过 LEGACY_KIND_MAP 兼容旧值）
- `@property intensity_category` → 返回 "low"/"moderate"/"high"

### Step 2: plan_engine.py — 9个Builder方法

**2a. 更新导入**：从 models 导入新增的类和常量。

**2b. 更新 `_km_to_min()`**：从 DEFAULT_WORKOUT_CONFIGS 读取 pace_factor，支持新类型。

**2c. 实现 9 个 _mk_* 方法**（全部遵循热身→主训练→放松三段结构）:

| 方法 | 来源 | Segments结构 | 配速参考 |
|------|------|-------------|---------|
| `_mk_easy_run()` | 拆分自 _mk_easy | 热身Z1-Z2(8min) → 主跑Z2 → 放松Z1-Z2(5min) | E配速 +20~40s/km |
| `_mk_recovery_run()` | 全新（简化版easy） | 热身Z1(5min) → 主跑Z1 → 放松Z1(5min) | E配速 +40~60s/km |
| `_mk_lsd()` | 重命名自 _mk_long | 热身Z1-Z2(10min) → 长跑Z2 → 放松Z1-Z2(8min) | E配速 +10~30s/km |
| `_mk_tempo()` | 拆分自 _mk_quality阈值 | 热身Z1-Z2(**10**min) → 阈值段Z4 → 放松Z1-Z2(8min) | T配速 +/-5s/km |
| `_mk_interval()` | 拆分自 _mk_quality间歇 | 热身Z1-Z2(12min) → 间歇Z4-Z5 → 放松Z1-Z2(8min) | I配速 +/-5s/km |
| `_mk_fartlek()` | 全新 | 热身Z1-Z2(8min) → 变速主段**Z2-Z5** → 放松Z1-Z2(5min) | 快段:I配速, 慢段:E配速 |
| `_mk_marathon_pace()` | 全新 | 热身Z1-Z2(10min) → MP主段Z3 → 放松Z1-Z2(8min) | M配速 +/-5s/km |
| `_mk_sprint()` | 全新 | 热身Z1-Z2(**10**min) → 冲刺Z5(reps) → 放松Z1-Z2(8min) | R配速或更快 |
| `_mk_cross_training()` | 全新 | 热身(5min) → **可变活动主段** → 放松(5min), planned_km=0 | N/A |

**builder方法细节变更**:
- `_mk_fartlek()`: 主段心率区间改为 **Z2-Z5**；note 建议包含短快段（可触及 Z5），并允许按阶段仅用 Z4；描述交替节奏：慢段2-3min@E + 快段30s-2min@I/R
- `_mk_sprint()`: 热身缩短为 **10min**（无氧系统为主，不需过长有氧热身），动态拉伸+短距离加速跑
- `_mk_tempo()`: 热身缩短为 **10min**（重点在阈值段质量而非热身长度）
- `_mk_cross_training()`: 主段改为 **可变活动类型**，Segment的note字段描述可选活动：骑行/游泳/椭圆机/力量训练/瑜伽等，不局限于力量
- **所有方法**: Segment 的 note 中补充配速参考。**配速计算顺序**：若有 VDOT 基线则优先用 VDOT 区间（pace_reference）；否则用 `_estimated_pace() + pace_factor` 得到 sec/km 或 min/km，再写入文案（如"目标配速: T配速 约X:XX/km"）

**2d. 保留旧方法作为委托层**：
- `_mk_easy()` → 调用 `_mk_easy_run()`
- `_mk_long()` → 调用 `_mk_lsd()`
- `_mk_quality()` → 根据参数调用 `_mk_interval()` 或 `_mk_tempo()`

### Step 3: plan_engine.py — generate_plan() 重构

**3a. 新增 `_resolve_week_types()` 方法**，决定本周每天的训练类型:

```
输入: goal_dist, wk, allow_high_intensity, is_novice, is_base_phase, is_deload_week, run_days, long_run_day
输出: Dict[day_name, WorkoutType]

逻辑:
1. long_run_day → LSD (如果 needs_lsd) 或 EASY_RUN (5K目标)
2. 填入 weekly_core_slots 中的每周核心课型
3. 从 rotation_pool 按 wk % cycle_weeks 选取本周的轮换课型（最多1-2个），替换EASY_RUN槽位
4. 应用门控削减:
   - not allow_high_intensity → **仅移除 HIGH**；MODERATE 保留最多 1 次，且可降时长/降强度（避免计划刺激不足）
   - is_novice → HIGH 最多 0-1 次，优先降级为 FARTLEK
   - is_base_phase → 移除所有 HIGH，MODERATE 最多 1 次
   - is_deload_week → 移除 HIGH + MODERATE，一个 EASY_RUN 替换为 RECOVERY_RUN
5. 按优先级将高强度日分散（确保间隔≥1天）
6. 剩余天填充EASY_RUN
```

**3b. 新增 `_build_workout()` 方法**，根据 WorkoutType 调度到对应 _mk_* 方法。

**3c. 重构 generate_plan() 周循环**:
- 调用 `get_goal_distribution()` 获取目标分配（在循环外，一次性）
- 每周调用 `_resolve_week_types()` 获取类型分配
- 每天调用 `_build_workout()` 生成 Workout

**3d. 更新内部 `_map_type()` 函数**：使用 models.py 中的 `AUDIT_TYPE_MAP`。

### Step 4: goal_driven_planner.py — 枚举统一（分阶段）

**阶段一（推荐先做）**：不删除该文件内本地 `WorkoutType`，避免破坏其内部逻辑与示例输出。仅在「对外输出 / 序列化 / 与 plan_engine 交互」时，将旧枚举值映射为 `models.WorkoutType` 的字符串（如 `threshold` → `tempo_run`），保证与 LEGACY_KIND_MAP 可逆。

**阶段二（可选）**：若需单源枚举，再删除本地定义，改为 `from .models import WorkoutType`，并全局替换：
- `WorkoutType.EASY` → `WorkoutType.EASY_RUN`
- `WorkoutType.THRESHOLD` → `WorkoutType.TEMPO_RUN`
- `WorkoutType.INTERVAL` → `WorkoutType.INTERVAL_RUN`
- `WorkoutType.REPETITION` → `WorkoutType.SPRINT`
- `WorkoutType.LONG_RUN` → `WorkoutType.LSD`
- `WorkoutType.RECOVERY` → `WorkoutType.RECOVERY_RUN`
- `WorkoutType.STRENGTH` → `WorkoutType.CROSS_TRAINING`

### Step 5: debug_tools.py — 更新审计映射

- 从 models 导入 `AUDIT_TYPE_MAP`
- 在 `audit_training_plan()` 中使用 `AUDIT_TYPE_MAP.get(wtype, wtype)` 做类型归并
- type_counter 保持 5 个聚合分类（easy/interval/threshold/long_run/strength），新kind值通过映射归入

### Step 6: hr_zones.py — 支持复合区间

- `zone_hr_text()` 增加对 `"Z2-Z5"`, `"Z2-Z4"` 等复合区间的处理
- 逻辑：解析 "ZX-ZY" 格式（X!=Y-1时为非相邻区间），取 ZX 的下界和 ZY 的上界组合
- 例: "Z2-Z5" → 取 z2 下界和 z5 上界 → "140-185 bpm"

### Step 7: app.py — 导入路径更新

- 第16行: `WorkoutType as GoalWorkoutType` → `from coach.models import WorkoutType`（移除别名或根据使用情况保留）

### Step 8: [P0-2] 修正 RPE 与心率区间一致性

**现状问题**（审计发现）：
plan_engine.py 和 vdot_engine.py 存在两套不兼容的 RPE 系统:

| 课型 | plan_engine RPE | vdot_engine RPE | 心率区间 | 问题 |
|------|----------------|----------------|---------|------|
| 轻松跑 | RPE 2-3 | RPE 3 | Z2 | Z2实际对应RPE 3-4，RPE 2偏低 |
| 长跑 | RPE 3-4 | - | Z2 | 基本一致 |
| 新手质量课 | RPE 6-7 | RPE 9(Interval) | Z4 | Z4对应RPE 7-9，RPE 6-7偏低 |
| 经验质量课 | RPE 7-8 | RPE 7(Threshold) | Z4 | 基本一致 |

**统一方案**: 以 vdot_engine.py 的 E/M/T/I/R 五区间体系为基准，对齐所有 builder 方法的 RPE 和心率区间:

| WorkoutType | 统一RPE | 心率区间 | VDOT区间 | intensity_hint格式 |
|---|---|---|---|---|
| EASY_RUN | **3-4** | Z1-Z2 | E | "RPE 3-4 (轻松对话)" |
| LSD | **3-4** | Z2 | E | "RPE 3-4 (稳健有氧)" |
| RECOVERY_RUN | **2-3** | Z1 | <E | "RPE 2-3 (极轻松)" |
| TEMPO_RUN | **7** | Z4 | T | "RPE 7 (乳酸阈值)" |
| INTERVAL_RUN | **8-9** | Z4-Z5 | I | "RPE 8-9 (间歇强度)" |
| FARTLEK | **5-8** | Z2-Z5 | E~I交替 | "RPE 5-8 (变速)" |
| MARATHON_PACE | **5-6** | Z3 | M | "RPE 5-6 (马拉松配速)" |
| SPRINT | **9-10** | Z5 | R | "RPE 9-10 (全力冲刺)" |
| CROSS_TRAINING | **4-5** | N/A | N/A | "RPE 4-5 (交叉训练)" |

**实施**: 在每个 _mk_* 方法中，使用上表的统一 RPE 值作为 intensity_hint 默认值。WorkoutTypeConfig 的 rpe_range 字段存储相同值。

### Step 9: [P0-3] 数据库迁移方案（读时兼容 + 写时标准化，迁移为可选）

**策略**：以「读时兼容 + 写时标准化」为主，避免一次性批量改库导致不可逆风险。迁移改为**可选脚本**，不强制作为首发 schema 升级。

**读时兼容**：所有从 DB 读出的 `plan_json` / `planned_json` 中的 `kind`，统一经 `LEGACY_KIND_MAP`（或 `normalize_workout_kind()`）解析，旧值 `easy`/`long`/`quality` 等均能正确映射为 `WorkoutType`，无需先跑迁移。

**写时标准化**：新生成或保存的计划，写入的 `kind` 一律为新枚举字符串（如 `easy_run`、`lsd`、`interval_run`），保证新数据一致。

**可选迁移脚本**（不放入 `run_migrations()` 的默认链路）:
- 提供独立脚本，例如 `scripts/migrate_workout_kind_to_v4.py`，支持 `--dry-run` 与 `--backup`。
- `--dry-run`：只打印将修改的 id 与旧/新 kind，不写库。
- `--backup`：先备份 `plans` / `workout_logs` 相关列到本地文件，再执行更新。
- 映射表与 Step 9 原方案一致（easy→easy_run, long→lsd, quality→interval_run）；仅更新已知旧值，未知值保持不变。
- 若团队确认需要将迁移纳入 `db.run_migrations()` 的 schema_version=4，再将该脚本逻辑合并进 `db.py`，并保留事务与回滚。

**安全措施**:
- 即使不跑迁移，`LEGACY_KIND_MAP` 在代码层面兜底，旧值仍可被正确解析。
- 迁移若纳入 db，整个迁移包裹在事务中（try-except-rollback），仅更新已知旧值。

### Step 10: [P1-4] 校准 pace_factor（对齐 VDOT 系统）

**现状**: plan_engine.py 的 `_km_to_min()` 使用硬编码的 pace 调整（easy/long: +0.6, interval/tempo: -0.5），与 vdot_engine.py 的科学配速体系脱节。

**校准方案**: pace_factor 数值应对齐 vdot_engine.py 中各区间相对于估算配速的偏移:

| WorkoutType | 当前pace_factor | 校准后 | 对齐依据 |
|---|---|---|---|
| EASY_RUN | +0.6 | **+0.8** | VDOT E配速比race pace慢60-90s/km，_estimated_pace()基于5K配速，需要更大偏移 |
| LSD | +0.6 | **+0.7** | 与E配速相近，略快于recovery |
| RECOVERY_RUN | +1.0 | **+1.2** | 比E配速更慢40-60s/km |
| TEMPO_RUN | -0.3 | **-0.3** | 接近T配速（10K配速），保持不变 |
| INTERVAL_RUN | -0.5 | **-0.5** | 接近I配速（5K配速），保持不变 |
| FARTLEK | 0.0 | **+0.2** | 平均配速介于E和I之间，慢段占比更多 |
| MARATHON_PACE | -0.2 | **-0.1** | M配速比T配速慢，比E配速快 |
| SPRINT | -1.0 | **-0.8** | R配速，极快但距离短，对总时长影响小 |
| CROSS_TRAINING | N/A | **N/A** | 不涉及跑步配速 |

**注意**: pace_factor 是加到 `_estimated_pace()` 返回值上的偏移量（min/km）。正值=更慢，负值=更快。

**配速展示优先级**（与 Step 2c 一致）：有 VDOT 基线时优先用 `pace_reference` 文案（VDOT E/M/T/I/R 区间）；否则用 `_estimated_pace() + pace_factor` 计算具体数值并写入 Segment note。

### Step 11: [P1-5] 标注 duration_range 单位

在 WorkoutTypeConfig 数据类的 `duration_range` 字段:
- 类型为 `Tuple[int, int]`，注释标注单位为**分钟**
- 字段命名改为 `duration_range_minutes: Tuple[int, int]` 以消除歧义
- 在 DEFAULT_WORKOUT_CONFIGS 定义处添加注释: `# (最短分钟, 最长分钟)`

### Step 12: [P1-6] 补充 5K 不需要 LSD 的科学依据

在 `get_goal_distribution()` 的 5K 分桶代码中添加文献注释:

```python
# 5K目标不安排传统LSD（15km+长跑）的科学依据:
#
# Casado, A. et al. (2022). Training Characteristics of Competitive
# Distance Runners: A Systematic Review. Sports Med - Open, 8(1), 152.
# 核心发现（Table 3）: "5000m runners performed a higher proportion of
# high-intensity training and lower training volume compared to marathon runners"
#
# Billat, V. L. (2001). Interval training for performance: a scientific
# and empirical practice. Sports Med, 31(1), 13-31.
# 5K表现主要取决于VO2max和vVO2max，而非有氧耐力。间歇训练（400m-1000m重复）
# 是提升5K成绩的核心手段，长距离慢跑对VO2max提升效果有限。
#
# Stöggl, T. & Sperlich, B. (2015). The training intensity distribution
# among well-trained and elite endurance athletes. Front Physiol, 6, 295.
# 5K跑者的训练量显著低于长距离跑者，最长单次训练约10-12km（非专门长跑）。
#
# 设计决策: needs_lsd=False，long_run_day改为EASY_RUN。
# 周最长训练不超过12km，作为"周最长"而非"耐力长跑"。
```

## 与现有风险体系的集成

### TID门控兼容性
- `_allow_high_intensity()` 函数**不修改**，它只返回布尔值，不依赖训练类型
- 新的 `_resolve_week_types()` 消费该布尔值，通过 `WORKOUT_INTENSITY_MAP` 按强度分类门控:
  - `allow_high_intensity=False` → **仅移除 HIGH**；MODERATE 保留最多 1 次（可降时长/降强度），避免计划刺激不足
  - 这比原来的"quality_sessions=0"更精细，且不会过度保守

### ACWR风险门控兼容性
- ACWR 检查在 `_allow_high_intensity()` 中进行（acwr<0.80 或 acwr>1.10 → False）
- 通过上述 TID 门控链路自动生效，无需额外修改

### adjuster.py 集成
- `quality_sessions_count` 返回值（0-3）→ 解释为 HIGH+MODERATE 课型总数上限
- 削减优先级: SPRINT > INTERVAL_RUN > TEMPO_RUN > FARTLEK > MARATHON_PACE

### 恢复周机制
- `wk % 4 == 0` 时: 85%跑量（已有）+ 移除HIGH/MODERATE课型 + 加入RECOVERY_RUN

## 验证方案

1. **单元测试**: 运行现有测试（`test_phase0_api.py`, `test_vdot_simple.py`），确保不回归
2. **迁移测试**: 创建含旧kind值的测试数据库，运行迁移后验证:
   - `plans.plan_json` 中 "easy"→"easy_run", "long"→"lsd", "quality"→"interval_run"
   - `workout_logs.planned_json` 中同样更新
   - 未知kind值保持不变
3. **向后兼容**: 构造含所有旧kind值的 Workout 对象，验证 `workout_type` 和 `intensity_category` 属性正确
4. **RPE一致性**: 检查每个 _mk_* 方法生成的 Workout:
   - intensity_hint 中的 RPE 与 WorkoutTypeConfig.rpe_range 一致
   - Segment 的 zone 与对应 RPE 区间匹配（参照 Step 8 统一表）
5. **目标分配**: 实例化不同目标的 SmartCoach 并调用 generate_plan():
   - 5K目标: 确认无LSD、有INTERVAL_RUN+TEMPO_RUN、高强度~30%、轮换出现FARTLEK/SPRINT
   - 全马目标: 确认有LSD、MARATHON_PACE、高强度~15%、隔周出现TEMPO_RUN
   - 多周计划: 确认轮换课型按 wk%cycle_weeks 正确出现
6. **门控验证**:
   - 恢复周(wk%4==0): 课型全部为低强度 + RECOVERY_RUN
   - TID门控(allow_high_intensity=False): 无 HIGH 课型，MODERATE 最多 1 次
   - 新手: 高强度被降级/移除
   - 低天数(weekly_days 2/3): 符合降级规则（2天无高强，3天最多1质量课）
7. **debug审计**: 调用 audit_training_plan() 验证新kind值被正确归类到5个聚合分类
8. **配速验证**: 检查 _km_to_min() 对每种类型返回的分钟数是否合理（与VDOT E/T/I配速区间对齐）
