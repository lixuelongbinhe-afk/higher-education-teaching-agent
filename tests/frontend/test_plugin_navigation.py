from shared.enums import PluginState
from shared.models import PluginManifest
from frontend.pages.builtin_pages import builtin_contributions


def test_six_builtin_pages_registered():
    contributions = builtin_contributions()
    assert len(contributions) == 6
    ids = {c.page_id for c in contributions}
    assert ids == {
        "builtin.lesson-plan", "builtin.outline", "builtin.knowledge-map",
        "builtin.exam-builder", "builtin.grading", "builtin.analytics",
    }


def test_manifest_course_filter():
    manifest = PluginManifest(
        id="example.c-language-extension", name="C 语言教学扩展",
        version="0.1.0", supported_courses=["c-programming-101"])
    assert manifest.supports_course("c-programming-101")
    assert not manifest.supports_course("python-functions-101")
    generic = PluginManifest(id="example.generic", name="通用", version="1.0.0")
    assert generic.supports_course("python-functions-101")
    assert generic.supports_course(None) is True


def test_unknown_permission_rejected():
    manifest = PluginManifest(
        id="example.bad", name="坏插件", version="1.0.0",
        permissions=["storage.private", "disk.scan"])
    assert manifest.unknown_permissions() == ["disk.scan"]


def test_navigation_filters_disabled_plugin(qtbot, app_state, services):
    from frontend.main_window import MainWindow
    window = MainWindow(app_state, services)
    qtbot.addWidget(window)
    assert "builtin.lesson-plan" in window.navigation.visible_page_ids()
    services.plugins.set_enabled("builtin.lesson-plan", False)
    assert "builtin.lesson-plan" not in window.navigation.visible_page_ids()
    services.plugins.set_enabled("builtin.lesson-plan", True)
    assert "builtin.lesson-plan" in window.navigation.visible_page_ids()


def test_third_party_plugin_page_appears_only_for_supported_course(qtbot, app_state, services):
    from PySide6.QtWidgets import QLabel
    from frontend.main_window import MainWindow
    from frontend.pages.builtin_pages import PageContribution
    from shared.models import PluginManifest, SetContextRequest

    manifest = PluginManifest(
        id="example.c-language-extension", name="C 语言教学扩展",
        version="0.1.0", supported_courses=["c-programming-101"])
    services.plugins.register_third_party(manifest)
    services.plugins.set_enabled(manifest.id, True)

    window = MainWindow(app_state, services)
    qtbot.addWidget(window)
    window._contributions["example.c-page"] = PageContribution(
        "example.c-page", "C 题目生成",
        lambda state, svc, parent=None: QLabel("C page"),
        supported_courses=("c-programming-101",),
        plugin_id=manifest.id)
    services.projects.set_context(SetContextRequest(course_id="python-functions-101"))
    assert "example.c-page" not in window.navigation.visible_page_ids()
    services.projects.set_context(SetContextRequest(course_id="c-programming-101"))
    assert "example.c-page" in window.navigation.visible_page_ids()


def test_plugin_page_exception_isolated(qtbot, app_state, services):
    from frontend.main_window import MainWindow, PluginErrorPage
    from frontend.pages.builtin_pages import PageContribution

    window = MainWindow(app_state, services)
    qtbot.addWidget(window)

    def bad_factory(state, svc, parent=None):
        raise RuntimeError("插件内部错误")

    window._contributions["bad.plugin.page"] = PageContribution(
        "bad.plugin.page", "坏页面", bad_factory, plugin_id="bad.plugin")
    window.rebuild_navigation()
    window.show_page("bad.plugin.page")
    page = window._pages["bad.plugin.page"]
    assert isinstance(page, PluginErrorPage)
    assert page.banner.isVisibleTo(page)
    window.show_page("workbench")
    assert window.stack.currentWidget() is window._pages["workbench"]
