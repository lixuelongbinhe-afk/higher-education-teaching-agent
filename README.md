# 高校教学智能体

面向高校教师的可插拔桌面教学辅助应用。项目采用 PySide6 Qt Widgets 前端、同进程 Python 应用服务层和 SQLite 本地数据，前后端通过 `shared/` 中的 Pydantic 模型、枚举和事件协作。

当前 `main` 分支是前后端整合版本：前端生产启动默认使用真实的 `ApplicationContainer`，后端服务、数据库迁移、任务中心、AI、批改、导入导出、插件宿主和 Windows 打包配置均已纳入仓库。

## 能力范围

- 四屏新手引导、工作台、项目/课程/班级上下文和任务中心。
- 备课教案、课件提纲、知识点梳理、组卷出题、作业批改、学情分析六个默认插件。
- Python 函数课程示例：客观题、简答题和 Python 代码评测。
- DeepSeek 或其他 OpenAI 兼容 Chat Completions 服务；请求前提供数据摘要和脱敏预览。
- SQLite 持久化、SQLAlchemy 2、Alembic 迁移、自动备份、审计和只读恢复模式。
- Word `.docx` 导出，以及 Excel `.xlsx` 导入/导出。
- 本地插件发现、启用/停用、ZIP 安装和课程匹配；C 扩展示例的设计与验收流程已纳入文档。
- Windows 10/11 64 位便携版和 Inno Setup 安装包构建脚本。

首版只做教师端、单机单用户和简体中文，不包含学生端、云同步、LMS/教务系统接入、在线插件市场、PPT/PPTX、OCR、多模态、本地大模型或 C 代码编译运行。

## 架构

```text
PySide6 前端
  ├─ 新手引导 / 工作台 / 默认插件页面 / 任务中心
  └─ 只调用类型化服务，不直接访问数据库
          │
shared/   │ Pydantic 模型、枚举、事件、错误码和服务协议
          ▼
ApplicationContainer
  ├─ 项目、课程、题库、作业、批改、学情和内容服务
  ├─ LLM、任务、插件、导入导出、演示数据和备份服务
  └─ SQLAlchemy + SQLite + Alembic + 本地文件适配器
```

“后端”是桌面应用内的服务层，不会启动独立 HTTP 服务。未来如需 Web 客户端，可在服务层外增加 FastAPI 适配器，而无需让前端直接依赖 ORM。

## 快速开始

### 环境要求

- Python 3.12 或更高版本。
- 开发环境需要能运行 Qt 的桌面会话；Windows 发布目标为 Windows 10/11 64 位。
- Word/Excel 导出和后端测试需要安装 backend 可选依赖。

### 安装和启动

```bash
git clone https://github.com/lixuelongbinhe-afk/higher-education-teaching-agent.git
cd higher-education-teaching-agent

python3.12 -m venv .venv
source .venv/bin/activate             # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,backend]"

teaching-agent
```

也可以直接运行：

```bash
python -m frontend.app
```

首次启动会显示新手引导。API Key 可以稍后配置；没有 API 配置时，已保存内容、演示数据、统计和非 AI 导出仍可使用。

运行时数据默认放在用户数据目录：

- macOS：`~/Library/Application Support/HigherEducationTeachingAgent/`
- Windows：`%APPDATA%\HigherEducationTeachingAgent\`

程序安装目录只读，数据库、配置、日志和备份与程序文件分离。

## 测试

后端测试可以在无界面的环境中运行：

```bash
.venv/bin/python -m pytest tests/backend -q
```

当前整合版本的后端测试结果为 `52 passed`。完整测试还包含 `pytest-qt` UI 用例，需要可用的 Qt 桌面平台会话；在无图形环境中可能在 Qt 应用初始化阶段中止。

## Windows 打包

Windows 安装包必须在 Windows 10/11 64 位机器上构建，macOS 不能作为 PyInstaller 的 Windows 交叉编译环境。请先安装 64 位 Python 3.12 和 Inno Setup 6，然后在仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1 -Clean
```

脚本会创建：

- `release\HigherEducationTeachingAgent-<version>-portable\`：便携版目录。
- `release\HigherEducationTeachingAgent-Setup-<version>.exe`：安装程序。

更多选项和发布约束见 [packaging/windows/README.md](packaging/windows/README.md)。

## 数据与安全边界

- 教师数据保存在本机 SQLite；启动迁移前自动备份，默认保留最近 3 份。
- API Key 只保存在本机配置中，不写入日志、审计记录或诊断包。
- 姓名、学号和教师身份信息不会发送给模型；学生答案和代码发送前展示脱敏摘要。
- 机器批改结果先作为待复核草稿，只有教师确认后的终评进入正式成绩走势。
- Python 评测使用 AST 检查、受限临时目录、子进程和超时限制，定位是可信教学作业评测，不是系统级安全沙箱。
- C 插件只做静态规则分析，不安装 GCC，不编译或运行 C 代码。

## 目录结构

```text
backend/             # 应用服务、数据库、迁移、任务、AI、评测、导入导出和插件宿主
frontend/            # PySide6 界面、页面、状态和控件
shared/              # 前后端和插件唯一共享契约
templates/word/      # 内置 Word 模板
tests/               # shared、frontend 和 backend 测试
packaging/windows/   # PyInstaller 和 Inno Setup 构建配置
docs/                # 架构、接口、插件、演示和验收文档
pyproject.toml       # 依赖、命令入口和 pytest 配置
```

## 文档入口

- [总体架构](docs/architecture.md)
- [共享契约](docs/shared-contract.md)
- [前端交接说明](docs/frontend-handoff.md)
- [后端交接说明](docs/backend-handoff.md)
- [插件开发](docs/plugin-development.md)
- [演示流程](docs/demo-flow.md)
- [测试计划](docs/testing-plan.md)
- [竞赛材料约束](docs/competition-submission.md)
- [内部文档索引](docs/README.md)

## 开发约定

前端只能通过服务接口访问业务能力，后端不能依赖 PySide6 控件，插件不能直接访问数据库或其他插件。共享契约变更应同步更新 `shared/`、相关测试和文档，并使用清晰的 Conventional Commit 提交信息。

## 许可

本仓库由本项目权利人有权授权的原创内容采用 [MITNC-1.0](LICENSE)。第三方内容及带有独立许可声明的文件保留各自原有许可。
