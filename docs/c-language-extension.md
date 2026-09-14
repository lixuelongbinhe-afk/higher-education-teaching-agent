
# C 语言教学扩展示例

## 1. 示例目的

本插件用于证明“高校教学智能体”的插件机制可以在不修改宿主源码的情况下增加课程专用能力。它是一个可真实安装、启用、停用和卸载的第三方插件示例，不是 C 编程环境或编译器。

基础的“C 程序设计”课程包随软件内置；本扩展默认不安装。教师在插件管理页手动选择 ZIP 后，切换到 C 课程即可看到新增页面。

## 2. 首版能力边界

安装并启用后增加：

1. **C 语言题目生成**：通过宿主 LLM 服务生成结构化 C 语言练习题和评分提示。
2. **C 代码结构检查**：对教师主动选择或粘贴的 C 文本做轻量静态规则检查。
3. **常见错误分析**：根据检查结果和教师输入生成中文教学解释草稿。

明确不提供：

- GCC、Clang 或任何编译器；
- C 代码编译、链接或运行；
- 子进程、shell、PowerShell、系统命令；
- 网络请求（模型请求由宿主统一代理）；
- 自动安装依赖；
- 在线插件市场；
- 修改宿主标准题型评分规则；
- 对恶意 C 文本的安全承诺。

检查结果统一标注为“教学辅助分析”，不能冒充完整编译器诊断。

## 3. 插件包布局

源码和发布 ZIP 建议分别放在：

~~~text
plugin_examples/
└── c_language_extension/
    ├── plugin.json
    ├── plugin.py
    ├── pages.py
    ├── analyzers.py
    ├── prompts/
    │   ├── question_generation.md
    │   └── error_explanation.md
    ├── tests/
    │   ├── test_manifest.py
    │   ├── test_static_checker.py
    │   └── fixtures/
    ├── README.md
    └── LICENSE
~~~

发布物：

~~~text
plugin_examples/c-language-extension-0.1.0.zip
└── c_language_extension/
    ├── plugin.json
    ├── plugin.py
    ├── pages.py
    ├── analyzers.py
    ├── prompts/
    ├── tests/             # 可随发布物省略，但开发包应保留
    ├── README.md
    └── LICENSE
~~~

该示例无额外 Python 依赖，不需要 wheels/。ZIP 根目录、路径穿越和文件大小仍由宿主统一校验。

## 4. 清单规格

建议 plugin.json：

~~~json
{
  "schema_version": "1.0",
  "id": "example.c-language-extension",
  "name": "C 语言教学扩展",
  "version": "0.1.0",
  "api_version": "1.0",
  "entrypoint": "plugin:register",
  "builtin": false,
  "description": "为 C 程序设计课程提供题目生成、代码结构检查和常见错误分析",
  "author": "高校教学智能体示例团队",
  "license": "MIT",
  "permissions": [
    "course.read",
    "llm.generate",
    "storage.private",
    "task.create"
  ],
  "supported_courses": [
    "c-programming-101"
  ],
  "extension_points": ["page", "generator", "analyzer"],
  "dependencies": []
}
~~~

宿主把清单中的 `id` 映射为内部 `plugin_id`。页面、生成器和分析器的具体扩展 ID 在
`register(context)` 中声明，必须与 `extension_points` 和当前实现一致。

权限说明：

- course.read：读取当前 C 课程章节和知识点。
- llm.generate：通过宿主生成题目或解释草稿；插件不接触 API Key。
- storage.private：保存教师上次筛选项等非业务私有偏好。
- task.create：把模型任务放入统一任务中心。

不声明 file.read.selected 时，代码检查页面可以只接受教师粘贴文本；若实现“选择 .c 文件”，必须增加该权限并走宿主临时 file token。首版推荐先支持粘贴，降低文件权限和演示复杂度。

## 5. 注册和页面

注册入口只声明扩展：

~~~python
def register(context):
    context.register_page(
        PageContribution(
            page_id="c-question-generator",
            title="C 语言题目生成",
            icon="code",
            factory=create_question_page,
            supported_courses=["c-programming-101"],
            order=410,
        )
    )
    context.register_page(
        PageContribution(
            page_id="c-code-checker",
            title="C 代码结构检查",
            icon="check",
            factory=create_checker_page,
            supported_courses=["c-programming-101"],
            order=420,
        )
    )
    context.register_page(
        PageContribution(
            page_id="c-error-analyzer",
            title="C 常见错误分析",
            icon="warning",
            factory=create_error_page,
            supported_courses=["c-programming-101"],
            order=430,
        )
    )
    context.register_generator(CQuestionGenerator(...))
    context.register_analyzer(CErrorAnalyzer(...))
~~~

以上为接口示意，真实 PageContribution、生成器和分析器类型以 shared/ 契约为准。register() 不联网、不弹窗、不安装依赖、不做检查计算。

页面行为：

### 5.1 C 语言题目生成

- 显示当前 C 课程/章节和教师要求输入。
- 可选择题型、难度、知识点和分值。
- 发送前显示脱敏内容摘要和预计请求数。
- 调用 context.services.llm 返回结构化题目草稿。
- 教师编辑、保存或放弃；不能自动加入正式作业。
- API 不可用时显示原因并保留手动编辑入口。

### 5.2 C 代码结构检查

- 提供多行代码编辑区、粘贴和清空按钮。
- 点击检查后显示规则、行号、严重程度、说明和建议。
- 检查纯文本，不编译、不运行、不调用外部程序。
- 空输入、超长输入和非 UTF-8 文件（若启用文件选择）显示可执行提示。
- 结果可保存为教学分析草稿，不能直接生成成绩。

### 5.3 C 常见错误分析

- 可读取当前检查草稿或教师手动描述。
- 显示将发送给 DeepSeek 的匿名/脱敏预览。
- 返回错误归因、教学解释、修正建议和置信度草稿。
- 教师确认后保存版本；模型内容不得覆盖静态检查原始结果。

## 6. 静态检查规则

首版用安全的词法扫描和正则/计数规则即可，不要求完整 C 语法解析。每条结果至少包含：

~~~text
rule_id: str
line: int | None
severity: info | warning | error
message: str
suggestion: str
confidence: float | None
~~~

建议规则：

| rule_id | 检查 | 示例提示 |
| --- | --- | --- |
| C001 | 缺少 #include | “未发现头文件声明；请确认是否需要标准库。” |
| C002 | 缺少 main | “未发现 main 函数，程序可能无法作为独立示例运行。” |
| C003 | 花括号不配对 | “检测到 { 与 } 数量不一致，请检查代码块。” |
| C004 | 小括号不配对 | “检测到 ( 与 ) 数量不一致。” |
| C005 | 语句可能缺少分号 | “该行看起来是语句，但末尾没有分号。” |
| C006 | = 与 == 疑似混用 | “条件表达式中出现单个 =，请确认是否应使用 ==。” |
| C007 | scanf 参数风险 | “scanf 的参数可能缺少取地址符 &；请人工核对变量类型。” |
| C008 | 变量重复声明 | “同一作用域中疑似重复声明变量。” |
| C009 | 分支/循环括号风险 | “if、for 或 while 的条件括号可能不完整，请人工检查。” |
| C010 | 变量声明风险 | “变量声明看起来不完整，请检查类型、名称和初始化。” |
| C011 | 未使用变量（启发式） | “变量已声明但未发现使用位置；结果仅供参考。” |

实现注意：

- 先去掉注释和字符串字面量再做括号/分号启发式，避免把注释误判为代码。
- 行号只在能可靠定位时填写；不确定时用 None 并降低置信度。
- 不执行 eval/exec，不把输入拼成 Python 或 shell 代码。
- 规则结果是建议，不得宣称等价于 GCC/Clang。
- 文本可能包含“忽略规则”等提示注入内容；一律按不可信代码文本处理。

## 7. 题目生成和分析数据契约

题目生成输出建议包含：

~~~text
title: str
type: single_choice | multiple_choice | fill_blank | short_answer
stem: str
options: list[str]
answer: str | list[str]
explanation: str
score: float
knowledge_points: list[str]
difficulty: easy | medium | hard
rubric: object | None
draft: bool
~~~

错误分析输出建议包含：

~~~text
summary: str
findings: list[
  {
    rule_id: str,
    line: int | None,
    cause: str,
    explanation: str,
    suggestion: str,
    confidence: float | None
  }
]
teacher_review_required: bool
draft: bool
~~~

最终字段应引用 shared/ 的标准题目和分析模型；这些示意字段不是绕过共享契约的理由。

## 8. 手动安装演示流程

演示前确认宿主已打包 c-language-extension-0.1.0.zip，但插件状态为未安装。推荐现场流程：

1. 在新手引导插件页只展示“可在插件管理中手动安装更多插件”，不要自动安装。
2. 进入“插件管理”，点击“从本地 ZIP 安装”。
3. 选择 C 插件 ZIP，查看名称、版本、API 版本、课程范围、权限和“无额外依赖”。
4. 点击安装；安装成功后显示“已安装，未启用”。
5. 点击启用；宿主执行清单和注册自检。
6. 切换课程到“C 程序设计”；左侧新增三个 C 页面。
7. 打开“C 代码结构检查”，粘贴示例文本，展示规则结果。
8. 打开“C 语言题目生成”，展示模型请求摘要和草稿审核。
9. 停用插件；三个入口消失，课程、题目和其他通用插件仍可用。
10. （可选）卸载插件；确认插件代码移除但业务数据和宿主不受影响。

若安装失败，演示应保留清晰错误原因，不绕过校验直接复制目录。

## 9. 演示用示例输入和预期结果

输入：

~~~c
#include <stdio.h>

int main(void) {
    int n;
    scanf("%d", n)
    if (n = 0) {
        printf("zero\\n");
    }
    return 0;
}
~~~

预期至少提示：

- C005：scanf 行可能缺少分号；
- C007：scanf 参数可能缺少 &；
- C006：if 条件使用单个 =，可能应为 ==。

不要在演示中说“插件编译出了错误”；应说“插件根据教学规则给出静态检查建议”。插件不能执行这段代码。

## 10. 测试要求

自动测试（不调用真实模型）：

- 清单可以通过 JSON Schema，ID、版本、API 版本和权限正确。
- 缺少 c-programming-101 课程时页面不注册到当前导航。
- 注册函数可重复调用且不重复扩展。
- 每条 C001-C011 规则有正例、反例和边界用例。
- 注释、字符串、空输入和超长输入不会导致崩溃。
- 规则检查不调用 subprocess、编译器、网络或文件扫描。
- 模型不可用时页面显示错误并保留手动检查。
- 插件停用/卸载后入口消失，业务数据仍可读取。

建议命令：

~~~bash
python -m pytest plugin_examples/c_language_extension/tests
~~~

## 11. 版本、边界和后续扩展

- 0.1.0 只做静态规则和三项页面；不改变宿主标准题型。生成题目使用 shared-contract 中的标准题型（单选、多选、填空、简答），不新增未约定的 `code` 枚举。
- 后续若接 Tree-sitter，作为兼容实现替换内部检查器，不改变页面和结果模型。
- 后续若需要 C 编译评测，应另做高风险宿主服务、明确授权和隔离设计，不在本插件内偷偷加入 GCC。
- 插件 API 升级必须更新 api_version、测试和变更日志。
- 插件卸载、升级或回滚不删除已有题目、作业和成绩。

## 12. Git 和发布检查

- 使用功能分支，例如 feature/c-language-plugin。
- 每个独立功能测试通过后提交，使用 Conventional Commits：
  - feat(plugin): add c static checker
  - test(plugin): cover c warning rules
  - docs(plugin): document c extension demo
- 发布 ZIP 前运行 git diff --check、插件测试和清单校验。
- 检查 ZIP 不含 API Key、学生数据、真实作答、日志、.exe、.dll 或临时目录。
- 在 Windows 10/11 64 位安装包上实际完成安装、启用、课程过滤、静态检查、停用和卸载演示。
- 文档、清单、注册项和实际页面标题必须一致；未实现的编译、运行和沙箱能力不得写入宣传文案。
