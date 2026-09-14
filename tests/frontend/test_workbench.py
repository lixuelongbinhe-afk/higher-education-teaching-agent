from frontend.pages.workbench import WorkbenchPage


def test_workbench_shows_context_and_demo_buttons(qtbot, app_state, services):
    page = WorkbenchPage(app_state, services)
    qtbot.addWidget(page)
    text = page.context_label.text()
    assert "当前项目" in text and "当前课程" in text and "DeepSeek" in text
    assert page.demo_load_button.text() == "加载演示项目"


def test_demo_project_isolated_and_resettable(services):
    before = services.projects.list_projects().total
    demo = services.projects.load_demo_project()
    assert services.projects.list_projects().total == before + 1
    assert demo.is_demo
    classes = services.projects.list_classes(demo.id)
    assert len(classes) == 1 and classes[0].student_count == 3
    services.projects.reset_demo_project()
    assert services.projects.list_projects().total == before


def test_outline_page_autosave_draft(qtbot, app_state, services):
    from frontend.pages.outline import OutlinePage
    page = OutlinePage(app_state, services)
    qtbot.addWidget(page)
    page.editor.set_markdown("# 函数调用\n调用语法说明")
    page._on_editor_changed(page.editor.markdown())
    page.autosaver.flush()
    assert page.content_id is not None
    from shared.models import ContentQuery, ContentType
    result = services.contents.list_content(ContentQuery(content_type=ContentType.OUTLINE))
    assert result.total == 1
    assert result.items[0].status.value == "draft"


def test_lesson_plan_save_version_increments(qtbot, app_state, services):
    from frontend.pages.lesson_plan import LessonPlanPage
    page = LessonPlanPage(app_state, services)
    qtbot.addWidget(page)
    page.title_edit.setText("函数第一课教案")
    page.editor.set_markdown("## 教学目标")
    page._on_save_version()
    assert "v2" in page.autosave_label.text()  # 草稿 v1 -> 发布 v2
    page.editor.set_markdown("## 教学目标（修订）")
    page._on_save_version()
    assert "v3" in page.autosave_label.text()
