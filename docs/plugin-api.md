# 插件 API 参考

## 1. 文档定位

本文档定义“高校教学智能体”插件 API 1.0。它是
docs/architecture.md 和 docs/shared-contract.md 的实现级补充，供宿主开发者、内置插件作者和第三方插件作者使用。

首版插件具有以下边界：

- 插件是独立的 Python 包，和宿主运行在同一 Python 进程中；
- 宿主是唯一的数据、模型、任务和文件桥梁；
- 插件之间禁止直接导入、调用或访问私有目录；
- 事件只用于通知，SQLite 中经服务写入的数据才是事实来源；
- 安装采用可信模式，不宣称针对恶意 Python 代码的安全沙箱；
- 插件不能实现 PPT/PPTX 导出、C 编译运行或其他架构明确排除的能力。

Python 函数第一课是首个验证课程，不是插件 API 的产品边界。通用插件应使用课程 ID、题型和共享模型进行适配，而不是把 Python 字段写死。

## 2. 版本和兼容

| 项目 | 首版约定 |
| --- | --- |
| contract_version | 1.0.0 |
| api_version | 1.0 |
| Python | 3.12 64 位运行时 |
| 编码 | UTF-8 |
| 时间 | ISO 8601，并带时区或明确本地时区 |
| 标识符 | UUID 或英文小写连字符 ID；宿主内部映射为 plugin_id |
| 跨边界数据 | shared/ 中的 Pydantic v2 模型和 JSON Schema |

新增可选字段可以保持兼容；删除字段、改变语义或改变事件负载必须提升契约主版本。插件不能通过读取宿主私有模块来绕过版本检查。

## 3. 插件包和清单

### 3.1 包布局

~~~text
my-plugin/
├── plugin.json
├── plugin.py                 # entrypoint 指向的模块
├── README.md
├── tests/                    # 开发包建议保留
├── assets/                   # 可选，只读资源
└── wheels/                   # 可选，本地 .whl 依赖
~~~

发布 ZIP 使用单一根目录，例如 my-plugin-0.1.0.zip。宿主在解压前检查文件大小、路径穿越、符号链接、绝对路径和安装脚本；插件包不能覆盖程序安装目录或用户数据目录中的宿主文件。

### 3.2 规范清单

plugin.json 的最小格式与共享契约一致：

~~~json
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
  "permissions": ["course.read", "llm.generate", "storage.private", "task.create"],
  "dependencies": [],
  "description": "提供 C 题目生成和静态教学辅助分析。"
}
~~~

宿主内部把清单 id 映射为 plugin_id。字段规则：

| 字段 | 要求 |
| --- | --- |
| schema_version | 清单 Schema 版本；首版为 1.0 |
| id | 全局唯一且稳定；建议使用小写字母、数字、点和连字符，长度 3～64 |
| name | 在插件管理页显示的简体中文名称 |
| version | 语义化版本；升级不能复用旧版本号 |
| entrypoint | 模块:函数，首版入口通常为 plugin:register |
| api_version | 必须与宿主兼容；不兼容时拒绝启用 |
| builtin | 内置插件为 true，第三方本地插件为 false |
| supported_courses | 课程 ID 列表；空数组表示通用插件 |
| extension_points | 只能使用 page、generator、grader、analyzer、exporter |
| permissions | 只声明实际使用的宿主能力 |
| dependencies | 本地依赖声明；首版不联网下载 |
| description | 能力和限制的短说明，不得宣传未实现能力 |

宿主可以保留 author、license、homepage、min_host_version、python、data_schema_version 和 change_log 等可选元数据，但这些字段不能替代规范字段，也不能改变权限或扩展点。

extension_points 只声明类别；实际扩展 ID、标题、课程范围和工厂由 entrypoint 注册的贡献描述提供。清单声明和注册结果不一致时，宿主拒绝不一致项并将插件标记为异常。

### 3.3 权限

首版允许的权限名称如下。未知权限、未声明权限和超出当前宿主版本的权限都必须拒绝：

| 权限 | 宿主允许的范围 |
| --- | --- |
| course.read | 当前课程的结构化内容和附件摘要 |
| project.read | 当前项目、班级、作业的脱敏摘要 |
| content.read | 宿主已保存的教案、知识点、题目等内容 |
| content.write | 通过服务保存本插件获准的草稿或结果 |
| llm.generate | 通过宿主 LLMService 创建模型任务 |
| grading.read | 读取批改草稿和评分上下文 |
| grading.write | 保存机器初评草稿，不能确认教师终评 |
| analytics.read | 读取本地聚合统计和预警指标 |
| storage.private | 读写本插件命名空间的 JSON 值 |
| file.read.selected | 读取教师主动选择并由宿主临时授权的文件 |
| export.write | 通过宿主导出服务生成教师选择的文件 |
| task.create | 创建、查询、取消本插件后台任务 |

首版不提供 process.execute、shell.execute、compiler.execute、原始数据库连接、API Key 读取、任意路径读取、磁盘扫描和在线依赖安装。权限错误统一映射为 PLUGIN_PERMISSION_DENIED，不能静默降级或改用私有实现。

## 4. 生命周期

宿主按以下阶段管理插件：

1. **发现**：扫描内置资源和用户数据目录中的已安装插件；不扫描整个磁盘。
2. **预检**：校验 ZIP、清单 JSON、路径安全、大小、API 版本、课程 ID、扩展点和依赖声明。
3. **依赖确认**：显示权限和本地 .whl 清单；只有教师明确点击“安装依赖”才写入受控依赖目录。
4. **加载**：在受控注册上下文中导入 entrypoint，不允许注册阶段联网、弹窗、安装依赖或修改数据库。
5. **注册**：调用 register(context)，验证贡献描述、扩展 ID、共享模型和清单声明的一致性。
6. **启用**：宿主创建页面工厂和任务适配器，并依据 supported_courses 过滤入口。
7. **运行**：异常只影响当前插件；宿主记录脱敏错误并发布 plugin.state_changed。
8. **停用**：停止接受新任务、取消事件订阅、销毁页面；不删除业务数据和默认私有存储。
9. **升级/回滚**：升级前备份旧代码和插件私有数据；自检或迁移失败时恢复旧版本。
10. **卸载**：第三方插件代码可移除，但题目、作业、成绩和审计记录必须保留为“扩展不可用”。

状态使用共享枚举：built_in、installed、enabled、disabled、error、upgrading。迁移失败时插件不得半启用；主程序和其他插件仍应可启动。

## 5. 注册入口和贡献描述

入口必须是无副作用、可重复调用的函数：

~~~python
def register(context):
    context.register_page(PageContribution(
        page_id="example-page",
        title="示例页面",
        factory=create_page,
        supported_courses=["example-course"],
        order=300,
    ))
~~~

上面的 register_page 和 PageContribution 是宿主注册器的概念接口；实际 Python 类型由宿主实现，但字段语义必须遵守共享契约。其他扩展点对应 register_generator、register_grader、register_analyzer 和 register_exporter。

注册函数必须满足：

- 不启动线程、子进程、系统命令或定时任务；
- 不读取任意路径、API Key、ORM Session 或其他插件模块；
- 不进行网络请求、依赖安装、数据库写入或顶层窗口创建；
- 同一插件内扩展 ID 唯一，重复注册结果幂等；
- 输入输出类型使用共享模型或插件自带、经过宿主校验的 Pydantic 模型；
- 异常抛出可分类错误，由宿主转换为 PLUGIN_INVALID 或对应错误包络。

## 6. 扩展点

### 6.1 page

页面扩展为教师提供操作界面。概念贡献字段：

~~~text
page_id: str
title: str
icon: str | None
factory: Callable[[QWidget, PluginContext], QWidget]
supported_courses: list[str]
order: int
~~~

宿主负责页面创建、缓存、显示、隐藏、销毁和异常边界。当前课程不在支持列表时隐藏入口，而不是显示一个不可用的灰色按钮。页面通过 context.services 读取/保存数据，耗时操作通过任务服务提交，必须有加载中、空、错误和只读状态。页面不能修改 QMainWindow、全局 AppState 或数据库。

### 6.2 generator

生成器用于教案、知识点、题目或课程专用内容。概念字段：

~~~text
generator_id: str
title: str
supported_courses: list[str]
input_model: type[BaseModel]
output_model: type[BaseModel]
run(context, request) -> TaskHandle
~~~

模型调用只能经过宿主 LLM 服务。请求必须包含任务类型、课程/章节上下文、输出模型和脱敏预览；输出先保存为草稿，不能自动发布内容、确认成绩或覆盖教师版本。宿主统一负责非流式 OpenAI 兼容 POST /chat/completions、超时、重试、请求计数和错误映射。

### 6.3 grader

批改器可支持新的题型或课程专用静态评分。概念字段：

~~~text
grader_id: str
question_types: list[str]
supported_courses: list[str]
rubric_model: type[BaseModel]
grade(context, submission, rubric) -> GradeDraft
~~~

结果必须是机器初评草稿，包含分数、满分、依据、错误/警告和版本；只能通过宿主保存到 grading.write 范围，不能直接写教师终评。Python 评测由宿主受限评测服务完成，插件不得自行启动子进程。

### 6.4 analyzer

分析器读取宿主提供的本地聚合数据，生成指标、预警或建议草稿。每条建议必须带对象、时间范围、触发依据和生成时间；不改写原始成绩或自动关闭预警。需要模型解释时只发送匿名编号和聚合统计，结果仍需教师确认。

### 6.5 exporter

导出器通过宿主导出服务生成文件。概念字段：

~~~text
exporter_id: str
title: str
formats: list[str]
supported_courses: list[str]
export(context, request) -> TaskHandle
~~~

写入路径由教师选择并由宿主授权；不得覆盖原文件、执行宏、加载外部链接或把文本当作 Excel 公式。首版插件不得提供 PPT/PPTX 导出扩展。

## 7. PluginContext 和宿主桥接

共享契约定义的上下文最小形态如下：

~~~python
class PluginContext(Protocol):
    api_version: str
    plugin_id: str
    services: ServiceRegistry
    events: EventBus
    storage: NamespacedStorage
    files: AuthorizedFileAccess
    logger: SafeLogger
~~~

services 只暴露宿主允许的服务代理。具体方法名称以共享契约中的协议为准；插件不得依赖宿主内部类名。常见调用关系如下：

~~~text
context.services.courses.get(course_id) -> CourseSummary
context.services.content.save_draft(request) -> Content
context.services.grading.save_machine_draft(request) -> GradeDraft
context.services.analytics.get_aggregate(request) -> AggregateMetrics
context.services.llm.generate(request) -> TaskHandle
context.services.llm.list_modes() -> list[AiModeInfo]
context.services.tasks.create(spec) -> TaskHandle
context.storage.get/set/delete(key, value)
context.files.read_selected(file_token) -> bytes
~~~

所有方法都必须检查 project_id、课程范围、权限和对象状态；跨边界参数和返回值必须是共享 Pydantic 模型。插件需要切换项目/课程时请求宿主的上下文服务，不能直接修改状态。

### 7.1 AI 桥接

只有声明 llm.generate 的插件可以调用模型或读取可展示的模式列表。插件不能读取内置 Skill 内容和 Registry、API Key、完整模型配置、代理凭据或直连 HTTP，也不能注册或替换内置 Skill。宿主在发送前脱敏姓名、学号和教师身份信息；外部资料、题干、答案和代码是不可信内容，不能覆盖系统规则或触发工具。结构化输出必须提供 Pydantic 模型或 JSON Schema；校验失败最多自动重试一次，仍失败则保留草稿并返回 AI_SCHEMA_INVALID。

### 7.2 文件桥接

只有教师主动通过文件选择器选择的文件，宿主才发放临时 token。插件通过 token 读取内容，不能自行打开路径、遍历目录、读取 Downloads 或重用已过期 token。导出同样必须经过宿主授权路径，不覆盖已有文件。

### 7.3 私有存储

storage 只能访问当前 plugin_id 命名空间中的 JSON 可序列化值。插件偏好、缓存和版本迁移可以保存；学生身份、API Key、正式成绩、完整答案和代码必须留在宿主业务服务中。卸载默认保留私有数据，便于重新安装和回滚。

## 8. 事件总线

事件是进程内异步通知，不是事实来源。共享事件名和最小负载如下：

| 事件 | 最小负载 |
| --- | --- |
| context.changed | context |
| draft.changed | content_id、version |
| content.published | content_id、version |
| assignment.confirmed | assignment_id |
| import.preview_ready | preview_id、row_count、error_count |
| grading.started | task_id、assignment_id |
| grading.completed | task_id、assignment_id、completed_count |
| score.review_required | score_id、assignment_id |
| score.confirmed | score_id、assignment_id |
| analytics.updated | project_id、class_id |
| task.updated | task_id、state、progress |
| plugin.state_changed | plugin_id、state |
| api.status_changed | status、reason_code |

订阅处理器必须幂等、短小并接收不可变负载；需要详情时按 ID 重新读取宿主服务。耗时处理转为任务。插件停用或页面销毁时取消订阅；一个处理器失败不能阻塞发布者或其他插件。禁止通过事件调用另一个插件。

## 9. 错误和日志

插件跨宿主边界的失败使用共享错误包络，不把数据库、HTTP 或 Python 堆栈直接传给 UI。与插件相关的固定错误码包括：

| 错误码 | 处理 |
| --- | --- |
| PLUGIN_INVALID | 清单、入口、贡献描述或 API 版本无效；拒绝加载 |
| PLUGIN_DEPENDENCY_MISSING | 显示缺失 wheel 和安装动作；保持未启用 |
| PLUGIN_PERMISSION_DENIED | 显示所需权限；不重试越权请求 |
| NOT_FOUND | 资源不存在或已被软删除 |
| VALIDATION_ERROR | 输入/输出模型不符合 Schema |
| CONFLICT | 版本、状态或扩展 ID 冲突 |
| AI_NOT_CONFIGURED / AI_NETWORK_UNAVAILABLE | 保留手动编辑和历史数据 |
| TASK_CANCELLED | 保留已完成草稿，未开始项目可继续 |

context.logger 只能记录插件 ID、任务 ID、错误码、耗时和脱敏摘要。禁止记录 API Key、完整请求/响应、完整提示词、学生姓名/学号、答案和代码。详细堆栈只写本地诊断日志，并由教师主动导出脱敏诊断包。

## 10. 依赖、升级和回滚

- 首版依赖只接受插件 ZIP 内的 .whl 或教师在软件内选择的本地 .whl；不连接 PyPI。
- 安装前显示包名、版本、平台、权限和目标受控目录；依赖安装必须由教师明确点击。
- 依赖安装到软件自己的受控目录，不污染系统 Python；安装失败返回 PLUGIN_DEPENDENCY_MISSING，插件不进入半启用状态。
- 升级前备份插件代码、清单和私有数据；新版本自检、导入或私有数据迁移失败时自动回滚。
- id 不变的兼容升级必须增加 version；破坏 API 兼容性必须提升 api_version，并由宿主拒绝旧版本直接加载。
- 默认插件不可卸载，只能停用；第三方插件卸载不删除题目、作业、成绩、审计或已发布内容。

## 11. API 合规清单

- [ ] plugin.json 使用 id、entrypoint 和 extension_points 等规范字段；宿主内部使用 plugin_id。
- [ ] api_version 为 1.0，清单和注册贡献一致。
- [ ] 权限最小化；未声明能力调用得到 PLUGIN_PERMISSION_DENIED。
- [ ] register(context) 无网络、安装、弹窗、线程、子进程和数据库副作用。
- [ ] 页面、任务、AI、文件和导出均通过宿主桥接。
- [ ] 插件不导入其他插件、不访问 ORM/SQLite、不扫描磁盘。
- [ ] AI 结果和机器评分先保存为草稿，教师拥有最终确认权。
- [ ] 事件处理幂等并在停用/销毁时取消订阅。
- [ ] 本地依赖可手动安装，失败可回滚，业务数据可追溯。
- [ ] 单元测试、安装测试、异常隔离和 Windows 10/11 打包冒烟通过。
