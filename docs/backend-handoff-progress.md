# 后端开发交接记录

**更新日期**：2026-09-14（第二轮更新，替代第一轮过时版本）
**分支**：feature/backend-services
**交接至**：后续后端实现 Agent

> 第一版记录称 "shared/services/、shared/events/ 为空、协议待后端填充"——**已不再属实**。
> shared/ 全部契约（模型、枚举、事件、总线、服务 Protocol）已由前端 Agent 落地并被前端使用。
> 本文件以磁盘现状为准。

---

## 当前真实状态

### 已完成（前端 Agent，已提交）

| 范围 | 状态 |
|---|---|
| `shared/enums/` | ✅ 全部契约枚举 + `ErrorCode`（StrEnum）+ `ERROR_RETRYABLE` |
| `shared/models/` | ✅ 全部 Pydantic v2 模型（`SharedModel` 基类 `extra="ignore"`），`__init__.py` 统一 re-export |
| `shared/events/` | ✅ 13 个事件名常量 + 负载模型（`base.py`）+ 同步进程内 `EventBus`（`bus.py`，订阅者异常隔离） |
| `shared/services/protocols.py` | ✅ 10 个服务 Protocol（Project/Course/Content/Question/Grading/Analytics/LLM/Plugin/Task/Export） |
| `frontend/` | ✅ 完整 PySide6 界面（引导/工作台/6 个插件页面/任务中心/插件管理/草稿自动保存），45 个 pytest-qt 用例全绿 |
| `frontend/services/stubs.py` | ✅ 开发期内存存根 `StubServiceContainer`，实现全部 10 个 Protocol |

### backend/ 现状

后端服务层、SQLite/Alembic 数据层、任务、LLM、评分、导入导出、插件宿主、
演示数据和 Windows 打包入口已经落地在当前分支；`tests/backend/` 包含对应
的单元/集成测试。前端启动入口已改为默认装配真实 `ApplicationContainer`，
仅测试夹具继续使用内存存根以保持 UI 测试快速、确定。

---

## 后端必须实现的服务接口（契约已定，不可改签名）

来源：`shared/services/protocols.py`。前端和 45 个测试只依赖这些签名。

- `ProjectService`：list_projects / create_project / get_context / set_context
- `CourseService`：list_courses / import_course / confirm_course_import
- `ContentService`：list_content / save_draft / publish_version / export_word → TaskHandle
- `QuestionService`：list_questions / create_assignment / confirm_assignment
- `GradingService`：preview_import / confirm_import / grade_objective / grade_python / draft_short_answer_review / list_scores / confirm_teacher_scores
- `AnalyticsService`：get_trend / get_recommendations
- `LLMService`：get_status / test_connection / generate（后两者返回 TaskHandle）
- `PluginService`：list_plugins / install_local / set_enabled / rollback
- `TaskService`：list_tasks / cancel / resume / retry
- `ExportService`：export_excel → TaskHandle

**验收方式**：`ApplicationContainer` 与 `StubServiceContainer` 同形状（同样的属性名
`bus/tasks/projects/courses/contents/questions/grading/analytics/llm/plugins/exports`），
生产启动默认使用真实容器；前端测试可注入存根。

---

## 前端联调时依赖的语义约定（协议签名之外）

1. 所有耗时方法（LLM generate/test_connection、三类批改、导入导出、插件安装）返回 `TaskHandle`，真实生命周期 queued→running→succeeded/failed/partial，进度通过 `EventBus` 发 `task.updated`（负载 `TaskProgress`）。**数据库是权威来源，事件只是通知**；前端任务中心用 `TaskService.list_tasks` 轮询/恢复。
2. `set_context` 由后端从当前 workspace 解析 `ContextSnapshot.workspace_id`（`SetContextRequest` 不含该字段）。
3. `ImportPreview` 的 `can_confirm` 是属性不是字段；前端按 `error_count == 0` 判断。
4. `confirm_import(preview_id)` 依赖后端暂存的预览（含确认 token 语义），断线重开后预览失效要返回可重试的 ErrorEnvelope。
5. 插件页面发现机制待定：C 插件等第三方插件如何向宿主导航注册页面工厂，需要后端在 `PluginService` 宿主桥接中给出实现，并通知前端对接（当前前端只内置 6 个页面工厂）。
6. 路径服务：用户数据目录、Word 模板目录由后端提供；前端不假设安装目录可写。
7. `TaskSummary` 无 `created_at`，如任务中心需要排序，后端可补可选字段（向后兼容，shared/ 单独提交）。

---

## 实现顺序（沿用 backend-agent-prompt.md，按现状微调）

1. **shared/ 清理（可选，单独提交）**：`project.py`/`course.py` 重复的 `Project`/`ProjectSummary`；`errors/__init__.py` 旧 `ErrorCode`；`grading.py`/`question.py` 重复 `ConfirmScoresRequest`。清理前先确认 frontend/ 与 tests/ 的实际导入，删完全量跑测试。
2. **pyproject 补依赖**：已新增 `[project.optional-dependencies].backend`（sqlalchemy>=2.0、alembic>=1.13、httpx>=0.26、docxtpl、openpyxl、XlsxWriter、chardet）；`packages.find.include` 已加入 `backend*`。
3. **基础设施**：paths（%APPDATA% 等价物，macOS 用 `~/Library/Application Support/HigherEducationTeachingAgent/`）、配置 JSON（Key 遮蔽）、结构化日志 + trace_id。
4. **db 层**：SQLAlchemy 2 typed models、engine（WAL + 外键 + busy_timeout）、Repositories、Alembic 首版 migration、启动前备份（保留 3 份）、迁移失败只读模式。
5. **服务层 + ApplicationContainer**：按上面 10 个 Protocol 逐个实现，每个方法写清事务/幂等/错误 envelope。
6. **执行层**：持久化任务与取消令牌；DeepSeek httpx 客户端（脱敏、JSON 校验 + 一次格式重试、全部 Mock 测试）；评分器（客观题规则 + Python AST 受限子进程）；CSV/XLSX/ZIP 导入解析；docxtpl/XlsxWriter 导出；插件发现与宿主桥接。
7. **测试**：`tests/backend/` 按 prompt 测试要求清单补齐；最后跑全量 `pytest`（前端 45 个必须保持绿）。

---

## 关键约束（不变，复习）

1. 服务层禁止 import PySide6；pytest 无 UI 可跑。
2. Session 严格线程隔离；跨层只传 shared 模型或 ID。
3. 软删除（`deleted_at`）；作业快照不可变；正式成绩只来自 `teacher_final`。
4. 任务无 `retrying` 状态；事件不是数据源。
5. API Key 只存配置 JSON；日志/诊断永不包含。
6. 无 PPT/PPTX 代码；不编译/运行 C。
7. 真实 DeepSeek 永不进自动化测试。

## 环境说明（本轮确认）

- macOS + `/opt/homebrew/bin/python3.12`（系统 python3=3.9 不可用）。
- `.venv` 已损坏过两次，修复：`rm -rf .venv && /opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install PySide6 pydantic pytest pytest-qt`。
- git 仓库根是 `/Users/xue`（项目是其子目录）：git status 会显示大量家目录噪音无关文件，提交用显式路径，禁止 `git add .`。
- 测试命令：`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/`（当前 45 passed）。
- GUI 启动：`.venv/bin/python -m frontend.app`。

## 相关文档

- `docs/backend-agent-prompt.md`：执行指令全文（顶部"当前仓库实况"已同步本文件）。
- `docs/frontend-progress.md`：前端已完成清单与当前仍待补齐的 Windows/DPI 和第三方页面桥接事项。
- `docs/shared-contract.md`：契约文字基准（与代码冲突时先对齐文档再改代码，或记录决策）。
