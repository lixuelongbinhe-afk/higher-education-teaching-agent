from frontend.onboarding.wizard import OnboardingWizard, PAGE_COURSE, PAGE_MODEL, PAGE_PLUGINS, PAGE_WELCOME


def make_wizard(qtbot, services):
    courses = services.courses.list_courses()
    names = [r.manifest.name for r in services.plugins.list_plugins()]
    wizard = OnboardingWizard(courses, names)
    qtbot.addWidget(wizard)
    return wizard


def test_wizard_has_four_pages_in_order(qtbot, services):
    wizard = make_wizard(qtbot, services)
    assert wizard.pageIds() == [PAGE_WELCOME, PAGE_PLUGINS, PAGE_MODEL, PAGE_COURSE]


def test_advanced_settings_collapsed_by_default(qtbot, services):
    wizard = make_wizard(qtbot, services)
    assert not wizard.model_page.advanced_group.isVisible()
    wizard.model_page.advanced_button.setChecked(True)
    assert wizard.model_page.advanced_group.isVisibleTo(wizard.model_page)


def test_default_model_config_is_deepseek(qtbot, services):
    wizard = make_wizard(qtbot, services)
    config = wizard.model_config()
    assert config.provider.value == "deepseek"
    assert config.model == "deepseek-chat"
    assert config.base_url.startswith("https://")


def test_api_key_skippable(qtbot, services):
    wizard = make_wizard(qtbot, services)
    wizard.model_page.skip_check.setChecked(True)
    assert wizard.api_skipped()
    assert wizard.model_page.validatePage()


def test_public_http_rejected_without_localhost_exception(qtbot, services):
    wizard = make_wizard(qtbot, services)
    wizard.model_page.api_key_edit.setText("sk-test-key")
    wizard.model_page.advanced_button.setChecked(True)
    wizard.model_page.base_url_edit.setText("http://example.com")
    assert not wizard.model_page.validatePage()
    assert "HTTPS" in wizard.model_page.test_result_label.text()


def test_course_defaults_to_python_and_no_placeholder_wording(qtbot, services):
    wizard = make_wizard(qtbot, services)
    assert wizard.selected_course_id() == "python-functions-101"
    titles = [wizard.course_page.course_list.item(i).text()
              for i in range(wizard.course_page.course_list.count())]
    assert any("Python" in t for t in titles)
    assert any("C" in t for t in titles)
    assert not any("占位" in t for t in titles)


def test_course_page_requires_selection(qtbot, services):
    wizard = make_wizard(qtbot, services)
    assert wizard.course_page.validatePage()
    wizard.course_page.course_list.setCurrentRow(-1)
    assert not wizard.course_page.validatePage()
