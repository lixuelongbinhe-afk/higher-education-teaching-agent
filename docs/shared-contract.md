# 共享契约（Shared Contract）

## 1. 目的与边界

本文件定义前端、应用服务层、内置插件和第三方插件之间唯一的共享契约。实现以此文件为准，具体界面布局和数据库内部实现不属于共享契约。

- 技术 ID：`HigherEducationTeachingAgent`
- 契约版本：`1.0.0`（首版开发基线）
- 数据编码：UTF-8；日期时间使用 ISO 8601，并带时区或明确使用本地时区
- 标识符：内部 ID 使用 UUID 字符串；显示编号、名称和排序号可变
- 语言：界面和 AI 输出为简体中文；枚举值、字段名和代码关键字保持英文
- 兼容原则：新增可选字段不破坏旧插件；删除或改变语义必须提升主版本

前端不得导入 ORM 或拼接 SQL，插件不得访问数据库和其他插件目录。后端可以增加内部字段，但对外返回值必须满足本文件定义的模型。

## 2. 通用约定

### 2.1 标识和时间

```json
{
  "id": "uuid",
  "project_id": "uuid",
  "created_at": "2026-09-13T12:00:00+08:00",
  "updated_at": "2026-09-13T12:00:00+08:00"
}
```

- `id` 在创建后永不复用。
- `deleted_at` 非空表示软删除；默认查询不返回软删除对象。
- 业务对象必须携带 `project_id`，工作区和全局配置除外。
- 任务、草稿和审计记录必须保存创建时的上下文快照，不能依赖当前 UI 上下文推断归属。

### 2.2 分页、排序和空值

列表接口统一接受 `page`（从 1 开始）、`page_size`（默认 50，最大 200）、`sort_by` 和 `sort_desc`。不存在的可选值使用 `null`，不使用空字符串代替未知值。

```json
{
  "items": [],
  "page": 1,
  "page_size": 50,
  "total": 0
}
```

### 2.3 错误包络

服务接口不向 UI 抛出数据库或第三方 HTTP 原始异常，统一转换为：

```json
{
  "code": "AI_AUTH_FAILED",
  "message": "模型鉴权失败，请检查 API Key。",
  "retryable": false,
  "details": {},
  "trace_id": "uuid"
}
```

固定错误码示例：

| 错误码 | 含义 | 可重试 |
|---|---|---:|
| `VALIDATION_ERROR` | 输入字段或业务规则不合法 | 否 |
| `NOT_FOUND` | 对象不存在或已删除 | 否 |
| `CONFLICT` | 版本、状态或唯一键冲突 | 否 |
| `READ_ONLY_MODE` | 数据库迁移失败后的只读恢复模式 | 否 |
| `IMPORT_PARSE_FAILED` | 文件无法解析 | 否 |
| `IMPORT_VALIDATION_FAILED` | 导入行存在阻止确认的错误 | 否 |
| `AI_NOT_CONFIGURED` | 尚未配置模型 | 否 |
| `AI_AUTH_FAILED` | API Key 或权限错误 | 否 |
| `AI_NETWORK_UNAVAILABLE` | 网络、代理或 DNS 不可用 | 是 |
| `AI_RATE_LIMITED` | 模型限流 | 是 |
| `AI_TIMEOUT` | 模型请求超时 | 是 |
| `AI_SCHEMA_INVALID` | 模型返回无法通过结构校验的 JSON | 是（最多一次） |
| `TASK_CANCELLED` | 任务被用户取消 | 否 |
| `PLUGIN_INVALID` | 插件清单或入口无效 | 否 |
| `PLUGIN_DEPENDENCY_MISSING` | 插件依赖未安装 | 否 |
| `PLUGIN_PERMISSION_DENIED` | 未获文件或能力授权 | 否 |
| `EVALUATION_TIMEOUT` | 代码评测超时 | 否 |

## 3. 枚举

### 3.1 作业和评分类

```text
QuestionType = single_choice | multiple_choice | fill_blank | short_answer | python_code
AssignmentStatus = draft | confirmed | assigned | grading | review_pending | completed | archived
ReviewStatus = pending | reviewed | confirmed | rejected
ScoreSource = objective_rule | python_evaluator | llm_draft | teacher_final
SelectionScoring = exact | partial
SubmissionPolicy = highest | latest | teacher_selected | practice_only
```

### 3.2 插件和任务类

```text
ExtensionPoint = page | generator | grader | analyzer | exporter
PluginState = built_in | installed | enabled | disabled | error | upgrading
TaskState = queued | running | paused | cancelling | cancelled | succeeded | failed | partial
TaskKind = ai_generation | grading | code_evaluation | import | export | backup | plugin_install
TaskPriority = normal | high
```

### 3.3 AI 类

```text
AiMode = general
AiStyle = stable | balanced | divergent
AiProvider = deepseek | openai_compatible
ApiAvailability = unknown | not_configured | available | unavailable | rate_limited
```

`AiMode` 决定使用哪个内置工作模式和 Skill；`AiStyle` 只决定输出风格，二者不得复用。

## 4. 核心数据模型

以下为 Pydantic v2 的语义模型。字段类型是实现约束的简写；实现时应在 `shared/models/` 中定义对应模型，并生成 JSON Schema。

### 4.1 上下文

```json
{
  "workspace_id": "uuid",
  "project_id": "uuid|null",
  "course_id": "python-functions-101",
  "course_version": "1.0.0",
  "class_id": "uuid|null"
}
```

`ContextSnapshot` 允许 `project_id` 或 `class_id` 为空。批改和学情分析在服务层拒绝缺少班级的请求。

### 4.2 课程和课程包

```json
{
  "course_id": "python-functions-101",
  "version": "1.0.0",
  "title": "Python 程序设计：函数第一课",
  "description": "面向大学一年级零基础学生",
  "language": "zh-CN",
  "topics": ["函数定义", "函数调用", "参数", "返回值"],
  "builtin": true,
  "editable": false,
  "source": "builtin"
}
```

课程包导入请求必须先通过包级 Schema 和安全检查。安全检查拒绝 `.py`、`.exe`、`.dll`、安装脚本、插件入口和超过 100 MB 的 ZIP；课程包只包含数据、提示词和资源。

### 4.3 题目、作业和快照

```json
{
  "question_id": "uuid",
  "project_id": "uuid",
  "course_id": "python-functions-101",
  "type": "single_choice",
  "display_no": "1",
  "stem": "下列哪个定义可以返回两个数的和？",
  "options": [{"key": "A", "text": "..."}],
  "answer": {"keys": ["A"]},
  "rubric": {"max_score": 10, "points": []},
  "metadata": {"knowledge_ids": ["function-return"]},
  "version": 3
}
```

作业确认时必须生成不可变的 `QuestionSnapshot`，至少复制题干、选项、答案、评分规则、课程版本和显示编号。

```json
{
  "assignment_id": "uuid",
  "title": "函数基础练习",
  "status": "confirmed",
  "submission_policy": "highest",
  "question_snapshots": ["..."],
  "context": {"project_id": "uuid", "course_id": "python-functions-101", "class_id": "uuid"}
}
```

### 4.4 学生、提交和评分

身份字段只在本地数据层使用，不进入 AI 请求：

```json
{
  "student_id": "S001",
  "display_name": "学生 1",
  "class_id": "uuid",
  "external_ref": null
}
```

```json
{
  "submission_id": "uuid",
  "assignment_id": "uuid",
  "student_id": "S001",
  "question_id": "uuid",
  "answer": "def add(a, b):\\n    return a + b",
  "submitted_at": "2026-09-13T12:00:00+08:00",
  "source_file": "S001.py"
}
```

```json
{
  "score_id": "uuid",
  "submission_id": "uuid",
  "score": 8.5,
  "max_score": 10,
  "source": "python_evaluator",
  "review_status": "pending",
  "feedback": "返回值正确，但缺少参数说明。",
  "evidence": [{"kind": "test_case", "label": "case-1", "value": "passed"}]
}
```

`teacher_final` 是唯一可以计入正式成绩走势的来源。机器初评、草稿和被拒结果必须保留但不能覆盖终评。

### 4.5 内容版本和建议

教案、知识点、课件提纲和建议统一使用草稿/版本模型：

```json
{
  "content_id": "uuid",
  "content_type": "lesson_plan | knowledge_map | outline | recommendation",
  "project_id": "uuid",
  "course_id": "python-functions-101",
  "status": "draft | published | archived",
  "version": 2,
  "title": "函数第一课教案",
  "body": {},
  "created_by": "local_teacher",
  "source_task_id": "uuid|null"
}
```

个性化建议必须带依据和生成时间，不得伪造为确定性结论：

```json
{
  "recommendation_id": "uuid",
  "scope": "student | class",
  "target_id": "S001",
  "text": "建议先复习参数与返回值，再完成两道填空题。",
  "evidence": [{"knowledge_id": "function-return", "mastery": 0.42, "sample_size": 3}],
  "source": "analytics_rule | llm_draft",
  "status": "draft | confirmed",
  "generated_at": "2026-09-13T12:00:00+08:00"
}
```

## 5. 服务接口

前端和插件只依赖协议，不依赖具体类。以下是首版最小接口；方法可以同步返回，耗时操作返回 `TaskHandle`。

```python
class ProjectService(Protocol):
    def list_projects(self) -> Page[ProjectSummary]: ...
    def create_project(self, request: CreateProjectRequest) -> Project: ...
    def get_context(self) -> ContextSnapshot: ...
    def set_context(self, request: SetContextRequest) -> ContextSnapshot: ...

class CourseService(Protocol):
    def list_courses(self, include_builtin: bool = True) -> list[CourseSummary]: ...
    def import_course(self, source: Path) -> ImportPreview: ...
    def confirm_course_import(self, preview_id: UUID) -> Course: ...

class ContentService(Protocol):
    def list_content(self, query: ContentQuery) -> Page[ContentSummary]: ...
    def save_draft(self, request: SaveDraftRequest) -> Content: ...
    def publish_version(self, content_id: UUID) -> Content: ...
    def export_word(self, request: WordExportRequest) -> TaskHandle: ...

class QuestionService(Protocol):
    def list_questions(self, query: QuestionQuery) -> Page[Question]: ...
    def save_question(self, request: SaveQuestionRequest) -> Question: ...
    def create_assignment(self, request: CreateAssignmentRequest) -> Assignment: ...
    def confirm_assignment(self, assignment_id: UUID) -> Assignment: ...

class GradingService(Protocol):
    def preview_import(self, source: Path, kind: str) -> ImportPreview: ...
    def confirm_import(self, preview_id: UUID) -> ImportResult: ...
    def grade_objective(self, assignment_id: UUID) -> TaskHandle: ...
    def grade_python(self, assignment_id: UUID) -> TaskHandle: ...
    def draft_short_answer_review(self, assignment_id: UUID) -> TaskHandle: ...
    def confirm_teacher_scores(self, request: ConfirmScoresRequest) -> int: ...

class AnalyticsService(Protocol):
    def get_trend(self, query: TrendQuery) -> TrendResult: ...
    def get_recommendations(self, query: RecommendationQuery) -> list[Recommendation]: ...

class LLMService(Protocol):
    def get_status(self) -> ApiStatus: ...
    def list_modes(self) -> list[AiModeInfo]: ...
    def test_connection(self, request: TestConnectionRequest) -> TaskHandle: ...
    def generate(self, request: LlmTaskRequest) -> TaskHandle: ...

class PluginService(Protocol):
    def list_plugins(self) -> list[PluginRecord]: ...
    def install_local(self, source: Path) -> TaskHandle: ...
    def set_enabled(self, plugin_id: str, enabled: bool) -> PluginRecord: ...
    def rollback(self, plugin_id: str) -> PluginRecord: ...

class TaskService(Protocol):
    def list_tasks(self, active_only: bool = False) -> list[TaskSummary]: ...
    def cancel(self, task_id: UUID) -> None: ...
    def resume(self, task_id: UUID) -> TaskHandle: ...
    def retry(self, task_id: UUID) -> TaskHandle: ...

class ExportService(Protocol):
    def export_excel(self, request: ExcelExportRequest) -> TaskHandle: ...
```

方法参数和返回值必须是 shared 模型；路径参数由宿主通过文件选择器获得，不允许插件自行扫描磁盘。

## 6. 任务契约

```json
{
  "task_id": "uuid",
  "kind": "ai_generation",
  "title": "生成函数第一课教案",
  "plugin_id": "builtin.lesson-plan",
  "context": {"project_id": "uuid", "course_id": "python-functions-101", "class_id": null},
  "state": "running",
  "progress": {"completed": 2, "total": 5, "unit": "items"},
  "request_count": 2,
  "retry_count": 0,
  "error": null,
  "result_ref": null
}
```

约束：

- 结果先保存为草稿，再由教师发布或确认。
- 取消只停止未开始项，已完成项保留。
- 任务上下文取启动时快照；UI 切换上下文不改变归属。
- 任务事件不携带完整答案、提示词或模型响应，只携带摘要和引用 ID。

## 7. 事件总线契约

事件是进程内异步通知，不是数据存储。事件名使用点分隔小写，负载为 JSON 可序列化的 shared 模型。

| 事件 | 负载最小字段 | 触发时机 |
|---|---|---|
| `context.changed` | `context` | 当前项目/课程/班级改变 |
| `draft.changed` | `content_id`, `version` | 草稿保存 |
| `content.published` | `content_id`, `version` | 教师发布版本 |
| `assignment.confirmed` | `assignment_id` | 作业快照确认 |
| `import.preview_ready` | `preview_id`, `row_count`, `error_count` | 导入预览完成 |
| `grading.started` | `task_id`, `assignment_id` | 批改任务开始 |
| `grading.completed` | `task_id`, `assignment_id`, `completed_count` | 批改任务完成 |
| `score.review_required` | `score_id`, `assignment_id` | 机器初评待复核 |
| `score.confirmed` | `score_id`, `assignment_id` | 教师确认终评 |
| `analytics.updated` | `project_id`, `class_id` | 统计结果更新 |
| `task.updated` | `task_id`, `state`, `progress` | 任务状态或进度改变 |
| `plugin.state_changed` | `plugin_id`, `state` | 插件启停/安装/异常 |
| `api.status_changed` | `status`, `reason_code` | AI 状态变化 |

订阅者必须幂等处理事件；收到事件后按 ID 从服务读取权威数据。插件不能通过事件调用另一个插件。

## 8. 插件清单和上下文

插件清单最小格式：

```json
{
  "schema_version": "1.0",
  "id": "example.c-language-extension",
  "name": "C 语言教学扩展",
  "version": "0.1.0",
  "entrypoint": "plugin:register",
  "api_version": "1.0",
  "builtin": false,
  "supported_courses": ["c-programming-101"],
  "extension_points": ["page", "generator", "analyzer"],
  "permissions": [],
  "dependencies": [],
  "description": "提供 C 题目生成和静态教学辅助分析。"
}
```

宿主内部可将清单中的 `id` 映射为 `plugin_id`，但 JSON 清单对外使用 `id` 和 `entrypoint`。`register(context)` 中的 `context` 只包含：

```python
class PluginContext(Protocol):
    api_version: str
    plugin_id: str
    services: ServiceRegistry       # 只暴露宿主允许的接口
    events: EventBus                # 发布/订阅 shared 事件
    storage: NamespacedStorage      # 插件私有键值数据
    files: AuthorizedFileAccess    # 教师主动授权的临时文件
    logger: SafeLogger              # 自动脱敏，不记录完整请求/答案
```

插件不得保存 API Key、导入 ORM、读写任意路径、导入其他插件或自行启动进程。

## 9. AI 请求和脱敏契约

```json
{
  "task_type": "lesson_plan",
  "provider": "deepseek",
  "model": "deepseek-chat",
  "mode": "general",
  "style": "balanced",
  "messages": [{"role": "user", "content": "...脱敏后的内容..."}],
  "response_format": "json",
  "schema_name": "LessonPlanDraft",
  "context": {"project_id": "uuid", "course_id": "python-functions-101"}
}
```

`mode` 默认是 `general`，旧前端和旧插件省略该字段时保持兼容。请求模型不提供 Skill 路径字段。

宿主根据 `mode` 从代码固定的 `BuiltinSkillRegistry` 读取随应用发布的只读 `SKILL.md`，并把内容作为第一条可信 `system` 消息。外部请求中的 `system` 消息不得覆盖内置 Skill；用户和助手消息保持原有顺序与文本。前端和插件只能调用 `list_modes()` 获取标题和说明，不能读取、编辑、注册或替换内置 Skill。

宿主在请求前移除姓名、学号、教师身份信息和 API Key；只允许非流式 `POST /chat/completions`。模型输出先过 Pydantic/JSON Schema 校验，失败最多重试一次；仍失败则保存原始草稿并返回 `AI_SCHEMA_INVALID`，不能直接写入正式版本。

## 10. 版本和变更流程

1. 任何共享模型、枚举、事件或插件 API 变更先修改本文件和对应 JSON Schema。
2. 向后兼容的新增字段必须可选并提供默认值。
3. 破坏性变更提升 `contract_version` 主版本，先通知前后端 Agent 和插件维护者。
4. 共享契约单独提交，例如 `feat(shared): define v1 service contracts`。
5. 运行契约测试：模型序列化/反序列化、未知字段策略、事件负载、旧插件加载和错误包络。

## 11. 首版验收清单

- [ ] 前端只通过服务接口访问业务数据。
- [ ] 后端所有公开服务方法使用 shared 模型。
- [ ] 插件可在无 AI 配置时加载页面，但 AI 操作显示明确禁用原因。
- [ ] 题目快照、机器初评、教师终评和成绩走势可追溯。
- [ ] 事件只携带摘要，数据库是权威数据源。
- [ ] C 插件按 `api_version=1.0` 可发现、安装、启停和卸载/回滚。
- [ ] 真实 DeepSeek 不进入自动化测试。
