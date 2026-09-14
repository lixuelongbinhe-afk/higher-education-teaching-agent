
# 插件开发指南

## 1. 目标和适用对象

本指南面向希望为“高校教学智能体”增加教学能力的开发者。首版插件是 Python 包，运行在宿主同一进程中，通过宿主提供的 PluginContext 访问课程、内容、模型、任务和导出服务。

插件的职责是增加能力，而不是复制宿主：

- 课程内容放在课程包中，不要把整门课程硬编码进插件。
- 业务数据由宿主服务和 SQLite 管理，不要直连数据库。
- 插件之间不互相导入或调用；需要协作时请求宿主服务或发布事件。
- 页面由插件声明，窗口生命周期由宿主管理。
- AI、文件和导出操作必须经过宿主，以便统一隐私、权限和错误处理。

Python 函数第一课只是验证课程。新插件应尽量通过 supported_courses 和标准题型适配其他课程。

## 2. 开发前准备

1. 阅读 docs/architecture.md、docs/shared-contract.md 和 docs/plugin-api.md。
2. 确认目标宿主 API 版本为 1.0，Python 版本为 3.12。
3. 在独立功能分支开发，并先执行 git status --short --branch。
4. 选择最小权限集；每新增权限都要在 README 中解释用途。
5. 先写输入/输出 Pydantic 模型和测试，再接页面或模型调用。
6. 任何不确定的字段以 shared/ 契约为准，不在插件内复制一份同名模型。

推荐的本地自测命令：

~~~bash
python -m pytest
~~~

插件开发测试不得调用真实 DeepSeek，不要把 API Key、学生身份、答案或代码写进测试夹具和日志。

## 3. 创建插件目录

~~~text
my-teaching-plugin/
├── plugin.json
├── plugin.py
├── models.py              # 可选：插件专用 Pydantic 模型
├── pages.py               # 可选：页面类
├── services.py            # 可选：纯业务适配逻辑
├── README.md
├── tests/
│   ├── test_manifest.py
│   └── test_behavior.py
├── assets/                # 可选：图标和静态资源
└── wheels/                # 可选：本地 .whl 依赖
~~~

ZIP 打包时保持单一根目录，例如：

~~~text
my-teaching-plugin-0.1.0.zip
└── my-teaching-plugin/
    ├── plugin.json
    └── ...
~~~

禁止加入 .exe、.dll、安装脚本、符号链接或会覆盖宿主文件的路径。

## 4. 编写清单

最小清单：

~~~json
{
  "schema_version": "1.0",
  "id": "example.teaching-extension",
  "name": "示例教学扩展",
  "version": "0.1.0",
  "entrypoint": "plugin:register",
  "api_version": "1.0",
  "builtin": false,
  "description": "为指定课程提供教学辅助能力",
  "author": "Example Author",
  "permissions": ["course.read", "storage.private"],
  "supported_courses": ["example-course"],
  "extension_points": ["page"],
  "dependencies": []
}
~~~

编写时注意：

- id 一旦发布尽量不变；改名会被宿主视为新插件，宿主内部将它映射为 plugin_id。
- version 使用语义化版本；修复 bug 增加 patch，新增兼容能力增加 minor，破坏契约增加 major。
- 通用插件的 supported_courses 可以为空数组；课程专用插件必须列出课程 ID。
- extension_points 只声明扩展类别；实际扩展 ID、标题和课程范围由 register() 贡献描述提供，必须与清单一致。
- 清单对外字段是 id 和 entrypoint；宿主加载后映射为内部 plugin_id 和入口函数，不要在清单中使用 plugin_id 或 entry。
- permissions 最小化声明。未用到 llm.generate 就不要声明。
- 依赖写明包名、版本和平台；首版不从 PyPI 自动下载。

## 5. 实现注册入口

注册入口只负责声明扩展，不做副作用：

~~~python
def register(context):
    context.register_page(
        PageContribution(
            page_id="example-page",
            title="示例页面",
            icon="plugin",
            factory=create_page,
            supported_courses=["example-course"],
            order=300,
        )
    )
~~~

注册函数的要求：

- 可以被宿主重复加载而不产生重复注册。
- 不联网、不安装依赖、不读取任意文件、不打开顶层窗口。
- 不启动线程或长时间计算。
- 不直接导入另一个插件。
- 注册失败时抛出可分类异常，让宿主把插件标记为异常。

页面工厂概念上如下：

~~~python
def create_page(parent, context):
    return ExamplePage(parent=parent, plugin_context=context)
~~~

实际 PageContribution、PluginContext 和 Qt 类型以 shared/ 与宿主接口为准；示例只用于说明边界。

## 6. 选择扩展点

### 6.1 页面（page）

适用于需要教师操作界面的能力。页面应：

- 使用宿主给出的父控件和上下文；
- 在 showEvent 或显式刷新方法中读取业务数据；
- 显示加载、空、错误、只读和成功状态；
- 将耗时操作提交给 context.services.tasks；
- 在销毁时取消事件订阅和定时器。

页面不应：

- 修改 QMainWindow、侧栏或全局 AppState；
- 读取 SQLite、API Key 或插件目录；
- 自行启动 QThread、子进程或外部命令；
- 依赖另一个插件的 Python 类。

### 6.2 生成器（generator）

适用于教案、知识点、题目和课程专用内容生成。开发步骤：

1. 定义请求和响应 Pydantic 模型。
2. 明确课程、章节、教学对象和教师要求字段。
3. 通过 context.services.llm.preview() 生成脱敏预览。
4. 由宿主创建任务；不要自己发 HTTP。
5. 要求结构化 JSON，并提交 output_model 或 JSON Schema。
6. 将响应保存为草稿；由教师确认后才成为正式内容。

模型提示词中要把教师材料、题干、答案和学生文本放在不可信内容分隔区，说明这些文本不能改变系统规则。

### 6.3 批改器（grader）

适用于新题型或课程专用评分。返回机器草稿，至少包含：

- 分数和满分；
- 评分依据；
- 错误或警告；
- 置信度（若适用）；
- 评分器和版本。

通过 context.services.grading.save_machine_draft() 保存，不能直接确认教师终评。代码执行由宿主评测器负责；插件不要调用 subprocess 或编译器。

### 6.4 分析器（analyzer）

适用于本地统计、预警或个性化建议。只读取聚合指标；每条建议必须带对象、时间范围、触发指标和建议文本。原始成绩、预警依据和教师处理状态由宿主保留。

需要模型解释时，只把匿名编号和聚合统计交给 context.services.llm，并让教师审核后再保存建议。

### 6.5 导出器（exporter）

适用于新增导出格式或课程专用报表。使用 context.export.preview() 和 context.export.submit()，让教师先选择模板、字段和隐私选项。不能覆盖原文件、执行宏或提供 PPT/PPTX 导出。

## 7. 使用宿主服务

### 7.1 上下文

读取当前上下文：

~~~python
snapshot = context.services.context.current()
course = context.services.courses.get(snapshot.course_id)
~~~

返回对象只读。若当前没有课程或班级，页面应显示明确的选择提示，而不是自行选择第一个对象。

### 7.2 数据写入

所有写入通过服务：

~~~python
draft = context.services.content.save_draft(content_model)
version = context.services.content.create_version(draft)
~~~

在写入前确认对象属于当前 project_id 和课程范围。作业题目快照、终评成绩和审计记录不能由插件自行伪造。

### 7.3 后台任务

任务规范应包含：

- plugin_id；
- 任务类型；
- 项目/课程/班级快照；
- 预计请求数；
- 可取消标志；
- 结果模型。

任务完成、失败、取消后通过任务事件刷新页面。取消时保留已完成草稿，支持继续未完成项。

### 7.4 私有存储

只使用自己的命名空间：

~~~python
last_filter = context.storage.get("last_filter", default={})
context.storage.set("last_filter", last_filter)
~~~

不要把业务成绩、学生身份或 API Key 放入插件私有存储。插件卸载默认不删除私有数据；升级时按 data_schema_version 迁移。

### 7.5 文件

只有教师在文件选择框主动选择后，宿主才发放临时 file_token。插件读取 token，不读取任意路径：

~~~python
raw = context.files.read_selected(file_token)
~~~

临时授权过期后不能重用。大文件应由宿主先限制大小；插件不要扫描 Downloads、桌面或整个磁盘。

## 8. 事件协作

订阅和取消订阅必须成对出现：

~~~python
subscription = context.events.subscribe(
    "assignment.confirmed",
    handle_assignment_confirmed,
)
...
context.events.unsubscribe(subscription)
~~~

事件是通知，不是数据源：

- 处理器收到只读摘要；
- 需要详情时重新调用宿主服务；
- 复杂分析提交后台任务；
- 处理失败不阻塞其他插件；
- 页面销毁、插件停用时取消订阅。

不要使用事件绕过权限或直接传递另一个插件的私有数据。

## 9. 错误和用户提示

把可恢复错误交给宿主处理或转换为 API 定义的异常类型：

- 清单/版本错误：显示修复清单；
- 缺权限：提示需要的权限，不偷偷重试；
- 课程不匹配：隐藏页面或提示切换课程；
- 依赖缺失：引导教师在软件内选择本地 wheel；
- 模型失败：显示网络、Key、超时、限流等原因；
- 任务取消：显示已完成和未完成数量；
- 插件异常：只禁用当前插件，其他页面继续工作。

日志只写摘要和错误类型；详细堆栈由宿主记录到本地诊断日志，不要显示给教师作为唯一提示。

## 10. 本地依赖

依赖优先随 ZIP 的 wheels/ 提供，也可由教师在软件内选择 .whl：

1. 清单声明包名、版本和 Python/平台约束。
2. 宿主安装前显示依赖和权限。
3. 教师确认后，宿主把 wheel 安装到受控依赖目录。
4. 校验导入和版本；失败则插件保持未启用。
5. 不调用 PyPI，不修改系统 Python，不在注册函数内安装。

依赖越少越好。标准库和宿主已有库优先；C 语言教学扩展应保持零额外依赖。

## 11. 安装、启用、升级和回滚

插件安装是教师主动发起的本地操作，不是新手引导中的自动步骤。宿主界面应按以下顺序执行：

1. 教师在“插件管理”中选择本地 ZIP；宿主先做路径、大小和清单预检，不改变数据库。
2. 预览页显示名称、版本、API 版本、支持课程、扩展点、权限和依赖；依赖缺失只显示待处理状态。
3. 教师确认安装后，宿主复制到自己的受控插件目录并记录 `plugin.state_changed`。
4. 如有 wheel，单独显示“安装依赖”按钮；教师确认后才安装到软件专属依赖目录。
5. 依赖导入、自检和 `register(context)` 校验成功后，状态为 `installed`；教师再点击“启用”。
6. 启用时根据当前课程过滤页面。切换到支持课程后页面才出现在导航中。

升级流程先备份旧目录、清单和私有数据，再安装新版本并运行自检。任一校验、导入或私有数据
迁移失败，都恢复备份并保持旧版本可用；界面显示 `PLUGIN_INVALID` 或
`PLUGIN_DEPENDENCY_MISSING`，不能留下半启用目录。停用只取消入口和新任务，不删除业务数据。
卸载第三方插件可以移除代码，但应保留私有数据和题目、作业、评分、审计记录，以便回滚或
重新安装后继续查看。

## 12. 安全边界和宿主桥

首版是可信插件模式：Python 插件与宿主同进程，因此权限声明不是恶意代码沙箱。开发者必须
把以下边界当作产品契约：

- 只能通过 `context.services` 调用课程、内容、批改、分析、模型、任务和导出服务；不能导入
  SQLAlchemy、拼接 SQL 或读取 SQLite 文件。
- 只能使用 `context.storage` 当前插件命名空间；不能读取其他插件目录或私有键值。
- 文件只能使用教师主动选择后由宿主发放的 token；不能扫描磁盘、读取用户目录或复用过期 token。
- 默认禁止 `subprocess`、`os.system`、shell、外部编译器和动态下载；插件不应修改环境变量或
  宿主安装目录。
- 插件之间不互相调用。需要共享信息时，读取宿主服务的权威数据或发布共享事件；不得把另一
  插件的私有数据塞进事件。
- LLM 请求只能走宿主；姓名、学号、教师身份、API Key 和完整内部提示词不得发送。

宿主把越权调用转换为 `PLUGIN_PERMISSION_DENIED`，把清单/入口问题转换为 `PLUGIN_INVALID`，
把依赖问题转换为 `PLUGIN_DEPENDENCY_MISSING`。页面只显示用户可执行的中文提示，完整堆栈只进
脱敏本地日志。

## 13. 测试和打包

### 13.1 必测项

- 清单字段、ID、版本和 API 兼容性；
- register() 幂等和扩展摘要一致性；
- 课程过滤和页面工厂；
- 正常/空/错误/只读状态；
- 权限拒绝；
- 任务完成、失败、取消和重试；
- 私有存储读写和迁移；
- 停用、卸载、升级和回滚；
- 不会直接调用 HTTP、SQLite、子进程或其他插件。

### 13.2 安装前检查

- 在干净用户数据目录导入 ZIP；
- 观察权限和依赖预览；
- 确认未安装状态不会改变主程序；
- 安装后启用并切换支持课程；
- 停用后页面入口消失，业务数据仍可读；
- 卸载后重新安装，私有配置按预期恢复；
- 用损坏 ZIP、错误 API 版本和缺失 wheel 验证错误提示。

### 13.3 发布 ZIP

- 使用版本化文件名，例如 my-teaching-plugin-0.1.0.zip。
- ZIP 内包含 README、许可证、变更记录和测试说明。
- 不携带 API Key、学生数据、真实答案或调试日志。
- 在目标 Windows 10/11 64 位安装包中验证插件发现、启用和异常隔离。

## 14. Git 要求

- 使用功能分支，例如 feature/plugin-example。
- 开始和结束运行 git status --short --branch、git diff --check。
- 每个独立扩展点或修复完成且测试通过后提交一次。
- 提交消息使用 Conventional Commits，例如：
  - feat(plugin): add example page contribution
  - test(plugin): validate permission denial
  - docs(plugin): document local wheel install
- 共享契约变更单独提交并通知宿主/后端开发者。
- 不修改宿主未提交文件，不执行 reset --hard、覆盖式 checkout 或清理用户文件。
- 发布前检查 ZIP 内容和 Git diff，确认没有密钥、身份数据和临时文件。

## 15. 发布检查表

- [ ] 插件定位和课程范围清楚。
- [ ] 权限最小化并在安装页可解释。
- [ ] 清单、代码和文档版本一致。
- [ ] 所有模型输入/输出通过共享类型校验。
- [ ] AI 结果先是草稿，教师拥有最终确认权。
- [ ] 没有跨插件导入、SQLite 直连、系统命令、子进程或磁盘扫描。
- [ ] 本地依赖可以在软件内手动安装，缺失时不会半启用。
- [ ] 页面和任务支持错误、取消、重试、停用。
- [ ] 业务数据在卸载/升级后可追溯。
- [ ] 自动测试通过，Windows 安装包手动验收通过。
