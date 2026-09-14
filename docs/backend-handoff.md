# 后端技术交接文档

## 1. 文档目的

本文档把“高校教学智能体”首版的后端职责、数据边界、服务接口和验收要求交给实现 Agent。这里的“后端”是与 PySide6 前端运行在同一 Python 进程中的应用服务层，不是独立 HTTP 服务。

实现前必须同时阅读：

1. `docs/architecture.md`；
2. `docs/shared-contract.md`（创建后以其中的模型、枚举和事件为唯一共享契约）；
3. 本文档；
4. 仓库根目录的 `AGENTS.md`（如存在）。

若实现与这些文档冲突，先保留现有用户改动，记录冲突并让共享契约决定前后端边界；不要私自发明第二套模型。

## 2. 已确定的产品边界

### 2.1 首版必须支持

- Windows 10/11 64 位，Python 3.12 运行时，单机单用户、只做教师端。
- 一个 SQLite 数据库承载多个项目；默认自动创建工作区和项目。
- PySide6 前端通过 Python 服务接口访问后端；前端不能直接访问 ORM 或数据库文件。
- 内置课程：Python 函数第一课、大学语文、C 程序设计。内置课程不需要导入。
- 默认插件：备课教案、课件提纲、知识点梳理、组卷出题、作业批改、学情分析。
- DeepSeek 为默认模型，统一使用非流式 OpenAI 兼容 `POST /chat/completions`；高级选项允许自定义兼容地址、模型和代理。
- 所有 AI 结果先保存为草稿；机器初评不能直接成为正式成绩，必须经过教师终评确认。
- Python 代码题支持 `.py`、AST 检查和受限子进程评测；这是可信教学作业评测，不是系统级沙箱。
- Word `.docx`（`docxtpl`）和 Excel `.xlsx`（`openpyxl` 导入、`XlsxWriter` 导出）；不实现 PPT/PPTX。
- 所有生成、批改、代码评测、Word/Excel 导出都通过任务服务进入后台任务中心。

### 2.2 明确不做

- 不做学生端、账号、云同步、LMS/教务对接、在线插件市场、自动更新和自动遥测。
- 不做本地模型、Ollama/LM Studio/GGUF、Responses API、Anthropic 协议、SSE 流式、多模态、音频或 OCR。
- 不安装 GCC，不编译或运行 C 代码；C 插件只做静态教学规则分析。
- 不自动联网下载插件依赖；首版依赖只接受本地 `.whl`。
- 不把离线缓存、规则模板或错误文本伪装成 AI 结果。

## 3. 运行时和目录边界

建议目录（可按实际仓库调整，但需在提交说明中记录）：

```text
backend/
├── app.py                 # 服务容器、启动和关闭
├── config/                # 配置/路径适配器
├── db/
│   ├── base.py            # SQLAlchemy DeclarativeBase
│   ├── models.py          # ORM 模型
│   ├── session.py         # engine、session factory、事务
│   ├── repositories/      # 持久化细节
│   └── migrations/        # Alembic 环境和版本
├── services/              # 面向前端/插件的应用服务
├── llm/                   # OpenAI-compatible 客户端、脱敏和结构化解析
├── tasks/                 # 可持久化任务、取消、重试和进度
├── grading/               # 客观题、简答初评、Python 评测
├── imports/               # CSV/XLSX/作答/课程包解析
├── exports/               # Word/Excel 导出
├── plugins/               # 插件发现、安装、依赖和桥接
├── security/              # 路径授权、密钥、输入限制
└── errors.py              # 类型化错误和用户消息
shared/                    # 前后端和插件唯一共享模型/枚举/事件
```

后端不得依赖 PySide6 控件、窗口对象或全局 UI 状态。服务可以在主线程被同步调用；耗时服务由前端交给 `QThreadPool/QRunnable`，后端本身不以 `asyncio` 为主架构，也不启动本地 HTTP 服务器。

## 4. 启动、关闭和服务容器

`ApplicationContainer`（名称可调整）负责按顺序构造：路径/配置 → 数据库引擎 → 迁移检查 → 仓储 → 领域服务 → 插件注册表 → 任务服务 → 事件总线。服务之间通过构造函数注入依赖，不使用隐式单例。

启动要求：

1. 解析用户数据目录（Windows 默认 `%APPDATA%\\HigherEducationTeachingAgent\\`），程序安装目录只读。
2. 初始化配置 JSON、日志和备份目录；API Key 不写日志。
3. 在任何写操作前执行 Alembic 迁移检查；启动前自动备份数据库，默认保留最近 3 份。
4. 迁移失败时进入只读恢复模式：允许查询、导出已有数据和导出诊断包；禁止写入、安装插件和加载演示数据。不得删除或重建数据库。
5. 没有工作区时创建默认工作区；不要把演示数据自动混入真实项目。
6. 扫描内置插件和已安装插件；单个插件失败只记录健康状态，不阻止主程序启动。
7. 正常关闭时先让任务服务停止接收新任务，等待/取消由前端决定，再关闭线程资源和数据库连接。

应用退出后不恢复未保存编辑、未完成导入或网络请求；只恢复上次有效的项目/课程/班级等上下文（由配置服务保存）。

## 5. 数据模型和持久化

### 5.1 层级和追溯

```text
工作区
└── 项目
    ├── 课程版本
    ├── 班级 ── 学生
    ├── 题库 ── 题目
    ├── 作业 ── 题目快照 ── 提交/作答/机器初评/教师终评
    ├── 教案、知识点、课件提纲版本
    ├── 学情统计和预警
    └── 审计记录
```

核心业务表必须带 `project_id`（工作区、课程模板等全局表除外），并建立外键、唯一约束和必要索引。每个实体使用稳定的内部 UUID/字符串 ID；显示编号（例如题号）可修改。

### 5.2 建议实体

至少实现以下实体（最终字段以 `shared/` 契约为准）：

- `Workspace`：名称、当前项目、创建/更新时间。
- `Project`：工作区、名称、描述、软删除标记。
- `Course`/`CourseVersion`：课程 ID、版本、来源（内置/导入）、内容摘要、启用状态。
- `Class`/`Student`：班级和学生；姓名、学号仅本地保存，学号在项目/班级范围内唯一。
- `Question`/`QuestionBank`：题型、题干、选项、答案、解析、分值、知识点、难度、评分量规、版本。
- `Assignment`/`AssignmentQuestionSnapshot`：作业设置、状态、确认时间；确认时复制题干、答案、分值、评分规则和知识点。
- `Submission`/`Answer`：学生、作业、题目快照、原始答案引用/脱敏摘要、提交时间、提交序号。
- `MachineGrade`/`TeacherGrade`：机器分、依据、置信度、教师终分、教师备注、确认人和确认时间。
- `ContentDocument`/`ContentVersion`：教案、知识点、课件提纲的草稿/版本和来源。
- `AnalyticsSnapshot`/`Alert`：统计结果、触发依据、处理状态、备注；不覆盖原始成绩。
- `TaskRecord`/`TaskItem`：任务类型、启动上下文快照、状态、进度、请求数、重试数、错误摘要和结果引用。
- `PluginRecord`/`PluginSetting`：清单、版本、API 版本、权限、课程匹配、依赖、启停和健康状态。
- `AuditRecord`：谁在何时对哪个资源执行了什么动作、结果和摘要。

可变长字段（选项、评分量规、结构化 AI 草稿、趋势点等）可使用 SQLite JSON 文本列，但写入前必须经 Pydantic 校验；关键检索字段仍使用普通列，不把整套业务对象仅塞入一个 JSON blob。

### 5.3 约束、删除和并发

- 所有表包含 UTC `created_at`/`updated_at`；界面展示时转换为本地时间并保留时区语义。
- 业务删除默认软删除（`deleted_at` 或等价字段）；查询默认排除已删除项，恢复由显式服务完成。
- 作业确认后的题目快照不可被题库更新覆盖；已确认终评和审计记录不可静默修改。
- 同一数据库写入采用短事务；启用 SQLite WAL、合理 busy timeout 和外键约束。
- 一个 SQLAlchemy `Session` 只能在一个线程使用。任务线程创建自己的 session，任务结束提交/回滚并关闭；禁止跨线程传递 ORM 实例，跨层传递 Pydantic DTO/ID。
- 对确认成绩、作业状态迁移、插件升级等关键写操作使用乐观版本号或条件更新，避免并发覆盖。

## 6. SQLAlchemy、仓储和事务

- 使用 SQLAlchemy 2 typed declarative mapping 和显式 `select()`；禁止在前端、插件或模板中拼接 SQL。
- Repository 只负责查询/持久化，不承载跨聚合业务规则；Application Service 负责授权、状态机、事务边界和事件发布。
- 每个公开服务方法明确“读/写、事务、返回 DTO、可能错误”。写方法使用 Unit of Work/事务上下文，失败整体回滚。
- 不把懒加载 ORM 对象返回 UI；提交事务后转换为不可变 Pydantic DTO。
- 统计查询优先在数据库聚合，避免把全班答案一次性加载到内存；导出和批量任务分块读取。
- 数据库时间、分页、排序和过滤由后端统一处理，防止前端拼接条件造成不一致。

## 7. Alembic 迁移和备份恢复

迁移规则：

- 所有 schema 变化必须有 Alembic revision，revision 消息说明影响和回滚策略。
- 启动时比较当前 revision 与代码期望 revision；禁止自动执行破坏性降级。
- 新增列先允许空/默认，再在后续 revision 填充和收紧约束；SQLite 不支持的 ALTER 操作使用 Alembic 受控重建表并备份。
- 迁移前复制带时间戳的数据库备份；只保留最近 3 份，清理前确保至少保留一份可恢复备份。
- 迁移异常进入只读恢复模式，错误中显示备份位置和可执行的导出诊断路径。
- 恢复操作必须由教师显式选择备份文件并二次确认；不覆盖原库，先复制到新文件并校验。

测试中使用临时 SQLite 文件和全量迁移（不是直接 `create_all` 代替迁移），并覆盖空库、旧版本库和迁移失败路径。

## 8. Pydantic v2、JSON Schema 和共享契约

`shared/` 是唯一跨边界类型源。后端可有内部 ORM/值对象，但对前端、任务、插件暴露的请求/响应必须是共享 Pydantic v2 模型或明确的结果对象。

约定：

- 所有外部输入先 `model_validate`；禁止把未校验的字典直接写库或交给插件/模型。
- 为课程包、题目、作业快照、评分结果、任务事件、插件清单和导入预览生成 JSON Schema；Schema 带 `schema_version`，兼容变更遵循向后兼容优先。
- 枚举使用稳定字符串值，不把 Python 枚举序号持久化。
- API/服务错误使用统一 `ErrorEnvelope`（`code`、用户可读 `message`、`details`、`retryable`、`trace_id`）；UI 不解析异常堆栈。
- 日期使用 ISO 8601；分数使用明确的非负十进制/整数规则，避免二进制浮点累积误差。
- 结构化 AI 结果校验失败时保留原始草稿文本和校验错误，自动重试一次；失败结果不能直接进入正式内容或成绩。

建议的服务结果形态：

```text
ServiceResult[T]
  data: T | None
  error: ErrorEnvelope | None
  warnings: list[WarningItem]
```

也可使用受控异常在服务内部传播，但跨前端边界必须转换成上述可展示结构。

## 9. 应用服务接口

以下是职责和最小能力，不强制类名；实现后应在 `shared-contract.md` 或代码类型中固定签名。

### 9.1 上下文和课程

- `ContextService.list_projects/list_courses/list_classes(...)`
- `ContextService.switch_context(...)`：校验实体存在、课程版本可用和班级要求；返回新的上下文快照。未保存草稿检查由前端发起，后端保证任务使用启动时快照。
- `CourseService.import_course(path, preview_only=True)`：只接受文件夹/ZIP，100 MB 上限，校验 `course.json` Schema，拒绝 `.py/.exe/.dll/` 安装脚本和插件入口。
- `CourseService.install_builtin/list_versions/clone_to_project(...)`：内置课程只读，复制后可编辑。

### 9.2 班级、学生和题库

- `ClassService.import_students(...)`：CSV/XLSX 解析、预览、错误/警告行和重复学号检查；确认前不写正式表。
- `QuestionBankService.create/update/list/version(...)`：支持单选、多选、填空、简答、编程；稳定题目 ID，版本可追溯。
- `AssignmentService.draft/validate/confirm/publish/archive(...)`：确认时创建题目快照；状态只按允许的状态机迁移。

### 9.3 内容和 AI 草稿

- `ContentService.create_draft/update_draft/save_version/list_versions/restore(...)`：适用于教案、知识点、课件提纲；自动保存只更新草稿，手动保存才生成正式版本。
- `LLMService.generate_structured(request, schema, context)`：统一脱敏、隐私确认、请求、JSON 校验、重试和草稿保存；插件不能自行读取 Key 或请求网络。

### 9.4 导入、提交和批改

- `ImportService.preview_students/preview_answers/preview_python_zip(...)`：选择→解析→可编辑预览→校验→确认；原文件不修改。Python ZIP 只接受 `.py`，文件名映射学生 ID，保留多次提交。
- `SubmissionService.confirm_import(...)`：重复学生 ID 阻止确认；提交内容进入作业/题目快照关联。
- `GradingService.grade_objective(...)`：单选完全匹配；多选按作业规则部分得分；填空支持多个可接受答案、大小写/空格/全半角规则。
- `GradingService.evaluate_python(...)`：进入受限评测任务，结果含测试用例、结构检查、超时/输出限制和评分分项。
- `GradingService.machine_grade_short_answer(...)`：仅产生机器初评（评分点、理由、置信度），不写正式成绩。
- `GradingService.review/update_teacher_grade/confirm_final(...)`：教师复核后写入终评；只有确认终评进入正式成绩和趋势统计。

### 9.5 学情、任务和导出

- `AnalyticsService.aggregate(...)`：按班级/学生/作业/知识点聚合平均分、得分率、趋势点、薄弱点和预警；读取终评，不把机器初评当正式成绩。
- `AnalyticsService.update_alert(...)`：待处理、已关注、已解决、误报和备注，不改原始成绩。
- `TaskService.submit/get/pause/resume/cancel/retry/list(...)`：见第 10 节。
- `ExportService.preview_word/submit_word_export(...)`：`docxtpl`、无宏 `.docx`，字段缺失只提醒；不覆盖原模板。
- `ExportService.preview_excel/submit_excel_export(...)`：XLSX 导出包含成绩、班级统计、知识点、建议和趋势图；默认不包含原始答案、代码和内部备注。

### 9.6 插件、演示和恢复

- `PluginService.list/install/enable/disable/upgrade/rollback/uninstall(...)`：本地 ZIP/`.whl` 依赖和权限确认，默认插件不可卸载，只能停用。
- `DemoDataService.load/reset/clear(...)`：显式创建独立演示项目，二次确认影响范围；不污染教师真实项目。
- `BackupService.list/create/restore_to_copy/export_diagnostics(...)`：诊断包默认脱敏、教师主动导出、不上传。

## 10. 任务中心和线程模型

### 10.1 生命周期

统一任务状态（以 `shared-contract.md` 的 `TaskState` 为准）：

```text
queued → running → succeeded
                 ↘ failed
                 ↘ cancelled
                 ↘ partial
```

任务也可进入 `paused` 或 `cancelling`；重试操作创建/恢复一个符合共享枚举的任务，不额外持久化未约定的 `retrying` 状态。每个任务保存：任务 ID、类型、插件 ID、项目/课程/班级启动快照、创建者、进度、总项数、已完成项、成功/失败数、请求数、重试数、错误摘要、结果引用和时间戳。

### 10.2 执行规则

- 前端使用 `QThreadPool/QRunnable` 调用任务服务；后端任务逻辑与 Qt 解耦，可在无 UI 的测试中运行。
- 数据库写入短事务；每个批量项成功即保存草稿，取消时停止未开始项并保留已完成项。
- 默认 AI 并发数 3；请求超时、重试次数和最大请求数可配置并设上限。
- 任务必须幂等：重试不会重复创建同一正式成绩/版本；使用 task/item ID 或幂等键去重。
- 任务开始时固定上下文快照，之后切换项目/课程/班级不改变归属。
- 任务暂停/取消使用协作式取消令牌；不能强杀正在提交事务的线程。退出应用前由前端提示等待、取消或退出。
- 任务事件只作通知，数据库 `TaskRecord` 是权威来源；事件丢失后可重新查询恢复 UI。

## 11. DeepSeek / OpenAI 兼容 AI 服务

### 11.1 配置和连接

- 只保存一个当前模型配置：服务类型、Base URL、模型名、API Key、代理和风格（稳定/平衡/发散）。
- 默认 DeepSeek、默认模型 `deepseek-chat`，Base URL 预填；公网地址必须 HTTPS。仅教师明确开启时允许 `http://localhost`。
- 配置保存在本机 JSON；界面遮挡 Key，日志、审计和诊断包不得包含 Key。
- 启动只检查配置状态，不自动请求；“测试连接”由教师主动触发。
- 首版只发非流式 `POST /chat/completions`，不支持 Responses、Anthropic、SSE、工具调用或多模态。

### 11.2 请求、隐私和不可信内容

- `LLMService` 是唯一网络出口；插件和前端不能直接使用 HTTP 客户端或读取 Key。
- 姓名、学号、教师身份信息、API Key 永不发送；学生答案、代码和外部资料发送前按任务需要脱敏并显示摘要/可展开预览。
- 所有外部资料、题干、学生答案和代码都当作不可信内容，放在明确的用户数据区，不能覆盖系统提示、改变评分规则或触发工具。
- 不保存完整请求、完整响应或完整提示词；任务日志只记录模型、耗时、token（若接口返回）、请求数和脱敏摘要。
- 首次使用每类 AI 功能显示一次隐私确认；以后每次任务仍显示本次发送范围。

### 11.3 结构化结果和错误

- 结构化任务要求模型输出 JSON，使用 Pydantic/JSON Schema 校验；失败自动重试一次（修复格式提示不得把不可信内容提升为指令）。
- 网络/代理、未配置、无效 Key、限流、超时、协议错误和结构校验错误使用不同稳定错误码；标记 `retryable`。
- AI 不可用时软件仍可启动，历史数据、统计和无 AI 导出继续可用；AI 按钮返回可执行提醒，不生成离线伪造结果。
- 遵守系统代理和可选自定义代理；限制响应大小、请求超时和重试退避。

## 12. 评分和代码评测

### 12.1 题型

- 单选：答案完全匹配。
- 多选：按题目评分规则部分得分，明确处理漏选/错选。
- 填空：多个可接受答案；可配置大小写、空格、全半角规范化。
- 简答：机器只按结构化评分点初评，保存理由和置信度；教师可逐条修改并确认。
- 编程：快照中保存测试用例、分值、结构要求和安全策略。

### 12.2 Python 评测

1. 只接受 `.py`；拒绝 `.ipynb`、可执行文件和未知扩展名。
2. 在每个任务项的独立临时目录写入提交文件；路径由宿主生成，不信任 ZIP 内路径，防止目录穿越。
3. 先做 AST 检查，再启动独立 Python 子进程执行受控测试。
4. 默认禁止 `import`、文件读写、网络、进程、`eval`、`exec`、反射和系统命令；限制运行时间、输出长度、内存/输入规模（能可靠实施的项才启用）。
5. 捕获超时、语法错误、运行时错误、违规节点、非预期输出和测试失败；结果只返回结构化评测信息。
6. 默认评分：测试用例正确性 70、函数定义/参数/返回值 20、可读性和规范 10；规则可由课程包配置但不得超出安全边界。
7. 首次使用前要求教师确认安全提示。明确说明这不是系统级沙箱，不能评测不可信恶意代码；后端不执行 C 代码。

评测器必须可独立单元测试；不要在测试或 CI 中执行未经固定夹具的用户代码。

## 13. 导入、课程包和导出

### 13.1 导入

- 学生名单支持手动添加、CSV、XLSX；CSV 默认 UTF-8 with BOM，也兼容 UTF-8/GBK；可选逗号、分号或制表符。
- 作答导入统一字段：`assignment_id`、`student_id`、`question_id`、`answer`、`submitted_at`。
- 所有文件流程为：选择→解析→可编辑预览→校验→确认写入/取消；原文件不修改。
- 错误行必须修正后才能确认；重复学生 ID 阻止确认；警告必须显式展示。
- 课程包可用文件夹或 ZIP，最大 100 MB；UTF-8 数据文件；校验 `course.json` Schema；禁止代码、安装脚本和插件入口。

### 13.2 Word

- 只接受/生成无宏 `.docx`；拒绝 `.docm`、`.dotm`。
- `docxtpl` 支持普通字段、列表、重复题目区块和简单表格；缺少字段只给可读提醒并允许回到映射，不覆盖模板。
- 内置教案、知识点、组卷模板；教师可主动导入自定义模板。输出路径必须由教师选择。

### 13.3 Excel

- `openpyxl` 解析导入，`XlsxWriter` 生成导出；可选择工作表。
- 默认工作表包含成绩、班级统计、知识点、个性化建议和基础趋势图；统计同时保存结果值和 Excel 公式。
- 默认不导出学生原始答案、代码和内部备注；需要时必须有明确选项。
- 所有文本字段做 Excel 公式注入转义（特别是 `=`, `+`, `-`, `@` 开头）。不覆盖已有文件，冲突时提示另存。

## 14. 插件宿主桥接

- 插件是独立 Python 包，含 `plugin.json`、`plugin.py`、`README.md`，入口为 `register(context)`；扩展点为 `page`、`generator`、`grader`、`analyzer`、`exporter`。
- 插件只能使用宿主注入的服务代理、只读共享模型、事件总线和命名空间存储；禁止导入另一个插件、访问其目录/数据库、直接发网络请求或读取 API Key。
- 宿主负责课程匹配、生命周期、页面工厂、权限、依赖、健康状态和异常隔离。插件异常标记为共享契约中的 `error` 状态并记录脱敏诊断，可停用，不得拖垮主程序。
- 事件总线是进程内异步通知；事件不是事实来源，插件需通过宿主服务读取最新数据。
- 默认禁止子进程、系统命令、外部编译器和磁盘扫描；文件访问仅限教师主动选择且由宿主授予的临时路径。
- 安装采用可信模式，不宣称安全沙箱。手动安装本地 ZIP；ZIP 内 `.whl` 只能安装到软件专属受控目录，用户点击“安装依赖”后才执行，不联网下载。
- 默认插件不可卸载，只能停用；升级前备份，失败自动回滚。C 插件随发布物提供但默认未安装，安装后仅增加 C 题目生成、结构检查和常见错误分析。

后端提供宿主桥接对象，不向插件暴露 ORM Session、原始文件系统根目录或内部密钥。例如：`HostServices.content`、`HostServices.grading`、`HostServices.llm`、`HostServices.tasks`、`HostServices.storage`。具体类型以 `shared/` 契约为准。

## 15. 安全、错误处理和日志

- 用户数据放 `%APPDATA%` 下的受控目录，校验路径、ZIP 解压路径和模板路径，拒绝目录穿越和符号链接绕过（目标平台可检测时）。
- 默认不自动上传任何数据；网络仅用于教师主动发起的模型测试/任务。
- 记录结构化本地日志，默认保留 30 天并轮换；日志只写任务 ID、插件 ID、错误码、耗时和脱敏摘要，不写 Key、完整答案、代码、完整 prompt/response。
- 每个服务请求/任务有 `trace_id`，错误堆栈仅在本地诊断日志；用户界面显示稳定错误码、原因和下一步。
- 错误分类至少包括：验证失败、资源不存在、状态冲突、迁移失败、文件格式/大小、权限/路径、插件故障、模型未配置、认证失败、网络/代理、限流、超时、协议/Schema、评测违规、内部未知错误。
- 可恢复错误使用重试/继续；不可恢复错误保留输入预览和草稿，不自动丢弃；事务错误必须回滚。
- 数据库、插件、AI 和导出故障相互隔离：单项失败不使主窗口或其他项目不可用。

## 16. 测试和验收

### 16.1 自动化

使用 `pytest`，测试不调用真实 DeepSeek，不把 API Key 放入代码、夹具或日志。至少覆盖：

- Alembic 从空库和旧版本升级、迁移失败只读模式、备份保留/恢复副本；
- ORM 约束、软删除、项目隔离、题目快照不可变、成绩终评追溯和事务回滚；
- Pydantic/JSON Schema 合法/非法输入、版本兼容和统一错误 envelope；
- 所有状态机（作业、任务、插件、预警）合法/非法迁移；
- 任务成功、失败、取消、暂停/继续、重试、部分完成、幂等和上下文快照；
- Mock 的 DeepSeek 成功、JSON 重试、未配置、无效 Key、限流、超时、代理和隐私脱敏；
- 单选、多选、填空、简答初评/终评和 Python AST/超时/输出限制；
- CSV/XLSX/ZIP 预览、编码/分隔符、错误行、重复 ID、目录穿越和取消确认；
- Word 字段/重复区块、宏文件拒绝；Excel 公式、图表、注入转义和默认隐私字段；
- 插件发现、课程过滤、依赖安装确认、权限拒绝、异常隔离、升级回滚和宿主桥接禁止越界；
- 统计趋势只读终评、预警处理不改原始成绩和建议依据。

默认命令（按仓库实际配置补充）：

```bash
python -m pytest tests/backend
python -m pytest
```

### 16.2 手动联调/验收

在真实 Windows 10/11 64 位打包环境验证：首次启动迁移和引导、API 跳过/主动测试、Python 演示数据主线、六个插件服务调用、任务取消/继续、Word/Excel 输出、模型不可用时历史数据可用、手动安装 C 插件和数据库恢复。不得把 PPT、C 编译或真实 API 调用列为通过条件。

## 17. Windows 打包注意事项

- 目标为 Python 3.12 64 位；PyInstaller 文件夹模式 + Inno Setup 安装包，同时提供便携版。
- 将 Alembic 迁移、内置课程、Word 模板、默认插件和 C ZIP 作为只读资源打包；运行时数据从路径服务获取。
- 不假设安装目录可写，不要求用户安装 Python、Office、GCC、Docker；用户数据和插件依赖写入 `%APPDATA%` 受控目录。
- 首次启动和升级时验证迁移资源存在；打包后运行一遍“空库→迁移→演示数据→导出”冒烟测试。
- 记录 PyInstaller hidden imports（SQLAlchemy、Alembic、docxtpl、openpyxl、XlsxWriter、PySide6 等）和资源清单，避免只在开发环境可运行。

## 18. 后端完成定义

只有同时满足以下条件才报告后端完成：

1. 服务容器可在无 UI 的测试进程中启动；数据库迁移、备份和只读恢复可验证。
2. 前端只通过共享 Pydantic 契约调用服务；无直接 ORM/SQL 越界。
3. 六个默认插件的最小服务流程、Python 课程评分、演示数据、Word/Excel 和任务中心接口可走通。
4. AI 结果、机器初评、终评、快照和审计可追溯；模型/插件失败不会伪造结果或拖垮主程序。
5. pytest 通过，真实模型未被测试调用；Windows 打包冒烟记录已完成或明确列出阻塞项。
6. 无 PPT/PPTX 实现、无 C 编译运行、无自动联网依赖安装；未完成项、风险和 shared 契约差异均已记录。

## 19. Git 协作边界

- 开始和结束都执行 `git status --short --branch`、`git diff --stat` 和定向 `git diff`；不要使用 `git add .`、`git clean`、`reset --hard` 或覆盖其他 Agent 的未提交修改。
- 后端使用功能分支（例如 `feature/backend-services`），不直接在 `main` 上开发。
- 每个独立可回滚功能且测试通过后单独提交，使用 Conventional Commits，例如：

```text
feat(backend): add sqlite repositories and migrations
feat(backend): add task service and cancellation
feat(backend): add deepseek compatible client
test(backend): cover grading and import validation
```

- `shared/` 契约改动必须单独提交，在提交说明中列出兼容影响并通知前端 Agent；不得复制私有模型绕开契约。
- 只修改后端、必要共享契约、后端测试和明确授权的文档；提交前列出新增/修改文件、测试命令、已知风险和待联调项。
