from __future__ import annotations

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import ApplicationContainer
from backend.errors import BackendServiceError
from backend.plugins.host import HostServiceRegistry, PageContribution, PluginContext
from shared.enums import ErrorCode, ExtensionPoint, PluginState, TaskState
from shared.models import ContentQuery, PluginManifest


def _plugin_zip(
    path: Path,
    *,
    plugin_id: str = "example.c-extension",
    version: str = "0.1.0",
    source: str = "def register(context):\n    return None\n",
    extension_points: list[str] | None = None,
    permissions: list[str] | None = None,
    dependencies: list[str] | None = None,
    wheel_names: list[str] | None = None,
) -> Path:
    manifest = {
        "schema_version": "1.0",
        "id": plugin_id,
        "name": "C 语言教学扩展",
        "version": version,
        "entrypoint": "plugin:register",
        "api_version": "1.0",
        "builtin": False,
        "supported_courses": ["c-programming-101"],
        "extension_points": extension_points or [],
        "permissions": permissions or [],
        "dependencies": dependencies or [],
        "description": "静态教学分析",
    }
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("c-extension/plugin.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr("c-extension/plugin.py", source)
        for wheel_name in wheel_names or []:
            archive.writestr(f"c-extension/wheels/{wheel_name}", b"placeholder")
    return path


def test_local_plugin_install_enable_filter_and_disable(services, tmp_path: Path):
    source = _plugin_zip(tmp_path / "plugin.zip")
    handle = services.plugins.install_local(source)
    assert services.tasks.get(handle.task_id).state is TaskState.SUCCEEDED
    record = next(item for item in services.plugins.list_plugins() if item.plugin_id == "example.c-extension")
    assert record.state is PluginState.INSTALLED
    enabled = services.plugins.set_enabled(record.plugin_id, True)
    assert enabled.state is PluginState.ENABLED
    assert enabled.manifest.supports_course("c-programming-101")
    assert not enabled.manifest.supports_course("python-functions-101")


def test_plugin_zip_traversal_is_isolated_as_failed_task(services, tmp_path: Path):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../plugin.json", "{}")
    handle = services.plugins.install_local(path)
    task = services.tasks.get(handle.task_id)
    assert task.state is TaskState.FAILED
    assert task.error.code is ErrorCode.PLUGIN_INVALID


def test_plugin_registration_blocks_obvious_process_access(services, tmp_path: Path):
    source = _plugin_zip(tmp_path / "unsafe.zip", plugin_id="example.unsafe", source="import subprocess\ndef register(context):\n    subprocess.run(['echo'])\n")
    handle = services.plugins.install_local(source)
    task = services.tasks.get(handle.task_id)
    assert task.state is TaskState.FAILED
    assert task.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED
    assert all(item.plugin_id != "example.unsafe" for item in services.plugins.list_plugins())


def test_host_service_permission_is_enforced(services):
    registry = HostServiceRegistry(services, set())
    with pytest.raises(BackendServiceError) as caught:
        _ = registry.llm
    assert caught.value.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED


def test_plugin_llm_proxy_can_list_modes_but_not_read_registry(services):
    registry = HostServiceRegistry(services, {"llm.generate"})

    assert [mode.mode.value for mode in registry.llm.list_modes()] == ["general"]
    with pytest.raises(BackendServiceError) as caught:
        _ = registry.llm._skill_registry
    assert caught.value.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED


def test_host_read_permission_cannot_reach_mutating_methods(services):
    registry = HostServiceRegistry(services, {"content.read", "grading.write", "llm.generate"})
    assert registry.content.list_content(ContentQuery()).total == 0
    with pytest.raises(BackendServiceError) as content_error:
        _ = registry.content.save_draft
    assert content_error.value.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED
    with pytest.raises(BackendServiceError) as final_score_error:
        _ = registry.grading.confirm_teacher_scores
    assert final_score_error.value.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED
    with pytest.raises(BackendServiceError) as config_error:
        _ = registry.llm.config
    assert config_error.value.error.code is ErrorCode.PLUGIN_PERMISSION_DENIED


def test_plugin_context_enforces_storage_permission_and_idempotent_registration(services):
    manifest = PluginManifest(
        id="example.context",
        name="上下文测试",
        version="1.0.0",
        extension_points=[ExtensionPoint.PAGE],
    )
    context = PluginContext(manifest, services, services.bus, services.paths.plugin_data)
    with pytest.raises(BackendServiceError):
        context.storage.get("key")
    contribution = PageContribution("example.context.page", "页面", lambda: None)
    context.register_page(contribution)
    context.register_page(contribution)
    assert len(context.contributions) == 1


def test_dependency_requirement_matches_normalized_wheel_name(services, tmp_path: Path):
    source = _plugin_zip(
        tmp_path / "dependency.zip",
        plugin_id="example.dependency",
        dependencies=["example-lib>=1.0"],
        wheel_names=["example_lib-1.2.0-py3-none-any.whl"],
    )
    handle = services.plugins.install_local(source)
    assert services.tasks.get(handle.task_id).state is TaskState.SUCCEEDED
    with pytest.raises(BackendServiceError) as caught:
        services.plugins.set_enabled("example.dependency", True)
    assert caught.value.error.code is ErrorCode.PLUGIN_DEPENDENCY_MISSING


def test_dependency_install_stages_changes_and_preserves_previous_on_failure(
    services, tmp_path: Path, monkeypatch
):
    source = _plugin_zip(
        tmp_path / "dependency-install.zip",
        plugin_id="example.atomic-dependency",
        dependencies=["example-lib>=1.0"],
        wheel_names=["example_lib-1.2.0-py3-none-any.whl"],
    )
    handle = services.plugins.install_local(source)
    assert services.tasks.get(handle.task_id).state is TaskState.SUCCEEDED
    wheel = tmp_path / "example_lib-1.2.0-py3-none-any.whl"
    wheel.write_bytes(b"placeholder")
    target = services.paths.plugin_dependencies / "example.atomic-dependency"
    target.mkdir()
    (target / "old-marker.txt").write_text("old", encoding="utf-8")

    def failed_install(command, **_kwargs):
        staging = Path(command[command.index("--target") + 1])
        (staging / "partial.txt").write_text("partial", encoding="utf-8")
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr("backend.plugins.host.subprocess.run", failed_install)
    with pytest.raises(BackendServiceError) as caught:
        services.plugins.install_dependencies("example.atomic-dependency", [wheel], confirmed=True)
    assert caught.value.error.code is ErrorCode.PLUGIN_DEPENDENCY_MISSING
    assert (target / "old-marker.txt").read_text(encoding="utf-8") == "old"
    assert not (target / "partial.txt").exists()

    def successful_install(command, **_kwargs):
        staging = Path(command[command.index("--target") + 1])
        (staging / "example_lib-1.2.0.dist-info").mkdir()
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("backend.plugins.host.subprocess.run", successful_install)
    services.plugins.install_dependencies("example.atomic-dependency", [wheel], confirmed=True)
    assert (target / "example_lib-1.2.0.dist-info").is_dir()
    assert not (target / "old-marker.txt").exists()


def test_failed_upgrade_restores_code_manifest_state_and_private_data(services, tmp_path: Path):
    old_source = "def register(context):\n    context.storage.set('marker', 'old')\n"
    new_source = "def register(context):\n    context.storage.set('marker', 'new')\n    raise RuntimeError('migration failed')\n"
    first = _plugin_zip(
        tmp_path / "v1.zip",
        plugin_id="example.rollback",
        version="1.0.0",
        source=old_source,
        permissions=["storage.private"],
    )
    assert services.tasks.get(services.plugins.install_local(first).task_id).state is TaskState.SUCCEEDED
    services.plugins.set_enabled("example.rollback", True)

    upgrade = _plugin_zip(
        tmp_path / "v2.zip",
        plugin_id="example.rollback",
        version="1.1.0",
        source=new_source,
        permissions=["storage.private"],
    )
    task = services.plugins.install_local(upgrade)

    assert services.tasks.get(task.task_id).state is TaskState.FAILED
    record = next(item for item in services.plugins.list_plugins() if item.plugin_id == "example.rollback")
    assert record.manifest.version == "1.0.0"
    assert record.state is PluginState.ENABLED
    installed_source = (services.paths.plugins / "example.rollback" / "plugin.py").read_text(encoding="utf-8")
    assert "'old'" in installed_source and "'new'" not in installed_source
    storage = json.loads((services.paths.plugin_data / "example.rollback.json").read_text(encoding="utf-8"))
    assert storage["marker"] == "old"


def test_enabled_plugin_is_loaded_after_application_restart(tmp_path: Path):
    data_dir = tmp_path / "restart-app"
    source = _plugin_zip(
        tmp_path / "page.zip",
        plugin_id="example.page-plugin",
        extension_points=["page"],
        source=(
            "from backend.plugins import PageContribution\n"
            "def create_page(*args):\n    return None\n"
            "def register(context):\n"
            "    context.register_page(PageContribution('example.c-page', 'C 静态分析', create_page, ('c-programming-101',)))\n"
        ),
    )
    with ApplicationContainer(data_dir=data_dir) as first:
        handle = first.plugins.install_local(source)
        assert first.tasks.get(handle.task_id).state is TaskState.SUCCEEDED
        first.plugins.set_enabled("example.page-plugin", True)

    with ApplicationContainer(data_dir=data_dir) as restarted:
        pages = restarted.plugins.get_page_contributions("c-programming-101")
        assert [page.page_id for page in pages] == ["example.c-page"]
        assert restarted.plugins.get_page_contributions("python-functions-101") == []


def test_unknown_permission_and_api_version_rejected(services):
    bad_permission = PluginManifest(id="example.bad", name="坏插件", version="1.0.0", permissions=["disk.scan"])
    with pytest.raises(BackendServiceError):
        services.plugins.register_third_party(bad_permission)
    bad_api = PluginManifest(id="example.old", name="旧插件", version="1.0.0", api_version="2.0")
    with pytest.raises(BackendServiceError):
        services.plugins.register_third_party(bad_api)
    bad_version = PluginManifest(id="example.version", name="版本错误", version="v1")
    with pytest.raises(BackendServiceError):
        services.plugins.register_third_party(bad_version)
