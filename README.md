# SmartCoach — 智能跑步训练计划生成器

<p align="center">
  <strong>基于运动科学的个性化跑步训练计划生成系统</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.7%2B-blue" alt="Python">
  <img src="https://img.shields.io/badge/Flask-2.0+-green" alt="Flask">
  <img src="https://img.shields.io/badge/Vue-3.0+-brightgreen" alt="Vue">
  <img src="https://img.shields.io/badge/SQLite-3-orange" alt="SQLite">
</p>

---

## 📖 项目简介

**SmartCoach** 是一款面向跑者的智能训练计划生成器。系统根据跑者的当前体能水平、训练目标、心率数据和个人偏好，自动生成基于 **Jack Daniels VDOT** 体系的多周周期化训练计划。

核心理念：**用运动科学代替经验直觉**——所有训练逻辑均基于 Casado (2022)、Seiler (2009)、Billat (2001)、Gabbett (2016) 等已发表的运动科学文献。

---

## ✨ 主要功能

### 🎯 多目标训练计划
- **月跑量目标** — 设定每月跑步里程目标
- **距离赛事** — 支持 5K / 10K / 半马 / 全马 / 超马
- **时间目标** — 例如"25分钟内完成5公里"
- **比赛日驱动** — 自动根据比赛日期倒推训练周期

### 📊 科学化训练体系
- **VDOT 强度区间** — 基于比赛成绩自动计算 E/M/T/I/R 配速区间
- **心率区间** — 支持 LTHR、HRR、HRmax 三种心率区间计算方法
- **周期化安排** — 4 周为一个周期（3 周训练 + 1 周减量恢复），周跑量增长上限 10%
- **9 种训练类型** — 轻松跑、有氧跑、LSD、恢复跑、节奏跑、间歇跑、法特莱克、马拉松配速、冲刺跑

### 🔬 目标专项化训练结构
根据目标距离自动调整训练强度分布（基于 Casado et al. 2022）：
| 目标距离 | 低强度 | 中强度 | 高强度 |
|---------|--------|--------|--------|
| 5K      | 50%    | 20%    | 30%    |
| 10K     | 65%    | 20%    | 15%    |
| 半马    | 75%    | 15%    | 10%    |
| 全马    | 85%    | 10%    | 5%     |

### 🛡️ 安全与反馈
- **可行性门控** — 生成前自动检测目标是否对当前体能水平不切实际
- **ACWR 监控** — 急性:慢性工作负荷比追踪，预防过度训练
- **训练反馈循环** — 记录 RPE、疼痛评分、完成度，反馈到后续计划调整
- **多计划管理** — 同时管理多个训练计划，支持冲突检测

### 📤 数据导出与追踪
- 导出为 **ICS 日历** 或 **CSV** 格式
- 每日恢复追踪（睡眠、压力、疲劳、情绪、酸痛）
- 详细的训练日志 API

---

## 🛠️ 技术栈

| 层级 | 技术 |
|------|------|
| **后端** | Python 3.7+（推荐 3.10+）/ Flask |
| **数据库** | SQLite3（内建，无需额外安装） |
| **前端（服务端渲染）** | Jinja2 模板 + HTML/CSS/JS |
| **前端（SPA）** | Vue 3 + Element Plus + TypeScript + Vite |
| **训练科学** | 纯 Python 实现，基于运动科学文献 |
| **依赖** | 仅 Flask + Werkzeug，零外部 ML 依赖 |

---

## 🚀 快速开始

### 环境要求
- Python 3.7+（推荐 3.10+）
- Node.js（仅构建 Vue 前端时需要）

### 安装与运行

```bash
# 1. 克隆项目
git clone <repo-url>
cd Running_Couch

# 2. 创建虚拟环境
python -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动应用
python app.py
```

应用将在 `http://127.0.0.1:5000` 启动，数据库首次运行时自动初始化。

### 构建 Vue 前端（可选）

```bash
cd frontend
npm install
npm run build
```

构建完成后，SPA 可通过 `http://localhost:5000/vue` 或 `http://localhost:5000/app` 访问。

---

## 📁 项目结构

```
Running_Couch/
├── app.py                      # Flask 应用入口，注册所有蓝图
├── requirements.txt            # Python 依赖
│
├── coach/                      # 核心业务逻辑（训练科学引擎）
│   ├── models.py               # 数据模型：UserProfile, Workout, TrainingPlan 等
│   ├── plan_engine.py          # SmartCoach 主训练计划生成引擎
│   ├── goal_driven_planner.py  # 基于文献的目标驱动计划生成器
│   ├── vdot_engine.py          # VDOT 计算器与训练区间计算
│   ├── hr_zones.py             # 心率区间计算
│   ├── analytics.py            # 训练负荷分析、ACWR、强度分布
│   ├── feasibility_gate.py     # 目标可行性预检
│   ├── planning_pipeline.py    # 完整规划流水线（草稿→审查→调整）
│   └── ...
│
├── database/                   # 数据库层（SQLite CRUD + 迁移）
│   └── db.py
│
├── routes/                     # Flask 蓝图（API + 页面路由）
│   ├── page_routes.py          # 传统页面路由
│   ├── training_api.py         # 训练计划生成 API
│   ├── recovery_api.py         # 恢复数据 API
│   ├── performance_api.py      # 比赛成绩 API
│   └── ...
│
├── web/                        # 共享 Web 工具函数
├── templates/                  # Jinja2 HTML 模板
├── frontend/                   # Vue 3 SPA 前端
├── scripts/                    # 测试与开发脚本
├── docs/                       # 项目文档
└── static/                     # 静态资源
```

---

## 🔌 API 接口

| 路径 | 方法 | 说明 |
|------|------|------|
| `/api/plan/generate` | POST | 生成训练计划 |
| `/api/v2/preview` | POST | 预览训练计划（Vue SPA） |
| `/api/session` | GET/POST | 训练会话 CRUD |
| `/api/training_log` | GET/POST | 训练日志 CRUD |
| `/api/recovery` | GET/POST | 每日恢复数据 CRUD |
| `/api/availability` | GET/POST | 每周可用时间 CRUD |
| `/api/injury` | GET/POST | 伤病状态 CRUD |
| `/api/performance` | GET/POST | 比赛成绩 CRUD |
| `/api/weekly_stats` | GET | 周统计 |

---

## 🗄️ 数据库

使用 SQLite3，数据库文件位于 `database/coach.db`（首次运行自动创建）。采用版本化迁移机制（当前版本 v3）。

**核心数据表：**
- `users` — 用户基本信息
- `profiles` — 用户体能档案（JSON 格式存储）
- `plans` — 训练计划
- `workout_logs` — 训练记录与反馈
- `daily_recovery` — 每日恢复追踪
- `user_performances` — 比赛/测试成绩
- `training_logs` — 详细训练日志

---

## 📚 运动科学依据

本系统的训练逻辑参考以下文献：

- **Casado et al. (2022)** — 不同距离跑者的训练结构与强度分布
- **Seiler (2009)** — 训练强度分布的 80/20 原则
- **Billat et al. (2001)** — VDOT 计算与最佳配速
- **Gabbett (2016)** — ACWR 急性:慢性工作负荷比与伤病风险
- **Jack Daniels** — *Daniels' Running Formula* VDOT 体系

---

## 📄 License

本项目仅供学习与研究使用。

---

<p align="center">
  <sub>Built with ❤️ for runners, by runners.</sub>
</p>
