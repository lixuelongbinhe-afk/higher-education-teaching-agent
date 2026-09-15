"""QApplication 启动入口：全局异常处理、QSS、引导流程。"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from frontend.main_window import MainWindow
from frontend.onboarding.wizard import OnboardingWizard
from frontend.resources import load_stylesheet
from frontend.state import AppState
from shared.models import SetContextRequest

logger = logging.getLogger(__name__)

APP_NAME = "高校教学智能体"
ORG_NAME = "HigherEducationTeachingAgent"


def create_application(argv: list[str] | None = None) -> QApplication:
    QCoreApplication.setOrganizationName(ORG_NAME)
    QCoreApplication.setApplicationName(APP_NAME)
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setStyleSheet(load_stylesheet())

    def excepthook(exc_type, exc_value, exc_tb) -> None:
        logger.exception("未捕获异常", exc_info=(exc_type, exc_value, exc_tb))
        QMessageBox.critical(
            None, "发生错误",
            f"程序遇到未处理的错误：{exc_value}\n其他功能可能仍可使用，请查看日志。")

    sys.excepthook = excepthook
    return app


def run(argv: list[str] | None = None, *,
        force_onboarding: bool = False,
        services=None) -> int:
    app = create_application(argv)
    owns_services = services is None
    if owns_services:
        # Import lazily so frontend unit tests and lightweight tooling can use
        # the UI without importing optional database/LLM dependencies.
        from backend import ApplicationContainer

        services = ApplicationContainer()

    try:
        app_state = AppState(
            services.projects.get_context(),
            services.llm.get_status(),
            bus=services.bus,
        )

        # 首次启动（或无有效上下文）时显示四屏引导
        need_onboarding = force_onboarding or app_state.current_course_id is None
        if need_onboarding:
            courses = services.courses.list_courses()
            plugin_names = [r.manifest.name for r in services.plugins.list_plugins()]
            wizard = OnboardingWizard(courses, plugin_names,
                                      services.llm.config, None)
            if wizard.exec() != QDialog.DialogCode.Accepted:
                return 0
            services.llm.save_config(wizard.model_config())
            course_id = wizard.selected_course_id()
            if course_id:
                services.projects.set_context(SetContextRequest(course_id=course_id))

        window = MainWindow(app_state, services)
        window.show()
        return app.exec()
    finally:
        if owns_services:
            services.close()


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
