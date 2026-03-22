# 半马目标却生成 5K 竞速风格课表：根因分析与通用化改进

## 1. 现象与证据

基于 `running_plan (2).csv` 的统计结果（共 48 节）可见：

- 课型分布：`easy_run=23`, `tempo_run=9`, `interval_run=8`, `fartlek=3`, `sprint=2`, `recovery_run=3`
- **没有 `LSD`（长距离跑）**
- `tempo/interval` 平均里程都在 `14km+`
- 存在大量 `30/30`、`Z4-Z5`、`RPE 8-9/9-10` 课

这更接近 5K/10K 速度训练特征，而不是半马应有的“阈值+稳定有氧+系统长跑”。

## 2. 关键根因（代码级）

### 根因 A：`time_goal` 分支把任意距离都硬编码成 `time_5k`

在 [app.py](/d:/Running_app/Running_Couch/app.py:338) 中：

- 你在“时间目标”里可选 5K/10K/自定义距离
- 但最终统一写成 `Goal("time_5k", ...)`

这意味着：

- 即使你输入半马时间目标，内部仍被当作 5K 目标
- 后续整个生成链路都会走 5K 训练模板

### 根因 B：`time_5k` 被直接映射为 5K 桶

在 [plan_engine.py](/d:/Running_app/Running_Couch/coach/plan_engine.py:255)：

- `goal.goal_type == "time_5k"` 直接返回 `5.0`

再进入 [models.py](/d:/Running_app/Running_Couch/coach/models.py:210) 的目标分桶：

- `<=5.5` 使用 5K 配置：`weekly_core_slots={INTERVAL, TEMPO}`，且轮换池含 `SPRINT/FARTLEK`
- 这会自然压制 LSD，强化高强度速度课

### 根因 C：目标类型语义过窄，不具备“时间目标 + 任意距离”表达能力

当前 `Goal.goal_type` 仅有：

- `weekly_km`
- `distance_event`
- `time_5k`

缺失“`time_event` + `target_distance_km`”这一通用语义层，导致模型泛化失败。

## 3. 10K / 全马 / 任意距离会不会同样出问题？

会，**只要走的是“时间目标（time_goal）”入口**。

因为该入口目前固定输出 `time_5k`，所以：

- 10K 时间目标：会被当 5K
- 半马时间目标：会被当 5K
- 全马时间目标：会被当 5K
- 自定义距离时间目标：也会被当 5K

反过来，若走 `distance_event` / `race_plan` 且距离传递正确，则不会触发这个硬编码问题。

## 4. 改进方案（通用模型）

## 4.1 数据模型改造（必须）

将 `Goal` 从“固定 `time_5k`”升级为“时间目标可绑定任意距离”：

- 新增：`goal_type = "time_event"`
- 新增：`target_distance_km: float`
- 保留：`target_value`（秒）

建议结构：

```python
Goal(
  goal_type="time_event",
  target_value=total_seconds,
  unit="sec",
  deadline_weeks=...,
  note=...,
  target_distance_km=21.0975,
)
```

## 4.2 表单到后端映射修正（必须）

在 [app.py](/d:/Running_app/Running_Couch/app.py) 的 `time_goal` 分支：

- 不再写死 `Goal("time_5k", ...)`
- 改为 `Goal("time_event", ...)` 并携带 `target_distance_km`

## 4.3 目标距离解析规则修正（必须）

在 [plan_engine.py](/d:/Running_app/Running_Couch/coach/plan_engine.py:254) 的 `_resolve_goal_distance_km`：

- `time_event` 返回 `goal.target_distance_km`
- `time_5k` 可保留为兼容旧数据（默认 5.0）

## 4.4 训练模板按“距离桶 + 时间目标难度”双轴控制（建议）

现状只按距离分桶。建议新增第二轴：

- `difficulty = target_time / predicted_time`
- 若目标过激进，优先增加基础有氧比例，不直接堆速度课

可在 `_apply_gates` 前后做二次约束：

- HM/FM 桶：限制 `interval/sprint` 频率
- 质量课里程与时长按 phase 渐进上限

## 4.5 距离桶最低保障规则（建议）

对于 HM/FM：

- 每周至少 1 节 `LSD`
- `LSD` 占周里程下限（如 HM 25%-35%，FM 30%-40%）
- 质量课总量上限，避免吞噬长跑与恢复

## 5. 建议的验收测试（必须加）

新增参数化测试用例：

- `time_goal + 5K` -> 5K 桶（预期含 interval/tempo）
- `time_goal + 10K` -> 10K 桶（含 LSD，上限 16K）
- `time_goal + HM` -> HM 桶（每周有 LSD，质量课频率下降）
- `time_goal + FM` -> FM 桶（LSD 主导，低强占比更高）
- `time_goal + custom(30K)` -> 归入 FM/HM 邻近桶，不得落入 5K

并增加断言：

- `goal_distance_km` 必须等于用户输入距离
- 课型分布满足对应桶约束

## 6. 结论

当前问题不是“参数调得不够好”，而是**目标语义在入口处被降维成 5K**，导致后续全链路偏向 5K 竞速模型。

要实现真正“通用模型”，核心是：

- 修正 `time_goal -> time_5k` 的硬编码
- 让“时间目标”保留目标距离
- 将训练处方改为“距离桶 + 难度桶”的双轴调度

完成这三步后，10K/HM/FM/任意距离的时间目标才能稳定落到正确训练结构。
