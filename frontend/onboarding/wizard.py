"""四屏新手引导：欢迎、插件说明、模型配置、课程选择。

- API Key 可跳过；高级接口设置默认折叠；
- 不自动测试或消耗额度；内置课程无需导入；
- 文案不出现“占位课程”。
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from shared.enums import ApiAvailability
from shared.models import ModelConfig

PAGE_WELCOME = 0
PAGE_PLUGINS = 1
PAGE_MODEL = 2
PAGE_COURSE = 3


class WelcomePage(QWizardPage):
    def __init__(self, parent: QWizard | None = None) -> None:
        super().__init__(parent)
        self.setTitle("欢迎使用高校教学智能体")
        self.setSubTitle("面向高校教师的可插拔教学辅助工作台")
        layout = QVBoxLayout(self)
        text = QLabel(
            "本产品帮助高校教师完成备课、出题、批改和学情分析。\n\n"
            "· 教师端、单机运行，数据保存在本机；\n"
            "· 支持多课程切换，内置 Python 函数第一课、大学语文、C 程序设计；\n"
            "· 默认能力由插件提供，可手动安装更多插件；\n"
            "· AI 生成内容始终是草稿，教师确认后才成为正式结果。"
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        layout.addStretch(1)


class PluginsPage(QWizardPage):
    def __init__(self, plugin_names: list[str], parent: QWizard | None = None) -> None:
        super().__init__(parent)
        self.setTitle("默认教学插件")
        self.setSubTitle("首版预装以下插件，均可在插件管理中启停。")
        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        for name in plugin_names:
            item = QListWidgetItem(f"{name} — 已安装并启用")
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)
        note = QLabel("可在“插件管理”中手动安装更多本地插件（如 C 语言教学扩展）。")
        note.setWordWrap(True)
        layout.addWidget(note)


class ModelConfigPage(QWizardPage):
    """DeepSeek 配置：可跳过；高级接口设置默认折叠。"""

    def __init__(self, config: ModelConfig | None = None,
                 parent: QWizard | None = None) -> None:
        super().__init__(parent)
        self.setTitle("模型配置（可跳过）")
        self.setSubTitle("默认使用 DeepSeek。配置不会在启动时自动测试或消耗额度。")
        self._config = config or ModelConfig()
        self.test_requested = False

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-…（留空表示暂不配置，可稍后在设置中填写）")
        form.addRow("API Key", self.api_key_edit)

        self.skip_check = QCheckBox("暂不配置，跳过（AI 功能将显示未配置）")
        form.addRow("", self.skip_check)
        layout.addLayout(form)

        # 高级接口设置：默认折叠
        self.advanced_button = QPushButton("高级接口设置 ▾")
        self.advanced_button.setCheckable(True)
        self.advanced_button.setFlat(True)
        self.advanced_group = QGroupBox("高级接口设置")
        self.advanced_group.setVisible(False)
        advanced_form = QFormLayout(self.advanced_group)
        self.base_url_edit = QLineEdit(self._config.base_url)
        self.model_edit = QLineEdit(self._config.model)
        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("例如 http://127.0.0.1:7890（可选）")
        self.allow_http_check = QCheckBox("允许 http://localhost 例外（仅限本机调试）")
        advanced_form.addRow("Base URL", self.base_url_edit)
        advanced_form.addRow("模型", self.model_edit)
        advanced_form.addRow("代理", self.proxy_edit)
        advanced_form.addRow("", self.allow_http_check)
        self.advanced_button.toggled.connect(self.advanced_group.setVisible)
        layout.addWidget(self.advanced_button)
        layout.addWidget(self.advanced_group)

        test_row = QHBoxLayout()
        self.test_button = QPushButton("测试连接")
        self.test_result_label = QLabel("")
        self.test_result_label.setWordWrap(True)
        test_row.addWidget(self.test_button)
        test_row.addWidget(self.test_result_label, 1)
        layout.addLayout(test_row)
        self.test_button.clicked.connect(self._on_test_clicked)
        layout.addStretch(1)

    def _on_test_clicked(self) -> None:
        self.test_requested = True

    def build_config(self) -> ModelConfig:
        return ModelConfig(
            base_url=self.base_url_edit.text().strip() or "https://api.deepseek.com",
            model=self.model_edit.text().strip() or "deepseek-chat",
            api_key=self.api_key_edit.text().strip() or None,
            proxy=self.proxy_edit.text().strip() or None,
            allow_local_http=self.allow_http_check.isChecked(),
        )

    def validatePage(self) -> bool:
        config = self.build_config()
        if config.api_key and not self.skip_check.isChecked():
            url = config.base_url
            if url.startswith("http://") and not (
                config.allow_local_http and url.startswith("http://localhost")
            ):
                self.test_result_label.setText(
                    "公网地址必须使用 HTTPS；仅允许明确开启 http://localhost 例外。")
                return False
        return True


class CourseSelectPage(QWizardPage):
    def __init__(self, courses: list, parent: QWizard | None = None) -> None:
        super().__init__(parent)
        self.setTitle("选择课程")
        self.setSubTitle("内置课程无需导入即可使用。")
        layout = QVBoxLayout(self)
        self.course_list = QListWidget()
        self._courses = courses
        for course in courses:
            item = QListWidgetItem(course.title)
            item.setToolTip(course.description)
            self.course_list.addItem(item)
        if courses:
            self.course_list.setCurrentRow(0)
        layout.addWidget(self.course_list)
        self.description_label = QLabel("")
        self.description_label.setWordWrap(True)
        layout.addWidget(self.description_label)
        self.course_list.currentRowChanged.connect(self._on_row_changed)
        if courses:
            self._on_row_changed(0)

    def _on_row_changed(self, row: int) -> None:
        if 0 <= row < len(self._courses):
            course = self._courses[row]
            topics = "、".join(course.topics)
            self.description_label.setText(
                f"{course.description}\n主要内容：{topics}")

    def selected_course_id(self) -> str | None:
        row = self.course_list.currentRow()
        if 0 <= row < len(self._courses):
            return self._courses[row].course_id
        return None

    def validatePage(self) -> bool:
        return self.selected_course_id() is not None


class OnboardingWizard(QWizard):
    """四屏引导；结果通过 model_config / selected_course_id 读取。"""

    def __init__(self, courses: list, plugin_names: list[str],
                 config: ModelConfig | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("高校教学智能体 - 初始设置")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(640, 480)

        self.welcome_page = WelcomePage(self)
        self.plugins_page = PluginsPage(plugin_names, self)
        self.model_page = ModelConfigPage(config, self)
        self.course_page = CourseSelectPage(courses, self)

        self.setPage(PAGE_WELCOME, self.welcome_page)
        self.setPage(PAGE_PLUGINS, self.plugins_page)
        self.setPage(PAGE_MODEL, self.model_page)
        self.setPage(PAGE_COURSE, self.course_page)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)

    def model_config(self) -> ModelConfig:
        return self.model_page.build_config()

    def api_skipped(self) -> bool:
        return self.model_page.skip_check.isChecked() or not self.model_config().api_key

    def selected_course_id(self) -> str | None:
        return self.course_page.selected_course_id()
