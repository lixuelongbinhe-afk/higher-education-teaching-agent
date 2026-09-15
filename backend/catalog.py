"""内置课程、插件和演示夹具。

这是宿主目录的只读产品数据，不依赖前端存根；课程内容仍通过服务写入
项目数据库，便于测试和演示时追溯。
"""

from __future__ import annotations

from uuid import UUID, uuid4

from shared.enums import ExtensionPoint, QuestionType
from shared.models import CourseSummary, PluginManifest, Question, QuestionOption


BUILTIN_COURSES: tuple[CourseSummary, ...] = (
    CourseSummary(
        course_id="python-functions-101",
        version="1.0.0",
        title="Python 程序设计：函数第一课",
        description="面向大学一年级零基础学生：函数定义、调用、参数、返回值。",
        topics=["函数定义", "函数调用", "参数", "返回值"],
    ),
    CourseSummary(
        course_id="chinese-language-101",
        version="1.0.0",
        title="大学语文",
        description="高校通识大学语文课程。",
        topics=["现代文阅读", "写作基础"],
    ),
    CourseSummary(
        course_id="c-programming-101",
        version="1.0.0",
        title="C 程序设计",
        description="C 语言基础课程，可通过 C 语言教学扩展插件增强。",
        topics=["数据类型", "控制结构", "函数"],
    ),
)


def _manifest(
    plugin_id: str,
    name: str,
    points: list[ExtensionPoint],
    permissions: list[str],
    description: str,
) -> PluginManifest:
    return PluginManifest(
        id=plugin_id,
        name=name,
        version="1.0.0",
        builtin=True,
        extension_points=points,
        permissions=permissions,
        description=description,
    )


BUILTIN_PLUGINS: tuple[PluginManifest, ...] = (
    _manifest(
        "builtin.lesson-plan",
        "备课教案",
        [ExtensionPoint.PAGE, ExtensionPoint.GENERATOR],
        ["course.read", "content.read", "content.write", "llm.generate", "export.write", "task.create"],
        "生成和编辑结构化教案草稿，支持版本化和 Word 导出。",
    ),
    _manifest(
        "builtin.outline",
        "课件提纲",
        [ExtensionPoint.PAGE],
        ["course.read", "content.read", "content.write"],
        "树形课件提纲编辑与预览；不生成或导出 PPT。",
    ),
    _manifest(
        "builtin.knowledge-map",
        "知识点梳理",
        [ExtensionPoint.PAGE, ExtensionPoint.ANALYZER],
        ["course.read", "content.read", "content.write", "export.write"],
        "知识点结构、定义、示例、关系与易错点梳理。",
    ),
    _manifest(
        "builtin.exam-builder",
        "组卷出题",
        [ExtensionPoint.PAGE, ExtensionPoint.GENERATOR],
        ["course.read", "content.read", "content.write", "llm.generate", "task.create"],
        "混合题型组卷，确认后保存不可变题目快照。",
    ),
    _manifest(
        "builtin.grading",
        "作业批改",
        [ExtensionPoint.PAGE, ExtensionPoint.GRADER],
        ["grading.read", "grading.write", "llm.generate", "task.create"],
        "导入作答、机器初评和教师终评；终评确认后才计入成绩。",
    ),
    _manifest(
        "builtin.analytics",
        "学情分析",
        [ExtensionPoint.PAGE, ExtensionPoint.ANALYZER],
        ["analytics.read", "project.read"],
        "成绩趋势、薄弱知识点、预警和个性化建议。",
    ),
)


def demo_questions(project_id: UUID, course_id: str = "python-functions-101") -> list[Question]:
    def make(question_type: QuestionType, number: str, stem: str, *, answer: dict, knowledge_ids: list[str], options: list[dict] | None = None, tests: list[dict] | None = None) -> Question:
        answer_value = dict(answer)
        if tests is not None:
            answer_value["tests"] = tests
        return Question(
            question_id=uuid4(),
            project_id=project_id,
            course_id=course_id,
            type=question_type,
            display_no=number,
            stem=stem,
            options=[QuestionOption.model_validate(item) for item in (options or [])],
            answer=answer_value,
            rubric={"max_score": 10, "points": []},
            metadata={"knowledge_ids": knowledge_ids},
        )

    choice = [
        {"key": "A", "text": "func"},
        {"key": "B", "text": "def"},
        {"key": "C", "text": "function"},
        {"key": "D", "text": "define"},
    ]
    return [
        make(QuestionType.SINGLE_CHOICE, "1", "下列哪个关键字用于定义函数？", answer={"keys": ["B"]}, knowledge_ids=["函数定义"], options=choice),
        make(QuestionType.SINGLE_CHOICE, "2", "函数使用哪个语句返回结果？", answer={"keys": ["A"]}, knowledge_ids=["返回值"], options=[{"key": "A", "text": "return"}, {"key": "B", "text": "yield"}, {"key": "C", "text": "print"}, {"key": "D", "text": "break"}]),
        make(QuestionType.FILL_BLANK, "3", "函数定义以 def 开头，后跟函数名和______。", answer={"text": "参数列表（圆括号）", "accepted": ["参数列表", "圆括号"]}, knowledge_ids=["参数"]),
        make(QuestionType.FILL_BLANK, "4", "调用函数 add(1, 2) 时，1 和 2 被称为______。", answer={"text": "实际参数（实参）", "accepted": ["实际参数", "实参"]}, knowledge_ids=["参数"]),
        make(QuestionType.SHORT_ANSWER, "5", "简述形式参数和实际参数的区别。", answer={"reference": "形参在定义时声明，实参在调用时传入。"}, knowledge_ids=["参数"]),
        make(QuestionType.SHORT_ANSWER, "6", "说明 return 语句的两个作用。", answer={"reference": "返回结果并结束函数执行。"}, knowledge_ids=["返回值"]),
        make(QuestionType.PYTHON_CODE, "7", "编写函数 add(a, b)，返回两个数的和。", answer={}, knowledge_ids=["函数定义", "返回值"], tests=[{"args": [1, 2], "expect": 3}, {"args": [-1, 1], "expect": 0}]),
        make(QuestionType.PYTHON_CODE, "8", "编写函数 is_even(n)，判断整数是否为偶数，返回布尔值。", answer={}, knowledge_ids=["返回值"], tests=[{"args": [4], "expect": True}, {"args": [3], "expect": False}]),
    ]
