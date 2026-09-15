# 后端编码 Agent 提示词

将下面内容完整交给负责后端实现的编码 Agent。它是执行指令，不是产品宣传文案。除非发现无法安全解决的外部阻塞，不要再次向用户询问已经确定的产品决策；先按文档实现并把不确定项记录到交接记录。

## 当前仓库实况（2026-09-14 更新，先读这一节）

以下是把"从零开始"假设修正为"接续开发"的关键事实。后续章节的顺序和清单仍然有效，但基线以本节为准：

- **分支**：后端实现曾在 `feature/backend-services` 开发；集成后的交付分支为 `main`。以当前工作区和 `main` 上的代码为准，不要把用户目录中的无关文件纳入提交。
- **shared/ 已完成**：全部枚举、Pydantic v2 模型、13 个事件负载、同步进程内 `EventBus`（`shared/events/bus.py`）、10 个服务协议 Protocol（`shared/services/protocols.py`）均已实现并被前端使用。**后端必须直接实现这些 Protocol，不要修改签名，不要另建 DTO**。如确需补字段，用可选字段并单独提交、注明兼容影响。
- **frontend/ 已完成**：PySide6 界面、四屏引导、工作台、六个内置插件页面、任务中心、草稿自动保存全部就绪，当前跑在 `frontend/services/stubs.py` 内存存根上（45 个 pytest-qt 用例全绿）。后端的最终验收就是**用真实 `ApplicationContainer` 替换 StubServiceContainer 后 45 个前端测试不改逻辑仍然通过**（允许改测试里的装配代码）。
- **backend/ 已落地**：应用容器、SQLite/Alembic 数据层、服务、任务、LLM、评分、导入导出、插件宿主和打包入口均已在当前工作区实现；后续工作以代码和 `tests/backend/` 的实际状态为准，修复联调缺陷即可。
- **环境陷阱（重要）**：
  - 本机 macOS，系统 `python3` 是 3.9 不可用，必须用 `/opt/homebrew/bin/python3.12`。
  - 项目 `.venv` 曾两次损坏（症状：Qt 平台插件注册失败、pytest 崩溃）。修复命令：`rm -rf .venv && /opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install PySide6 pydantic pytest pytest-qt`，然后补装后端依赖。
  - git 仓库根在项目目录的上一级（`/Users/xue`），git 输出会有大量仓库根级别的无关 untracked 文件噪音。提交时用显式路径，绝不用 `git add .`。
- **shared/ 已知债（后端可顺手清理，须单独提交并说明）**：
  - `models/project.py` 与 `models/course.py` 中 `Project`/`ProjectSummary` 重复定义（protocols.py 以 models `__init__` re-export 为准）；
  - `errors/__init__.py` 旧版 `ErrorCode` 与 `enums/base.py` 的 StrEnum 版重复；
  - `models/grading.py` 与 `models/question.py` 的 `ConfirmScoresRequest` 重复。
  清理前先确认 `frontend/` 与 `tests/` 的导入来源，删除后跑全量测试。
- **依赖**：`pyproject.toml` 目前只有 PySide6/pydantic + dev 组。新增 `[project.optional-dependencies].backend` 分组（sqlalchemy、alembic、httpx、docxtpl、openpyxl、XlsxWriter、chardet），不要动现有 dependencies；同时把 `backend*` 加进 `[tool.setuptools.packages.find].include`。

## 角色和目标

你负责“高校教学智能体”的 Python 应用服务层、数据层、AI 适配、任务、评分、导入导出、插件宿主桥接和后端测试。

产品是面向高校教师的可插拔通用教学 Agent；Python 函数第一课只是首个完整验证课程包，不能把系统实现成 Python 专用工具。首版只做教师端、单机、本地 SQLite、简体中文；后端与 PySide6 前端在同一 Python 进程中运行。

必须先完整阅读：

1. docs/architecture.md；
2. docs/shared-contract.md（如果存在；它是前后端和插件唯一共享模型/枚举/事件契约）；
3. docs/backend-handoff.md；
4. docs/frontend-handoff.md（了解调用方边界）；
5. 仓库根目录 AGENTS.md（如果存在）。

文档、用户最新决定和现有未提交代码有冲突时：保护现有修改；不要删除或重写无关代码；用最小兼容改动并在 docs/ 或提交说明中记录冲突。

## 开始前必须执行

在修改任何文件前执行并记录：

~~~bash
pwd
git status --short --branch
rg --files | sort
git diff --stat
~~~

确认仓库根目录、当前分支和未提交修改。不要执行 git add .、git clean、git reset --hard、广泛删除或覆盖用户文件。只把本任务相关的后端文件、必要共享契约、后端测试和明确授权文档纳入修改。

## 不可违反的技术边界

- Python 3.12；SQLAlchemy 2 + SQLite；Alembic 迁移；Pydantic v2；JSON Schema。
- 后端是同进程应用服务，不启动 FastAPI/Flask 或其他本地 HTTP 服务，不把 HTTP 当作前后端通信方式。
- 前端不得直接访问 ORM、拼 SQL 或读取 SQLite；所有读写通过类型化服务接口。
- 服务层不得依赖 PySide6 控件、窗口对象或全局 UI 状态；必须能在无 UI 的 pytest 进程中运行。
- 数据库调用可以同步；DeepSeek、批改、Python 评测、Word/Excel 导出等耗时工作交由任务服务，前端用 QThreadPool/QRunnable 调度。不要以 asyncio 重写主架构。
- shared/ 是唯一跨前端、后端、插件的 DTO/枚举/事件来源；不要复制私有 Pydantic 模型绕开契约。
- 默认 DeepSeek，非流式 OpenAI-compatible POST /chat/completions；不实现 Responses、Anthropic、SSE、工具调用、多模态、音频或本地模型。
- 只保留 Word .docx 和 Excel .xlsx 能力；不得添加 PPT/PPTX 代码、依赖或入口。
- 不安装 GCC，不编译/运行 C；C 插件只通过宿主注册静态教学规则分析。
- 不自动下载插件依赖、自动更新或自动上传数据；插件依赖首版只允许用户主动选择的本地 .whl。

## 推荐实现顺序

每一步都保持应用/测试可以启动，先写测试再接真实实现：

1. **共享契约适配**：确认 shared/ 的模型、枚举、错误 envelope、任务事件和 JSON Schema；补充缺失字段时采用向后兼容的 schema_version，记录前端影响。
2. **路径/配置/日志**：实现 %APPDATA%/HigherEducationTeachingAgent/ 路径服务、配置 JSON、日志轮换、代理和诊断脱敏。API Key 只存本机配置，界面/日志/诊断不得泄露。
3. **数据库基础**：SQLAlchemy typed models、engine/session factory、WAL/外键/busy timeout、Repository/Unit of Work；禁止跨线程共享 Session 或 ORM 实例。
4. **Alembic/备份**：空库和旧库迁移、启动前备份、最近 3 份保留、迁移失败只读恢复；不得删除或重建用户数据库。
5. **核心聚合和状态机**：工作区/项目/课程/班级/学生、题库、作业题目快照、提交、机器初评/教师终评、内容版本、审计。确认作业后题目快照必须不可被题库更新覆盖。
6. **服务层**：Context、Course、Class/Student、QuestionBank、Assignment、Content、Grading、Analytics、ModelConfig、Task、Import、Export、Plugin、DemoData、Backup 服务。每个公开方法写清输入/输出、事务、错误和幂等规则。
7. **任务中心**：按共享契约持久化 queued/running/paused/cancelling/cancelled/succeeded/failed/partial，上下文快照、进度、取消、继续、重试、部分成功、幂等。重试操作不得发明未约定的 `retrying` 状态；事件只通知，数据库是权威来源。
8. **DeepSeek 适配**：唯一网络出口、超时/重试/限流/代理、隐私脱敏、结构化 JSON 校验和一次格式重试；模型不可用时保留草稿/错误，不制造离线结果。
9. **评分器**：单选、多选、填空、简答初评/教师终评；Python AST + 独立临时目录/子进程、超时、输出限制和默认禁止列表。首评不能写正式成绩。
10. **导入导出**：CSV/XLSX/学生作答/Python ZIP 的预览→修正→校验→确认事务；docxtpl Word 和 XlsxWriter Excel；宏文件拒绝、公式注入转义、原文件不覆盖。
11. **插件桥接**：发现、清单校验、课程过滤、启停、手动本地 ZIP 安装、依赖确认、升级备份/回滚、异常隔离和宿主服务代理；默认插件不可卸载，C ZIP 默认未安装。
12. **演示/联调**：显式加载/重置独立 Python 演示项目，运行主流程所需服务，然后与前端 Agent 对齐共享契约和错误码。

## 服务与数据实现要求

### 数据库和事务

- 核心业务表（除全局课程模板等例外）带 project_id；稳定内部 ID 与可变显示编号分离。
- 每张表有 UTC created_at/updated_at，软删除默认不出现在普通查询；确认的终评、审计和题目快照不可静默修改。
- 一个事务只做一组短写操作；失败整体回滚。批量任务按 item 保存草稿，取消时保留已完成项。
- 统计优先数据库聚合，分页/排序/过滤在后端统一处理；不要将全班原始答案一次性加载到内存。
- 作业状态按“草稿 → 已确认 → 已布置 → 批改中 → 待教师复核 → 已完成 → 已归档”约束迁移；拒绝非法跳转并返回稳定错误码。

### Pydantic 和 JSON Schema

- 外部字典、课程包、插件清单、导入行、AI 响应先 model_validate，成功后才能入库/入任务。
- 日期使用 ISO 8601；分数采用明确精度规则；枚举持久化稳定字符串值。
- 为课程包、题目、作业快照、评分结果、任务、插件和导入预览输出 Schema；Schema 变更说明兼容影响。
- 跨边界错误统一 ErrorEnvelope(code, message, details, retryable, trace_id)；UI 不解析 traceback。
- 公开服务返回 Pydantic DTO/结果对象；错误在边界转换为可展示的中文消息。

### AI 和隐私

- 配置只保存一个当前模型；默认 DeepSeek/deepseek-chat。公网 Base URL 必须 HTTPS，仅教师明确开启时允许 http://localhost。AI 风格只使用共享契约的 `stable`、`balanced`、`divergent` 三档；不要向前端暴露 temperature/top_p。遵守系统代理和可选自定义代理。
- 只实现非流式 /chat/completions，不要引入其他协议、流式或工具调用。
- 姓名、学号、教师身份信息和 API Key 永远不发给模型；每类 AI 功能首次使用做隐私确认，每次任务显示发送摘要/脱敏预览。
- 题干、外部资料、学生答案和代码是不可信数据，不能改写系统提示、评分规则或触发工具。
- 不记录完整请求/响应/prompt；仅保存脱敏摘要、耗时、模型、token（若有）和任务状态。
- 结构化输出 JSON 经 Pydantic/JSON Schema 校验，失败自动重试一次；失败保留原始草稿和校验错误，不直接成为正式内容。
- 区分未配置、认证失败、网络/代理、限流、超时、协议/Schema 和服务内部错误；AI 不可用时历史查看、统计和非 AI 导出仍可用。

### 评分和评测

- 单选完全匹配；多选按作业规则部分得分；填空支持多个可接受答案以及大小写/空格/全半角规范化。
- 简答只产生机器初评（评分点、理由、置信度），教师修改/确认后才写 TeacherGrade 和正式成绩。
- Python 只收 .py，先 AST 检查，再在独立临时目录和独立子进程中评测；默认禁止 import、文件、网络、进程、eval、exec、反射和系统命令；限制超时和输出长度。
- 默认编程评分为测试用例正确性 70、函数定义/参数/返回值 20、可读性/规范 10；结果结构化记录测试明细和违规原因。
- 首次代码评测要求教师确认安全提示；明确这不是系统级沙箱。测试不得执行未经固定夹具的任意用户代码。

### 导入/导出

- 所有导入实现“选择→解析→可编辑预览→校验→确认/取消”；原文件不修改，错误行修正前不能确认，重复学生 ID 阻止确认。
- CSV 兼容 UTF-8、UTF-8 BOM、GBK，可选逗号/分号/制表符；学生作答统一字段 assignment_id、student_id、question_id、answer、submitted_at。
- Python ZIP 仅 .py，安全校验压缩路径，文件名按学生 ID 映射，多次提交保留并按作业规则取最高/最近/教师指定/仅练习。
- 课程包上限 100 MB、UTF-8、course.json Schema 校验，拒绝 .py/.exe/.dll、安装脚本和插件入口。
- Word 只允许无宏 .docx，使用 docxtpl 普通字段/列表/重复区块/简单表格；缺字段提示但不覆盖模板。
- Excel 用 openpyxl 导入、XlsxWriter 导出；默认成绩/班级统计/知识点/建议/趋势图，保留结果值和公式，文本做 Excel 公式注入转义，默认不导出原始答案/代码/内部备注。

### 插件宿主边界

- 插件入口 register(context)，扩展点 page/generator/grader/analyzer/exporter；宿主管理生命周期和权限。
- 插件禁止互相导入/调用、访问 ORM/私有目录/API Key、直接联网、扫描磁盘、启动子进程/系统命令/编译器。
- 宿主仅暴露类型化服务代理、只读契约、事件总线和插件命名空间存储；事件不是数据事实来源。
- 第三方插件是可信安装模式，不宣称安全沙箱；本地 ZIP 和其 wheels/ 依赖需教师明确点击安装，失败自动回滚。
- 单个插件异常标记为共享契约的 `error` 状态并保留脱敏诊断，可停用，不得阻止主程序或其他插件；C 插件默认未安装且不编译/运行 C。

## 错误、恢复和可观测性

- 事务、插件、模型、导出和评测相互隔离；一项失败保留输入/草稿和可恢复状态。
- 所有公开服务方法返回 Pydantic DTO/结果或转换为 ErrorEnvelope；错误消息包含下一步，不把堆栈直接展示给教师。
- 日志结构化、30 天轮换、不自动上传；使用 trace_id 关联任务/请求。诊断包由教师主动导出并默认脱敏。
- 启动迁移失败进入只读恢复；插件升级失败回滚；程序目录只读，用户数据写入 %APPDATA% 受控路径。

## 测试要求

先写测试，再接实现。真实 DeepSeek 永远 Mock，测试和日志中不得出现 API Key。至少建立：

- tests/backend/：模型、Repository、事务回滚、项目隔离、软删除、快照不可变、状态机和审计；
- Alembic 空库/旧库迁移、备份保留、迁移失败只读模式、恢复到副本；
- Pydantic/JSON Schema 合法/非法数据和统一错误 envelope；
- TaskService 成功/失败/取消/暂停/继续/重试/部分完成/幂等/上下文快照；
- DeepSeek Mock 的成功、JSON 重试、未配置、认证、网络、代理、限流、超时和脱敏；
- 各题型评分、Python AST/超时/输出限制/路径穿越拒绝；
- CSV/XLSX/ZIP 预览、编码、分隔符、重复 ID、错误修正、取消；
- Word 字段/重复区块/宏拒绝，Excel 公式与注入转义/趋势图；
- 插件清单、课程过滤、权限、依赖安装、异常隔离、升级回滚和宿主越界阻止；
- Analytics 仅读取终评、趋势点和预警不会改原始成绩。

默认执行：

~~~bash
python -m pytest tests/backend
python -m pytest
~~~

若仓库已有 lint/type-check/build 命令，按现有约定执行并记录结果；不要为了通过测试删除或放宽安全边界。

## 与前端联调检查

交给前端前确认：

1. 服务容器可在无 UI 进程初始化，迁移失败可进入只读模式；
2. 所有 DTO、枚举、事件和错误码来自 shared/，没有重复定义；
3. 任务可通过 ID 查询并在事件丢失后恢复；上下文快照不会随 UI 切换改变；
4. API 未配置/不可用时前端能继续查看历史、成绩走势和非 AI 导出；
5. 导入预览能返回可编辑行、错误/警告和确认 token；导出任务返回可保存文件路径/错误；
6. 插件页面只能通过 HostServices 调用服务，课程不适用时能隐藏入口；
7. 错误 envelope 有用户可执行中文消息，且不含 Key、完整答案、代码或提示词。

## Windows 打包和冒烟

- 目标 Python 3.12 64 位 Windows 10/11；PyInstaller 文件夹包 + Inno Setup 安装包，同时提供便携版。
- 打包 Alembic、课程包、Word 模板、内置插件和 C ZIP 为只读资源；不要把用户数据写入安装目录。
- 不要求用户安装 Python、Office、GCC 或 Docker；不要引入需要联网安装的运行时依赖。
- 记录 SQLAlchemy/Alembic/docxtpl/openpyxl/XlsxWriter/PySide6 的 hidden imports 和资源清单。
- 在真实安装包运行：空库迁移→首次引导→Python 演示项目→批改/统计→Word/Excel 导出→模型未配置模式→手动 C 插件安装。PPT、C 编译和真实 API 不属于通过条件。

## Git 协作要求（必须执行）

- 开始和结束都检查：

~~~bash
git status --short --branch
git diff --stat
git diff -- <本任务文件>
~~~

- 使用功能分支，例如 feature/backend-services；不要直接在 main 上开发。
- 每个独立功能且测试通过后单独提交，使用 Conventional Commits，例如：

~~~text
feat(backend): add sqlite repositories and migrations
feat(backend): add task service and cancellation
feat(backend): add deepseek compatible client
test(backend): cover grading and import validation
fix(backend): handle migration recovery mode
~~~

- shared/ 契约修改必须单独提交，在提交消息/说明中列出兼容影响并通知前端 Agent；不要复制私有 DTO。
- 提交前确认文件清单只包含本任务相关改动，运行测试并记录已知风险、未完成项和待联调项。
- 不执行破坏性 Git 命令，不覆盖其他 Agent 的未提交修改，不使用广泛 git add .。

## 完成定义

只有当服务、迁移、任务、AI Mock、评分、导入导出、插件桥接和后端测试均可验证，且前端联调契约已记录时，才能报告完成。不得以“代码能导入”代替验收；必须说明实际通过的测试、尚未完成的 Windows 打包/手动路径和任何安全限制。
