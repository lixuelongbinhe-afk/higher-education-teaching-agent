# 高校教学智能体技术交接包

这组文档是“高校教学智能体”首版实现的共同基线。产品面向高校教师，采用单机、教师端、可插拔架构；《Python 程序设计·函数第一课》是首个完整验证课程，不是产品边界。

## 阅读顺序

1. [architecture.md](architecture.md)：产品边界、总体架构和不可违反的不变量。
2. [shared-contract.md](shared-contract.md)：前端、后端和插件之间唯一的共享模型与接口。
3. [frontend-handoff.md](frontend-handoff.md)：PySide6 前端实现边界。
4. [backend-handoff.md](backend-handoff.md)：应用服务、数据层、AI、评测和导出实现边界。
5. [plugin-api.md](plugin-api.md)：插件清单、注册、扩展点和宿主能力。
6. [plugin-development.md](plugin-development.md)：第三方插件开发、打包、安装和排错流程。
7. [c-language-extension.md](c-language-extension.md)：C 语言插件演示范围和验收标准。
8. [demo-flow.md](demo-flow.md)：现场演示脚本和故障分支。
9. [testing-plan.md](testing-plan.md)：自动化、手动和 Windows 发布验收。
10. [decision-log.md](decision-log.md)：已确认决策、取舍和未做事项。
11. [competition-submission.md](competition-submission.md)：竞赛通知对照、匿名/IP 合规和 ≤5 页说明书准备。

交给编码 Agent 时，同时附上对应的提示词：

- [frontend-agent-prompt.md](frontend-agent-prompt.md)
- [backend-agent-prompt.md](backend-agent-prompt.md)

## 已锁定技术栈

| 层 | 选型 |
|---|---|
| 桌面前端 | PySide6 Qt Widgets |
| 应用后端 | Python 单进程服务层 |
| 数据库 | SQLite |
| ORM/迁移 | SQLAlchemy 2 + Alembic |
| 共享模型 | Pydantic v2 + JSON Schema |
| AI | DeepSeek / OpenAI 兼容 `POST /chat/completions` |
| Word | `docxtpl` |
| Excel 导入 | `openpyxl` |
| Excel 导出 | `XlsxWriter` |
| Python 评测 | AST + 受限临时目录/子进程 |
| 打包 | PyInstaller + Inno Setup |
| 测试 | `pytest` |

## 首版交付边界

必须交付：四屏新手引导、工作台、六个默认插件、课程选择、插件管理、任务中心、Python 函数课程、客观题/简答/代码批改、教师终评、成绩走势和个性化建议、Word/Excel 导入导出、C 插件手动安装演示。

明确不交付：PPT/PPTX、学生端、云同步、在线插件市场、本地模型、OCR、多模态、C 编译运行、自动更新和自动上传。

## 文档使用约定

- 文档中的目标、阈值和示例数据若未标记“实测”，都是实现约束或验收目标，不是已经取得的实验结果。
- 不把演示数据、模型草稿或静态规则分析描述成真实教学成效。
- 发现契约冲突时，先停止相关实现，更新 `shared-contract.md` 和 `decision-log.md`，再通知另一侧 Agent。
- 当前仓库已包含共享契约、PySide6 前端、真实应用服务后端、后端测试和 Windows 打包脚本；本文档继续作为实现与验收的共同基线。
