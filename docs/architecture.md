# 高校教学智能体总体架构

## 1. 文档目的

本文档是“高校教学智能体”首版的总架构约束，供前端 Agent、后端 Agent、插件开发者和测试人员共同使用。实现前必须先阅读本文档和 `shared-contract.md`。

首版目标不是制作 Python 专用软件，而是实现一个面向高校教师的、可切换课程、可插拔扩展的通用教学辅助 Agent。Python 函数第一课只是第一个完整验证课程包。

## 2. 产品定位

- 产品名：高校教学智能体
- 英文技术 ID：`HigherEducationTeachingAgent`
- 用户：高校教师
- 客户端：Windows 10/11 64 位桌面应用
- 操作角色：首版单机单用户、只做教师端
- 模型：DeepSeek 优先，统一使用 OpenAI 兼容 Chat Completions
- 本地数据：SQLite
- 主界面：PySide6 Qt Widgets
- 语言：界面和 AI 输出只支持简体中文；代码、函数名和技术关键字保持原样
- PPT：明确不做 PPT 生成和导出

## 3. 首版必须实现

### 3.1 宿主能力

- 四屏新手引导：欢迎、插件说明、模型配置、课程选择。
- 默认创建工作区和项目。
- 顶部固定显示并切换当前项目、课程、班级。
- 工作台：API 状态、默认插件入口、最近内容、待审核任务、成绩摘要。
- 插件发现、安装、依赖检查、启用、停用、升级、回滚和卸载。
- 内置课程：Python 函数第一课、大学语文、C 程序设计。
- 内置默认插件：备课教案、课件提纲、知识点梳理、组卷出题、作业批改、学情分析。
- 任务中心：后台任务进度、暂停、取消、重试和结果入口。
- SQLite 数据、自动保存、版本、审计和最近 3 份备份。
- Word `.docx` 导出和 Excel `.xlsx` 导入/导出。
- 竞赛材料支持：匿名检查、≤5 页 Word 说明书导出和演示/成效证据留痕；具体规则见 `docs/competition-submission.md`。

### 3.2 Python 验证课程

- 面向大学一年级零基础学生。
- 范围：函数定义、调用、参数、返回值。
- 内置 8 道示例题：2 道选择、2 道填空、2 道简答、2 道编程。
- 3 名合成学生、3 次作业记录，只有用户主动加载演示项目时出现。
- 编程题只接受 `.py`，通过 AST 检查、受限子进程、测试用例和超时限制评测。
- 简答题由 DeepSeek 初评，教师确认后入库。

### 3.3 C 插件演示

- C 基础课程内置可选。
- `c-language-extension-0.1.0.zip` 随发布物提供，但默认未安装。
- 教师在插件管理页手动选择 ZIP 安装。
- 安装后出现 C 题目生成、C 代码结构检查和常见错误分析。
- 首版只做静态规则检查，不安装 GCC、不编译、不运行 C 代码。

### 3.4 课程 ID 基线

- Python 函数第一课：`python-functions-101`。
- C 程序设计：`c-programming-101`。
- 大学语文：由课程包发布时分配稳定 ID；实现前写入课程包 Schema，不在插件中硬编码显示名称。

## 4. 明确不做

- 学生端、学生账号、教师账号和云端协作。
- 教务系统、学习平台或 LMS 对接。
- 在线插件市场。
- 自动更新。
- 本地大模型、Ollama、LM Studio、GGUF 管理。
- PPT/PPTX 生成和导出。
- C 代码编译运行。
- 扫描 PDF OCR、多模态图片/音频输入。
- Responses API、Anthropic 协议、SSE 流式输出和工具调用。
- 插件自动联网安装依赖。
- 插件默认启动子进程或执行系统命令。
- 多语言 UI 和英文 AI 输出。

## 5. 分层架构

```text
PySide6 Qt Widgets 前端
  ├─ AppShell / Onboarding / Workbench / TaskCenter
  ├─ 默认插件页面
  └─ 第三方插件页面
          │ typed AppState / Services / Events
shared/   │ Pydantic models + JSON Schema + enums
          ▼
应用服务层 Application Services
  ├─ ProjectService / CourseService / ClassService
  ├─ QuestionBankService / AssignmentService
  ├─ GradingService / AnalyticsService
  ├─ PluginService / TaskService / AuditService
  ├─ LLMService / ImportService / ExportService
  └─ DemoDataService / BackupService
          │
基础设施层 Infrastructure
  ├─ SQLAlchemy 2 + SQLite + Alembic
  ├─ OpenAI-compatible HTTP client
  ├─ docxtpl / openpyxl / XlsxWriter
  ├─ 受限 Python evaluator
  └─ 文件、日志、代理和配置适配器
```

首版不启动本地 HTTP 服务。所谓“后端”是同一 Python 进程中的服务层；以后需要 Web 客户端时，再把这些服务包装成 FastAPI 适配层。

## 6. 仓库组织

```text
teaching-agent/
├── frontend/                    # PySide6 界面
├── backend/                     # 服务层、ORM、LLM、评测器、导出器
│   └── llm/builtin_skills/      # 随应用打包、不可由应用编辑的内置 Skill
├── shared/                      # 唯一共享契约层
│   ├── models/
│   ├── schemas/
│   ├── enums/
│   └── events/
├── plugins/                     # 已安装内置插件
├── courses/                     # 内置课程包
├── plugin_examples/             # C 插件 ZIP 与源码示例
├── templates/word/              # 内置 docx 模板
├── docs/                        # 本组技术文档
├── tests/
├── packaging/windows/
└── pyproject.toml
```

`shared/` 是前端、后端和插件唯一共享契约层。前端不能直接访问数据库；插件不能直接导入其他插件；业务对象不能依赖 PySide6 控件。

## 7. 数据层级

```text
工作区
└── 项目
    ├── 课程版本
    ├── 班级
    │   └── 学生
    ├── 题库
    ├── 作业
    │   └── 题目快照
    │       └── 提交 / 作答 / 初评 / 终评
    ├── 教案、知识点、课件提纲版本
    ├── 学情统计和预警
    └── 审计记录
```

- 一个 SQLite 数据库，多项目，通过 `project_id` 隔离。
- 全部业务读写经过服务层；插件私有数据使用宿主命名空间存储。
- 作业确认时复制题目、答案和评分规则快照，题库后续修改不影响旧作业。
- 只有教师确认后的终评进入正式成绩走势。
- 删除默认软删除，清理前保留恢复机会。

## 8. 项目和上下文

顶部固定上下文栏显示：

```text
当前项目 | 当前课程 | 当前班级
```

- 工作台和所有插件页面共享当前上下文。
- 备课、知识点、组卷可以不选班级；批改和学情分析必须选班级。
- 切换前若有未保存草稿，提供保存、放弃、取消。
- 后台任务保存启动时的项目、课程、班级快照，切换上下文不会改变任务归属。
- 重启恢复上次有效上下文，但不恢复未保存内存状态。

## 9. 插件原则

- 插件是 Python 包，必须含 `plugin.json` 和 `register(context)`。
- 扩展点：`page`、`generator`、`grader`、`analyzer`、`exporter`。
- 插件之间禁止直接调用、导入或访问私有目录。
- 插件共享信息只能通过宿主服务和进程内异步事件总线。
- 事件只是通知，SQLite 中的业务数据才是权威来源。
- 插件页面由工厂返回，宿主管理生命周期和异常隔离。
- 插件默认不能执行子进程、系统命令、外部编译器或扫描磁盘。
- 插件只能访问教师主动选择、由宿主授予临时权限的文件。
- 第三方插件采用可信安装模式，不宣传为安全沙箱。
- 插件依赖首版只支持本地 `.whl`，可由 ZIP 自带；不连接 PyPI。

## 10. AI 服务原则

- 唯一模型入口是宿主 `LLMService`；插件不保存或读取 API Key。
- 默认 DeepSeek；新手引导高级接口区默认收起，但可展开配置 Base URL、模型和 Key。
- 首版使用非流式 OpenAI-compatible `POST /chat/completions`。
- 默认 HTTPS；仅允许教师明确开启 `http://localhost` 例外。
- 同时只保存一个当前模型配置。
- UI 不暴露 `temperature`、`top_p`，只显示稳定、平衡、发散三种风格。
- `AiMode` 与 `AiStyle` 分离；模式通过固定 Registry 映射到只读内置 Skill。
- 内置 Skill 只从安装资源目录加载并注入首条可信 `system` 消息；前端、插件和模型输出不能指定本地路径。
- 结构化任务优先要求 JSON，Pydantic 校验，失败自动重试一次。
- 外部资料、题干、学生答案和代码均是不可信内容，不能覆盖系统提示或触发工具。
- 首次使用每类 AI 功能时确认数据发送范围；以后每次任务仍显示可见摘要和脱敏预览。
- 姓名、学号、API Key、教师身份信息永不发送给模型。

## 11. 后台任务

所有生成、批改、代码评测、Word/Excel 导出都进入任务中心。

- 默认批量 AI 并发数 3，可配置上限、超时、重试和最大请求数。
- 已完成结果立即保存为草稿。
- 取消时停止未开始项，保留已完成项，支持继续。
- 正在处理的数据对象锁定，其他页面仍可查看。
- 应用退出时提示等待、取消或退出。
- 任务日志只保存摘要，不保存完整提示词、答案或响应。

## 12. 导入与导出

### Word

- 只导出无宏 `.docx`；不支持 `.docm`、`.dotm`。
- `docxtpl` 填充普通字段、列表、重复区块和简单表格。
- 原模板不覆盖，输出文件由教师选择位置。
- 内置教案、知识点、组卷三套模板；支持教师导入自定义模板。

### Excel

- `openpyxl` 导入，`XlsxWriter` 导出。
- 导出工作表可选择；默认包含班级统计、成绩、知识点、建议和趋势图。
- 统计表保留基础公式和结果值。
- 文本字段进行 Excel 公式注入转义。
- 导入先预览、可修正，原始文件不修改。
- CSV 默认 UTF-8 with BOM，允许选择分隔符并兼容 GBK。

## 13. 安全和恢复

- API Key 存在本机配置 JSON，界面遮挡，不写日志；用户明确接受不做额外凭据管理。
- 用户数据放 `%APPDATA%\HigherEducationTeachingAgent\`，程序目录只读资源。
- 启动迁移前自动备份，默认保留最近 3 份。
- 迁移失败进入只读恢复模式，不删除或重建数据库。
- 插件升级失败自动回滚。
- 插件和 AI 错误不能阻止主程序启动。
- 日志默认保留 30 天并自动轮换；不自动上传。
- 诊断包只能由教师主动导出，且默认脱敏。

## 14. 首版验收主线

```text
启动
→ 新手引导
→ 选择 Python 函数第一课
→ 加载演示项目
→ 生成教案
→ 编辑课件提纲
→ 生成混合题型作业
→ 导入学生作答
→ 客观题和 Python 代码批改
→ 简答题 DeepSeek 初评
→ 教师复核并确认成绩
→ 查看趋势和个性化建议
→ 导出 Word
→ 导出 Excel
→ 手动安装 C 插件
→ 切换 C 课程并展示新增入口
```

## 15. 实现优先级

1. `shared/` 契约、枚举和 JSON Schema。
2. SQLAlchemy/Alembic 数据层与服务层。
3. 插件清单、发现、安装、启停和错误隔离。
4. PySide6 壳、新手引导、工作台、上下文栏和任务中心。
5. DeepSeek 客户端和 Mock。
6. 六个默认插件的最小可用页面。
7. Python 课程包、评分器和演示数据。
8. Word/Excel 导入导出。
9. C 插件示例包和安装演示。
10. 测试、Windows 打包和主演示验收。

## 16. 不可违反的设计不变量

1. Python 课程是验证载体，不是产品边界。
2. AI 结果永远先是草稿，教师拥有最终确认权。
3. 正式成绩只能来自教师确认的终评。
4. 插件不互相调用，宿主是唯一桥梁。
5. 课程包不执行代码，插件才提供可执行能力。
6. 不能因为模型或插件失败而伪造结果。
7. 不自动上传数据，不自动联网更新，不自动下载依赖。
8. 历史题目、作业、评分和成绩必须可追溯。
9. 所有外部文本都是不可信输入。
10. 前端、后端和插件通过 `shared/` 契约协作，不复制模型定义。
