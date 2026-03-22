# 📦 SmartCoach 依赖管理文档

## 概览

SmartCoach是一个Python Web应用，使用Flask框架构建，集成了VDOT训练理论的智能跑步计划生成系统。

---

## 外部依赖（需安装）

### 核心依赖

| 包名 | 版本 | 用途 | 用法 |
|:---|:---|:---|:---|
| **flask** | >=2.0.0 | Web框架 | 路由、请求处理、模板渲染 |
| **werkzeug** | >=2.0.0 | WSGI工具 | HTTP异常、工具函数 |

### 最小化依赖原则

SmartCoach**仅依赖Flask和Werkzeug两个外部库**，其余功能全部使用Python标准库实现。

---

## Python 标准库依赖（内置，无需安装）

### 数据处理

| 模块 | 用途 |
|:---|:---|
| **datetime** | 日期时间处理（训练日期、周期计算） |
| **calendar** | 日历操作（周一/周二等日期计算） |
| **json** | JSON序列化/反序列化（API数据交互） |

### 数据结构

| 模块 | 用途 |
|:---|:---|
| **dataclasses** | 数据类定义（UserProfile、Workout等模型） |
| **enum** | 枚举类型（WorkoutType、GoalType等）  |
| **typing** | 类型注解（代码可维护性和IDE支持） |

### 数学计算

| 模块 | 用途 |
|:---|:---|
| **math** | 数学运算（VDOT计算、心率区间等） |
| **uuid** | 唯一标识生成（计划ID、用户ID） |

### 数据库

| 模块 | 用途 |
|:---|:---|
| **sqlite3** | 轻量级数据库（本地数据存储） |

---

## 环境要求

### 最低配置

```
Python 版本:  3.7+（推荐 3.8 或以上）
操作系统:     Windows / macOS / Linux
内存:         512 MB（运行）+ 100 MB（开发）
存储:         50 MB
```

### 推荐配置

```
Python 版本:  3.10+
操作系统:     任何操作系统
内存:         1 GB+
存储:         200 MB
```

---

## 安装步骤

### 1️⃣ 克隆项目

```bash
git clone https://github.com/Amphimo/Running_coach.git
cd Running_coach
```

### 2️⃣ 创建虚拟环境（推荐）

#### Windows
```powershell
python -m venv venv
venv\Scripts\activate
```

#### macOS / Linux
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3️⃣ 安装依赖

```bash
pip install -r requirements.txt
```

### 4️⃣ 初始化数据库

```bash
python -c "from database import db; db.init_db(); db.run_migrations()"
```

或直接运行应用（自动初始化）：

```bash
python app.py
```

### 5️⃣ 访问应用

打开浏览器访问：http://localhost:5000

---

## 依赖结构图

```
SmartCoach (应用)
├── Flask Framework (Web应用框架)
│   ├── Werkzeug (HTTP工具)
│   └── Jinja2 (模板引擎)
│
├── Core Modules (核心模块 - 仅使用标准库)
│   ├── coach/models.py
│   │   └── dataclasses, enum, datetime, typing
│   ├── coach/plan_engine.py
│   │   └── datetime, math, typing
│   ├── coach/plan_growth.py
│   │   └── math, typing
│   ├── coach/vdot_engine.py
│   │   └── math, dataclasses, enum, typing
│   ├── coach/hr_zones.py
│   │   └── typing, math
│   ├── coach/plan_schedule.py
│   │   └── datetime, typing
│   └── ...
│
└── Database Layer
    ├── database/db.py
    │   └── sqlite3 (Python内置)
    └── database_schema_vdot.sql
```

---

## 版本兼容性

### Python 3.7
```
✅ 支持（最低版本）
⚠️ 不支持某些新的类型注解语法
```

### Python 3.8 ~ 3.10
```
✅ 完全支持
✅ 所有功能正常
✅ 推荐版本
```

### Python 3.11+
```
✅ 完全支持
✅ 向后兼容
```

---

## 第三方库对比

### 为什么选择最小化依赖？

| 考虑因素 | 优点 | 缺点 |
|:---|:---|:---|
| **少依赖** | ✅ 更轻量 ✅ 安全性高 ✅ 易于部署 | ❌ 某些功能需自己实现 |
| **多依赖** | ✅ 快速开发 ✅ 功能丰富 | ❌ 库冲突风险 ❌ 包体积大 |

SmartCoach采用**最小化依赖**策略，因为：

1. **数据处理** - Python标准库 datetime/json 已足够
2. **业务逻辑** - 训练理论计算无需复杂第三方库
3. **易于部署** - 依赖少，容器化/云部署更简单
4. **安全性** - 减少第三方库安全风险

---

## 常见问题

### Q: 如何更新依赖？

```bash
# 列出过期依赖
pip list --outdated

# 更新单个包
pip install --upgrade flask

# 更新所有包
pip install --upgrade -r requirements.txt
```

### Q: 能否使用不同版本的Flask？

```
Flask 2.0.0+ 推荐版本
Flask 1.1.x  可能有兼容性问题
Flask 3.0+   完全兼容，但对Python 3.7支持变差
```

### Q: 如何在生产环境部署？

推荐使用 WSGI 服务器（如 Gunicorn）：

```bash
# 安装 Gunicorn（可选）
pip install gunicorn

# 运行应用
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

### Q: 数据库是否需要单独安装？

不需要。SQLite3 内置于Python，无需额外安装。

### Q: 离线环境如何安装？

```bash
# 在有网络的机器上下载依赖
pip download -r requirements.txt -d ./packages

# 在离线机器上安装
pip install --no-index --find-links ./packages -r requirements.txt
```

---

## 依赖许可证

| 库 | 许可证 | 用途说明 |
|:---|:---|:---|
| Flask | BSD | Web框架（开源） |
| Werkzeug | BSD | HTTP工具（开源） |
| Python Std Lib | PSF | 标准库（开源） |

---

## 更新日志

### v1.0 (2026-03-22)
- ✅ 初始版本
- ✅ 最小化依赖（仅2个外部库）
- ✅ 完整的标准库使用说明

---

## 技术支持

遇到依赖问题？

1. **检查Python版本** - `python --version`
2. **重新安装依赖** - `pip install -r requirements.txt --force-reinstall`
3. **查看错误日志** - 完整的错误信息有助于诊断
4. **虚拟环境隔离** - 避免与系统Python冲突

