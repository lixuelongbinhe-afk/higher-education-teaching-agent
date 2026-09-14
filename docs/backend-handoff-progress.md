# 后端开发交接记录

**日期**：2026-09-14  
**分支**：feature/backend-services  
**交接自**：后端实现 Agent（第一轮）  
**交接至**：后续后端实现 Agent

---

## 当前 shared/ 完整状态

`shared/` 由前端 Agent 和后端 Agent 协作完成，已覆盖全部契约模型。
**以磁盘上的文件为准**，以下是完整清单：

| 文件 | 主要内容 |
|---|---|
| [shared/\_\_init\_\_.py](shared/__init__.py) | `__version__ = "1.0.0"` |
| [shared/enums/\_\_init\_\_.py](shared/enums/__init__.py) | re-export from `base.py` |
| [shared/enums/base.py](shared/enums/base.py) | 全部枚举（`StrEnum`）+ `ErrorCode` + `ERROR_RETRYABLE` 字典 |
| [shared/errors/\_\_init\_\_.py](shared/errors/__init__.py) | `ErrorEnvelope`、`ErrorCode`（旧版，已被 enums/base.py 版本覆盖，**后续可删**） |
| [shared/models/common.py](shared/models/common.py) | `SharedModel`、`ServiceError`（含 `from_code`）、`Page[T]`、`ContextSnapshot` |
| [shared/models/ai.py](shared/models/ai.py) | `ModelConfig`（含 `masked_key()`）、`ApiStatus`、`ChatMessage`、`LlmTaskRequest`、`TestConnectionRequest` |
| [shared/models/analytics.py](shared/models/analytics.py) | `TrendPoint`、`TrendQuery`、`TrendResult`、`Recommendation`、`RecommendationEvidence` |
| [shared/models/content.py](shared/models/content.py) | `ContentType`、`ContentStatus`、`Content`、`ContentSummary`、`SaveDraftRequest`、`ContentQuery` |
| [shared/models/course.py](shared/models/course.py) | `CourseSummary`、`Course`、`ProjectSummary`、`Project`、`ClassInfo`、`Student` |
| [shared/models/grading.py](shared/models/grading.py) | `GradeDraft`、`ConfirmScoresRequest`（后端版，备用）、`ImportResult` |
| [shared/models/impexp.py](shared/models/impexp.py) | `ImportRowIssue`、`ImportPreviewRow`、`ImportPreview`（含 `can_confirm`）、`ImportResult`、`ExcelExportRequest` |
| [shared/models/plugin.py](shared/models/plugin.py) | `ALLOWED_PERMISSIONS`、`PluginManifest`（含 `supports_course()`）、`PluginRecord` |
| [shared/models/project.py](shared/models/project.py) | `Workspace`、`Project`、`ProjectSummary`、`CreateProjectRequest`、`SetContextRequest` |
| [shared/models/question.py](shared/models/question.py) | `Question`、`QuestionSnapshot`、`Assignment`、`Submission`、`Score`、`ConfirmScoresRequest`、`WordExportRequest` 等 |
| [shared/models/requests.py](shared/models/requests.py) | `SetContextRequest`、`CreateProjectRequest`（简洁版） |
| [shared/models/task.py](shared/models/task.py) | `TaskProgress`、`TaskSummary`、`TaskHandle` |
| [shared/models/\_\_init\_\_.py](shared/models/__init__.py) | 统一 re-export（前端 Agent 最终版） |
| [shared/events/\_\_init\_\_.py](shared/events/__init__.py) | 占位（事件总线实现待后端完成） |
| [shared/services/\_\_init\_\_.py](shared/services/__init__.py) | 占位（服务协议接口待后端完成） |

> **注意**：`shared/models/project.py` 和 `shared/models/course.py` 中有重复的 `Project`/`ProjectSummary`/`Student` 定义，后续需统一——建议以 `course.py` 的版本为准，删除 `project.py` 中的重复类，或将两者合并。

---

## 已完成

- [x] `shared/` 全部模型、枚举、错误包络（前后端 Agent 协作）
- [x] `pyproject.toml` 基础配置（前端 Agent 版本，含 PySide6/pydantic）
- [x] `.gitignore`

---

## 后端 Agent 下一步（未创建）

### 第一优先：后端基础设施

```
backend/__init__.py
backend/errors.py          AppError 异常类；将 Python 异常转为 ServiceError
backend/config/
    __init__.py
    paths.py               %APPDATA%/HigherEducationTeachingAgent/ 路径服务（Windows/Mac 兼容）
    settings.py            配置 JSON 读写；API Key 遮蔽，不写日志
    logging.py             结构化日志，30 天轮换，trace_id 关联
```

### 第二优先：数据库层

```
backend/db/
    base.py                SQLAlchemy 2 DeclarativeBase + UUID 主键 mixin
    models.py              全部 ORM 模型（同架构文档 §5.2）
    session.py             engine（WAL + 外键 PRAGMA + busy timeout）+ session factory
    repositories/
        __init__.py
        project_repo.py
        course_repo.py
        question_repo.py
        assignment_repo.py
        grading_repo.py
        content_repo.py
        analytics_repo.py
        task_repo.py
        plugin_repo.py
        audit_repo.py
    migrations/
        env.py             Alembic 环境
        versions/          第一个 revision（建全表）
alembic.ini
```

### 第三优先：服务层 + ApplicationContainer

```
backend/app.py             ApplicationContainer（按顺序 DI 构造）
backend/services/
    context_service.py
    course_service.py
    class_service.py
    question_bank_service.py
    assignment_service.py
    content_service.py
    grading_service.py
    analytics_service.py
    task_service.py
    plugin_service.py
    export_service.py
    import_service.py
    demo_data_service.py
    backup_service.py
    llm_service.py
```

### 第四优先：执行层

```
backend/tasks/             可持久化任务、取消令牌（协作式）、进度更新
backend/llm/               httpx 客户端、脱敏、结构化 JSON 校验 + 一次重试
backend/grading/           单选/多选/填空规则；Python AST + 受限子进程；简答初评
backend/imports/           CSV/XLSX 学生导入；Python ZIP 作答；课程包
backend/exports/           docxtpl Word；XlsxWriter Excel（公式注入转义）
backend/plugins/           发现、清单校验、课程过滤、宿主桥接 HostServices
backend/security/          路径授权、ZIP 安全检查（目录穿越拒绝）
```

### 第五优先：测试

```
tests/__init__.py
tests/shared/              模型序列化/反序列化、枚举、ServiceError
tests/backend/
    test_db.py             ORM 约束、软删除、项目隔离
    test_migrations.py     Alembic 空库/旧库升级、只读恢复
    test_state_machines.py 作业/任务/插件/预警状态机
    test_grading.py        各题型评分 + Python AST/超时/路径穿越
    test_llm.py            DeepSeek Mock（成功/JSON 重试/限流/超时/脱敏）
    test_import.py         CSV/XLSX/ZIP 预览、编码、重复 ID
    test_export.py         Word 字段/宏拒绝；Excel 公式/注入转义
    test_plugins.py        清单校验、权限拒绝、异常隔离
```

---

## 关键约束（不可违反）

1. 服务层禁止导入 PySide6，必须能在 `pytest` 中独立启动。
2. SQLAlchemy `Session` 严格线程隔离；跨层只传 Pydantic DTO 或 ID。
3. 软删除：业务删除设 `deleted_at`，不物理删除。
4. 作业快照（`AssignmentQuestionSnapshot`）一旦写入不可被题库更新覆盖。
5. AI 结果只能先保存为草稿；正式成绩只来自 `ScoreSource.teacher_final`。
6. 任务状态机只允许文档规定的迁移；`retrying` 不是合法状态。
7. API Key 只存配置 JSON，日志/审计/诊断包永不包含。
8. 迁移失败进入只读恢复模式；启动前备份，保留最近 3 份。
9. 不实现 PPT/PPTX；不编译/运行 C 代码。
10. 真实 DeepSeek 永远不进入自动化测试；DeepSeek 相关测试全部用 Mock。

---

## 已知问题

| 问题 | 说明 |
|---|---|
| `Project`/`ProjectSummary`/`Student` 在 `course.py` 和 `project.py` 中重复定义 | 建议统一到 `course.py`，删除 `project.py` 中的重复类，或将 `project.py` 改为只保留 `Workspace` |
| `shared/errors/__init__.py` 和 `shared/enums/base.py` 中 `ErrorCode` 重复 | `errors/__init__.py` 是旧版本（使用字符串常量），`enums/base.py` 是 `StrEnum` 版本。建议删除 `errors/__init__.py`，统一用 `from shared.enums import ErrorCode` |
| `grading.py` 中 `ConfirmScoresRequest` 与 `question.py` 中同名类冲突 | `__init__.py` 已用 `question.py` 版本，`grading.py` 版本可删除 |
| `pyproject.toml` 缺少后端依赖 | 需添加：`sqlalchemy>=2.0`、`alembic>=1.13`、`httpx>=0.26`、`docxtpl>=0.16`、`openpyxl>=3.1`、`XlsxWriter>=3.1`、`chardet>=5.2`。建议加到 `[project.optional-dependencies]` 的新 `backend` 分组，不修改现有 `dependencies`。 |
| `shared/services/` 和 `shared/events/` 为空 | 服务协议接口（Protocol 类）和事件总线契约需后端 Agent 填充 |

---

## 与前端联调注意事项

- `ContextSnapshot.workspace_id` 在 `common.py` 中为必填 `UUID`，但 `requests.py` 的 `SetContextRequest` 不含它——切换上下文由后端从当前 workspace 解析。
- 事件总线的进程内实现（`EventBus`）类型定义待确认：放 `shared/events/` 还是 `backend/`？
- `TaskSummary` 没有 `created_at` 字段，前端任务中心如需排序需后端添加（向后兼容）。
- `ImportPreview.can_confirm` 是属性而非字段，JSON 序列化时不自动出现——前端需用 `error_count == 0` 判断。
