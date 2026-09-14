# 前端开发交接记录

更新时间：2026-09-14（feature/frontend-pyside6 分支）

## 已完成

### shared/（本轮新增，唯一共享契约层）

- `shared/enums/`：契约第 3 节全部枚举（题型、作业状态、评分来源、插件状态、任务状态、AI 状态、错误码），错误码可重试表 `ERROR_RETRYABLE`。
- `shared/models/`：契约第 4 节核心模型——ContextSnapshot、Page、ServiceError、课程/项目/班级/学生、内容与版本（ContentType/ContentStatus）、题目/作业/快照/提交/评分、插件清单与记录（含权限白名单 `ALLOWED_PERMISSIONS`）、任务（TaskSummary/TaskHandle/TaskProgress）、AI 配置与状态、导入预览、Excel 导出、学情趋势与建议、UiPreferences（frontend-handoff 5.1）。
- `shared/events/`：契约第 7 节 13 个事件名常量与负载模型，`EventBus` 同步进程内总线（订阅者异常隔离）。
- `shared/services/protocols.py`：契约第 5 节服务协议（Project/Course/Content/Question/Grading/Analytics/LLM/Plugin/Task/Export）。

**兼容影响说明**：shared/ 为本轮从零建立，与 docs/shared-contract.md 对齐；基类 `SharedModel` 采用 `extra="ignore"`，新增可选字段不破坏旧插件。后续后端实现必须直接使用这些模型，不要另建 DTO。

### frontend/（PySide6 Qt Widgets）

- `app.py`：QApplication 入口、集中 QSS、全局异常处理、首次启动引导流程。
- `state/app_state.py`：AppState（只存上下文与 UI 状态，Qt 信号化事件，不缓存业务数据）。
- `main_window.py`：顶部上下文栏（项目/课程/班级/DeepSeek 状态）、左侧动态导航、中央页面栈、状态栏；插件页面工厂异常隔离为错误卡片；退出前检查运行中任务。
- `onboarding/wizard.py`：四屏 QWizard——欢迎、插件、DeepSeek 配置（可跳过、密码框、高级接口默认折叠、HTTPS 校验含 localhost 例外）、课程选择（默认 Python 第一课）。
- `pages/`：工作台（最近内容/待审核/成绩摘要/演示项目加载与重置）、六个内置插件页面（备课教案、课件提纲、知识点梳理、组卷出题、作业批改、学情分析）、插件管理页（清单/权限/状态/启停/手动 ZIP 安装入口）。
- `tasks/task_center.py`：任务中心（进度、请求数、重试数、取消/继续/重试、部分完成）。
- `widgets/`：统一 Banner/空状态、Markdown 编辑预览、1 秒防抖草稿自动保存、导入预览（错误阻止确认、警告展示）、发送模型前数据摘要与脱敏预览对话框。
- `resources/styles/light.qss`：浅色主题。
- `services/stubs.py`：开发期内存服务存根（不联网、不访问数据库），返回全部为 shared 模型；后端交付后整体替换。

### 测试

- `tests/frontend/` 44 个用例全部通过（`python -m pytest tests/`，offscreen）：
  AppState/上下文/事件、四屏引导（高级折叠、API 跳过、HTTPS 校验、无"占位课程"）、插件清单课程过滤/未知权限/动态导航/异常隔离、任务中心（取消/部分完成/重试/进度）、导入预览（错误阻止/警告/编辑）、趋势图绑定与筛选、作业快照、AI 按钮降级、草稿自动保存与版本化。

## 未完成 / 待办

1. **真实后台线程**：页面当前直接调用同步存根；接入真实后端后需用 QThreadPool/QRunnable 包裹耗时服务调用，信号回主线程。
2. **QSettings 持久化**：窗口几何、上次上下文、UI 偏好的保存/恢复未接（AppState.ui_preferences 已预留字段）。
3. **上下文切换前的草稿提示**：保存/放弃/取消的拦截对话框未实现（DraftAutoSaver.flush 已支持立即保存）。
4. **导出配置对话框**：模板字段映射预览、Excel 工作表选择、隐私字段复选框（默认不勾）的 UI 仅有服务请求模型，页面交互待补。
5. **C 插件真实安装链路**：install_local 仅登记任务；ZIP 校验、权限展示确认、解压由后端实现后联调。
6. **Word/Excel 真实导出**：当前走任务存根，需后端 ExportService 联调。
7. **125%/150% DPI 与 Windows 安装包冒烟**：需在 Windows 目标环境执行。
8. **图表类型**：当前为折线趋势图；班级对比柱状图待数据接口明确后补充。

## 待后端联调接口

- LLMService.generate / test_connection 的真实任务生命周期（queued→running→succeeded/failed）与进度事件。
- GradingService.preview_import 的真实解析（xlsx/csv/zip、GBK 编码、路径穿越拒绝）。
- GradingService 三个批改任务的结果回写与 list_scores 数据源。
- QuestionService 题库持久化（当前演示题为内存 fixtures）。
- ContentService 版本历史列表与恢复（当前仅 publish_version）。
- AnalyticsService 趋势/建议真实聚合。
- PluginService.install_local 的 ZIP 校验、权限确认结果、C 插件注册页面贡献的机制（页面工厂如何传给宿主导航）。
- DemoDataService（当前由 StubProjectService.load_demo_project 暂代）。
- 路径服务：用户数据目录、模板目录由后端提供（前端不假设安装目录可写）。

## 已知环境说明

- 本机为 macOS + Homebrew Python 3.12；`.venv` 中 PySide6 6.11.2，QtCharts 可用。
- 曾遇到项目 `.venv` 首次安装损坏导致平台插件无法注册（QtTest 先导入时崩溃），重建 venv 后正常；若 CI 复现，重建环境即可。
- 测试使用 `QT_QPA_PLATFORM=offscreen`；本机 GUI 直接 `python -m frontend.app` 启动。
