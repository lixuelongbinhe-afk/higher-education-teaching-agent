"""可信安装模式的插件宿主。"""

from __future__ import annotations

import importlib.util
import ast
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable
from uuid import UUID, uuid4

from sqlalchemy import select

from shared.enums import ErrorCode, ExtensionPoint, PluginState, TaskKind
from shared.events import EventBus
from shared.events.base import PLUGIN_STATE_CHANGED, PluginStateChangedPayload
from shared.models import ALLOWED_PERMISSIONS, PluginManifest, PluginRecord

from backend.db.models import PluginRecord as PluginRow
from backend.errors import BackendServiceError, make_error, not_found, validation
from backend.services.base import ServiceBase
from backend.utils import json_dumps, json_loads

logger = logging.getLogger("higher_education_teaching_agent.plugins")
API_VERSION = "1.0"
MAX_PLUGIN_ZIP = 100 * 1024 * 1024
PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{2,63}$")
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")
DEPENDENCY_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
ENTRYPOINT_RE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*$")


def _normalized_distribution(value: str) -> str:
    return re.sub(r"[-_.]+", "_", value).lower()


def _dependency_name(requirement: str) -> str | None:
    match = DEPENDENCY_NAME_RE.match(requirement)
    return _normalized_distribution(match.group(1)) if match else None


def _semver_key(value: str) -> tuple[int, int, int, int, str]:
    match = SEMVER_RE.fullmatch(value)
    if match is None:
        raise ValueError(value)
    major, minor, patch, prerelease = match.groups()
    # A release sorts after its pre-release with the same numeric components.
    return int(major), int(minor), int(patch), 1 if prerelease is None else 0, prerelease or ""


@dataclass(frozen=True, slots=True)
class PageContribution:
    page_id: str
    title: str
    factory: Callable[..., Any]
    supported_courses: tuple[str, ...] = ()
    order: int = 300
    icon: str | None = None

    def supports_course(self, course_id: str | None) -> bool:
        return not self.supported_courses or course_id in self.supported_courses


@dataclass(frozen=True, slots=True)
class GeneratorContribution:
    generator_id: str
    title: str
    run: Callable[..., Any]
    supported_courses: tuple[str, ...] = ()
    input_model: Any | None = None
    output_model: Any | None = None


@dataclass(frozen=True, slots=True)
class GraderContribution:
    grader_id: str
    grade: Callable[..., Any]
    question_types: tuple[str, ...] = ()
    supported_courses: tuple[str, ...] = ()
    rubric_model: Any | None = None


@dataclass(frozen=True, slots=True)
class AnalyzerContribution:
    analyzer_id: str
    analyze: Callable[..., Any]
    supported_courses: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExporterContribution:
    exporter_id: str
    title: str
    export: Callable[..., Any]
    formats: tuple[str, ...] = ()
    supported_courses: tuple[str, ...] = ()


class NamespacedStorage:
    def __init__(self, root: Path, plugin_id: str):
        self.path = root / f"{plugin_id.replace('/', '_')}.json"
        self._values = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def set(self, key: str, value: Any) -> None:
        json.dumps(value)
        self._values[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._save()

    def delete(self, key: str) -> None:
        self._values.pop(key, None)
        self._save()

    def _save(self) -> None:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(self._values, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)


class AuthorizedFileAccess:
    """只允许宿主显式发放的临时 token。"""

    def __init__(self) -> None:
        self._tokens: dict[str, Path] = {}

    def _grant(self, path: Path) -> str:
        token = UUID(int=__import__("secrets").randbits(128)).hex
        self._tokens[token] = path.resolve()
        return token

    def read_selected(self, token: str) -> bytes:
        path = self._tokens.get(token)
        if path is None:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "文件访问授权已失效。"))
        try:
            return path.read_bytes()
        except OSError as exc:
            raise BackendServiceError(make_error(ErrorCode.NOT_FOUND, "无法读取已选择的文件。")) from exc

    def revoke(self, token: str) -> None:
        self._tokens.pop(token, None)


class SafePluginLogger:
    def __init__(self, plugin_id: str):
        self._logger = logging.getLogger(f"higher_education_teaching_agent.plugin.{plugin_id}")
        self.plugin_id = plugin_id

    def info(self, message: str, **fields: Any) -> None:
        self._logger.info("plugin=%s %s %s", self.plugin_id, message, self._safe(fields))

    def warning(self, message: str, **fields: Any) -> None:
        self._logger.warning("plugin=%s %s %s", self.plugin_id, message, self._safe(fields))

    def error(self, message: str, **fields: Any) -> None:
        self._logger.error("plugin=%s %s %s", self.plugin_id, message, self._safe(fields))

    @staticmethod
    def _safe(fields: dict[str, Any]) -> dict[str, Any]:
        forbidden = {"api_key", "key", "prompt", "response", "answer", "code", "display_name"}
        return {key: ("[已省略]" if key.lower() in forbidden else value) for key, value in fields.items()}


class _DeniedCapability:
    def __init__(self, permission: str):
        self._permission = permission

    def __getattr__(self, _name: str) -> Any:
        raise BackendServiceError(
            make_error(
                ErrorCode.PLUGIN_PERMISSION_DENIED,
                f"插件未声明 {self._permission} 权限。",
                {"permission": self._permission},
            )
        )


class _ServiceProxy:
    def __init__(self, target: Any, allowed_methods: set[str], permission: str):
        self._target = target
        self._allowed_methods = frozenset(allowed_methods)
        self._permission = permission

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or name not in self._allowed_methods:
            raise BackendServiceError(
                make_error(
                    ErrorCode.PLUGIN_PERMISSION_DENIED,
                    f"插件无权调用 {name}。",
                    {"permission": self._permission, "method": name},
                )
            )
        return getattr(self._target, name)


class _PluginEvents:
    """Plugins may subscribe to shared notifications but cannot forge them."""

    def __init__(self, bus: EventBus):
        self._bus = bus

    def subscribe(self, event_name: str, callback: Callable[..., Any]):
        from shared.events.base import EVENT_PAYLOADS

        if event_name not in EVENT_PAYLOADS:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件订阅了未知事件。", {"event": event_name}))
        return self._bus.subscribe(event_name, callback)


class HostServiceRegistry:
    def __init__(self, services: Any, permissions: set[str]):
        self._services = services
        self._permissions = permissions

    def _get(self, permission: str, name: str, methods: set[str]) -> Any:
        if permission not in self._permissions:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, f"插件未声明 {permission} 权限。", {"permission": permission}))
        return _ServiceProxy(getattr(self._services, name), methods, permission)

    @property
    def projects(self):
        return self._get("project.read", "projects", {"list_projects", "get_context", "list_classes", "list_students"})

    @property
    def courses(self):
        return self._get("course.read", "courses", {"list_courses", "get_course"})

    @property
    def content(self):
        methods: set[str] = set()
        if "content.read" in self._permissions:
            methods.update({"list_content", "get_content", "list_versions"})
        if "content.write" in self._permissions:
            methods.update({"save_draft", "publish_version", "restore_version"})
        if not methods:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件未声明内容访问权限。"))
        return _ServiceProxy(self._services.contents, methods, "content.read/content.write")

    @property
    def grading(self):
        methods: set[str] = set()
        if "grading.read" in self._permissions:
            methods.update({"list_scores", "list_submissions"})
        if "grading.write" in self._permissions:
            # These operations only create imports or machine-grade drafts;
            # confirm_teacher_scores is deliberately never exposed.
            methods.update({"preview_import", "confirm_import", "grade_objective", "grade_python", "draft_short_answer_review"})
        if not methods:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件未声明批改访问权限。"))
        return _ServiceProxy(self._services.grading, methods, "grading.read/grading.write")

    @property
    def analytics(self):
        return self._get("analytics.read", "analytics", {"get_trend", "get_recommendations"})

    @property
    def llm(self):
        return self._get(
            "llm.generate",
            "llm",
            {"get_status", "list_modes", "generate"},
        )

    @property
    def tasks(self):
        return self._get(
            "task.create",
            "tasks",
            {"create", "submit", "get", "list_tasks", "cancel", "resume", "retry", "wait"},
        )

    @property
    def exports(self):
        return self._get("export.write", "exports", {"export_excel"})


class PluginContext:
    def __init__(self, manifest: PluginManifest, services: Any, bus: EventBus, storage_root: Path):
        self.api_version = API_VERSION
        self.plugin_id = manifest.id
        self._manifest = manifest
        self.services = HostServiceRegistry(services, set(manifest.permissions))
        self.events = _PluginEvents(bus)
        self.storage = NamespacedStorage(storage_root, manifest.id) if "storage.private" in manifest.permissions else _DeniedCapability("storage.private")
        self.files = AuthorizedFileAccess() if "file.read.selected" in manifest.permissions else _DeniedCapability("file.read.selected")
        self.logger = SafePluginLogger(manifest.id)
        self.contributions: list[Any] = []
        self._registered: dict[tuple[ExtensionPoint, str], Any] = {}

    def _register(self, contribution: Any, expected: ExtensionPoint) -> None:
        if expected not in self._extension_points:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件注册了清单未声明的扩展点。"))
        id_attribute = {
            ExtensionPoint.PAGE: "page_id",
            ExtensionPoint.GENERATOR: "generator_id",
            ExtensionPoint.GRADER: "grader_id",
            ExtensionPoint.ANALYZER: "analyzer_id",
            ExtensionPoint.EXPORTER: "exporter_id",
        }[expected]
        contribution_id = getattr(contribution, id_attribute, None)
        if not isinstance(contribution_id, str) or not PLUGIN_ID_RE.fullmatch(contribution_id):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件扩展 ID 格式不合法。", {"extension_point": expected.value}))
        key = (expected, contribution_id)
        existing = self._registered.get(key)
        if existing is not None:
            if existing == contribution:
                return
            raise BackendServiceError(make_error(ErrorCode.CONFLICT, "插件重复注册了不同内容的扩展 ID。", {"extension_id": contribution_id}))
        self._registered[key] = contribution
        self.contributions.append(contribution)

    @property
    def _extension_points(self) -> set[ExtensionPoint]:
        return set(self._manifest.extension_points)

    def register_page(self, contribution: PageContribution) -> None:
        self._register(contribution, ExtensionPoint.PAGE)

    def register_generator(self, contribution: GeneratorContribution) -> None:
        self._register(contribution, ExtensionPoint.GENERATOR)

    def register_grader(self, contribution: GraderContribution) -> None:
        self._register(contribution, ExtensionPoint.GRADER)

    def register_analyzer(self, contribution: AnalyzerContribution) -> None:
        self._register(contribution, ExtensionPoint.ANALYZER)

    def register_exporter(self, contribution: ExporterContribution) -> None:
        self._register(contribution, ExtensionPoint.EXPORTER)

    @property
    def registered_contributions(self) -> list[tuple[ExtensionPoint, str, Any]]:
        return [(point, contribution_id, value) for (point, contribution_id), value in self._registered.items()]

    def bind_manifest(self, manifest: PluginManifest) -> None:
        # Kept for compatibility with early plugin fixtures.
        self._manifest = manifest


class PluginService(ServiceBase):
    def __init__(self, session_factory, paths, services, task_service, bus: EventBus, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._paths = paths
        self._services = services
        self._tasks = task_service
        self._bus = bus
        self._contributions: dict[str, list[tuple[ExtensionPoint, str, Any]]] = {}
        if not read_only:
            self._seed_builtins()
            self._load_enabled_plugins()

    def _seed_builtins(self) -> None:
        from backend.catalog import BUILTIN_PLUGINS

        with self.session(write=True) as session:
            for manifest in BUILTIN_PLUGINS:
                row = session.get(PluginRow, manifest.id)
                if row is None:
                    session.add(PluginRow(id=manifest.id, manifest_json=json_dumps(manifest.model_dump(mode="json")), state=PluginState.BUILT_IN.value))

    def list_plugins(self) -> list[PluginRecord]:
        with self.session() as session:
            rows = session.execute(select(PluginRow).order_by(PluginRow.id)).scalars().all()
            return [PluginRecord(plugin_id=row.id, manifest=PluginManifest.model_validate(json_loads(row.manifest_json, {})), state=PluginState(row.state), error_message=row.error_message) for row in rows]

    def _load_enabled_plugins(self) -> None:
        with self.session() as session:
            rows = session.execute(
                select(PluginRow).where(PluginRow.state == PluginState.ENABLED.value).order_by(PluginRow.id)
            ).scalars().all()
            installed = [
                (row.id, PluginManifest.model_validate(json_loads(row.manifest_json, {})), row.install_path)
                for row in rows
                if row.install_path
            ]
        for plugin_id, manifest, install_path in installed:
            try:
                self._validate_entrypoint_source(manifest, Path(install_path))
                self._load_entrypoint(manifest, Path(install_path))
            except Exception as exc:  # noqa: BLE001 - one plugin cannot block startup
                logger.exception("插件启动加载失败 plugin=%s", plugin_id)
                self._mark_error(plugin_id, "插件启动加载失败，已隔离。")

    def _mark_error(self, plugin_id: str, message: str) -> PluginRecord | None:
        with self.session(write=True) as session:
            row = session.get(PluginRow, plugin_id)
            if row is None:
                return None
            row.state = PluginState.ERROR.value
            row.error_message = message
            manifest = PluginManifest.model_validate(json_loads(row.manifest_json, {}))
            session.flush()
            record = PluginRecord(plugin_id=plugin_id, manifest=manifest, state=PluginState.ERROR, error_message=message)
        self._contributions.pop(plugin_id, None)
        self._emit(record)
        return record

    def get_page_contributions(self, course_id: str | None = None) -> list[PageContribution]:
        result: list[PageContribution] = []
        records = {record.plugin_id: record for record in self.list_plugins()}
        for plugin_id, contributions in self._contributions.items():
            record = records.get(plugin_id)
            if record is None or record.state not in {PluginState.BUILT_IN, PluginState.ENABLED}:
                continue
            for extension_point, _contribution_id, contribution in contributions:
                if extension_point is ExtensionPoint.PAGE and contribution.supports_course(course_id):
                    result.append(contribution)
        return sorted(result, key=lambda item: item.order)

    def get_contributions(self, extension_point: ExtensionPoint, course_id: str | None = None) -> list[Any]:
        records = {record.plugin_id: record for record in self.list_plugins()}
        result: list[Any] = []
        for plugin_id, contributions in self._contributions.items():
            record = records.get(plugin_id)
            if record is None or record.state not in {PluginState.BUILT_IN, PluginState.ENABLED}:
                continue
            for point, _contribution_id, contribution in contributions:
                supported = getattr(contribution, "supported_courses", ())
                if point is extension_point and (not supported or course_id in supported):
                    result.append(contribution)
        return result

    def register_third_party(self, manifest: PluginManifest) -> PluginRecord:
        self._validate_manifest(manifest)
        with self.session(write=True) as session:
            row = session.get(PluginRow, manifest.id)
            if row is None:
                row = PluginRow(id=manifest.id, manifest_json=json_dumps(manifest.model_dump(mode="json")), state=PluginState.INSTALLED.value)
                session.add(row)
            else:
                row.manifest_json = json_dumps(manifest.model_dump(mode="json"))
                row.state = PluginState.INSTALLED.value
            session.flush()
            record = PluginRecord(plugin_id=manifest.id, manifest=manifest, state=PluginState.INSTALLED)
        self._emit(record)
        return record

    def install_local(self, source: Path) -> object:
        source = Path(source)
        holder: dict[str, UUID] = {}

        def runner(_cancel_event):
            return self._install(source, holder["task_id"])

        handle = self._tasks.create(TaskKind.PLUGIN_INSTALL, f"安装插件 {source.name}", context=None)
        holder["task_id"] = handle.task_id
        self._tasks.register_runner(handle.task_id, runner)
        self._tasks.start(handle.task_id)
        return handle

    def _install(self, source: Path, task_id: UUID) -> str:
        if not source.exists() or source.suffix.lower() != ".zip":
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件安装源必须是 ZIP 文件。"))
        if source.stat().st_size > MAX_PLUGIN_ZIP:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 ZIP 超过 100 MB 限制。"))
        try:
            archive_context = zipfile.ZipFile(source)
        except (OSError, zipfile.BadZipFile) as exc:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 ZIP 无法读取。")) from exc
        with archive_context as archive:
            errors = self._validate_archive(archive)
            if errors:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 ZIP 未通过安全检查。", {"errors": errors}))
            manifest_names = [name for name in archive.namelist() if PurePosixPath(name).name == "plugin.json"]
            if len(manifest_names) != 1:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 ZIP 必须包含唯一 plugin.json。"))
            try:
                manifest = PluginManifest.model_validate(json.loads(archive.read(manifest_names[0]).decode("utf-8")))
            except Exception as exc:  # noqa: BLE001
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "plugin.json 校验失败。")) from exc
            self._validate_manifest(manifest)
            if manifest.dependencies:
                wheel_distributions = {
                    _normalized_distribution(PurePosixPath(name).name.split("-", 1)[0])
                    for name in archive.namelist()
                    if name.lower().endswith(".whl")
                }
                missing = [item for item in manifest.dependencies if _dependency_name(item) not in wheel_distributions]
                if missing:
                    raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "插件缺少声明的本地 wheel 依赖。", {"dependencies": missing}))
            target = (self._paths.plugins / manifest.id).resolve()
            if self._paths.plugins.resolve() not in target.parents:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 ID 导致了不安全安装路径。"))
            with self.session() as session:
                existing = session.get(PluginRow, manifest.id)
                if existing is None:
                    previous_manifest = None
                    previous_state = None
                    previous_backup_path = None
                else:
                    previous_manifest = PluginManifest.model_validate(json_loads(existing.manifest_json, {}))
                    previous_state = PluginState(existing.state)
                    previous_backup_path = existing.backup_path
            if previous_manifest is not None and _semver_key(manifest.version) <= _semver_key(previous_manifest.version):
                raise BackendServiceError(make_error(ErrorCode.CONFLICT, "插件升级版本必须高于已安装版本。", {"installed": previous_manifest.version, "requested": manifest.version}))

            backup = self._paths.backups / f"plugin-{manifest.id}-{task_id}.bak"
            storage_path = self._paths.plugin_data / f"{manifest.id.replace('/', '_')}.json"
            if target.exists() or storage_path.exists():
                backup.mkdir(parents=True)
                if target.exists():
                    shutil.copytree(target, backup / "code")
                if storage_path.exists():
                    shutil.copy2(storage_path, backup / "storage.json")
            if previous_manifest is not None:
                with self.session(write=True) as session:
                    row = session.get(PluginRow, manifest.id)
                    row.state = PluginState.UPGRADING.value
                self._emit(PluginRecord(plugin_id=manifest.id, manifest=previous_manifest, state=PluginState.UPGRADING))

            staging = Path(tempfile.mkdtemp(prefix="plugin-", dir=self._paths.plugins))
            try:
                archive.extractall(staging)
                roots = [child for child in staging.iterdir() if child.name != "__MACOSX"]
                root = roots[0] if len(roots) == 1 and roots[0].is_dir() else staging
                if target.exists():
                    shutil.rmtree(target)
                shutil.move(str(root), str(target))
            except Exception:
                self._rollback_failed_install(
                    manifest.id,
                    target,
                    backup,
                    storage_path,
                    previous_manifest,
                    previous_state,
                    previous_backup_path,
                )
                raise
            finally:
                if staging.exists():
                    shutil.rmtree(staging, ignore_errors=True)
        try:
            self._validate_entrypoint_source(manifest, target)
            if not manifest.dependencies or self._dependencies_available(manifest):
                self._load_entrypoint(manifest, target)
            else:
                self._contributions.pop(manifest.id, None)
            final_state = previous_state if previous_state in {PluginState.ENABLED, PluginState.DISABLED} else PluginState.INSTALLED
            with self.session(write=True) as session:
                row = session.get(PluginRow, manifest.id)
                if row is None:
                    row = PluginRow(id=manifest.id, manifest_json=json_dumps(manifest.model_dump(mode="json")), state=final_state.value, install_path=str(target), backup_path=str(backup) if backup.exists() else None)
                    session.add(row)
                else:
                    row.manifest_json = json_dumps(manifest.model_dump(mode="json"))
                    row.state = final_state.value
                    row.install_path = str(target)
                    row.backup_path = str(backup) if backup.exists() else previous_backup_path
                    row.error_message = None
                session.flush()
        except Exception:
            self._rollback_failed_install(
                manifest.id,
                target,
                backup,
                storage_path,
                previous_manifest,
                previous_state,
                previous_backup_path,
            )
            raise
        record = PluginRecord(plugin_id=manifest.id, manifest=manifest, state=final_state)
        self._emit(record)
        return str(target)

    @staticmethod
    def _restore_install_files(target: Path, backup: Path, storage_path: Path) -> None:
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        code_backup = backup / "code"
        if code_backup.exists():
            shutil.copytree(code_backup, target)
        if (backup / "storage.json").exists():
            storage_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup / "storage.json", storage_path)

    def _rollback_failed_install(
        self,
        plugin_id: str,
        target: Path,
        backup: Path,
        storage_path: Path,
        previous_manifest: PluginManifest | None,
        previous_state: PluginState | None,
        previous_backup_path: str | None,
    ) -> None:
        self._restore_install_files(target, backup, storage_path)
        self._contributions.pop(plugin_id, None)
        if previous_manifest is None or previous_state is None:
            return
        with self.session(write=True) as session:
            row = session.get(PluginRow, plugin_id)
            if row is not None:
                row.manifest_json = json_dumps(previous_manifest.model_dump(mode="json"))
                row.state = previous_state.value
                row.backup_path = previous_backup_path
                row.error_message = "插件升级失败，已自动回滚。"
        try:
            if target.exists() and previous_state is PluginState.ENABLED:
                self._validate_entrypoint_source(previous_manifest, target)
                self._load_entrypoint(previous_manifest, target)
        except Exception:  # noqa: BLE001 - rollback remains isolated
            self._mark_error(plugin_id, "插件升级回滚后加载失败，已隔离。")
        else:
            self._emit(PluginRecord(plugin_id=plugin_id, manifest=previous_manifest, state=previous_state, error_message="插件升级失败，已自动回滚。"))

    def _dependencies_available(self, manifest: PluginManifest) -> bool:
        target = self._paths.plugin_dependencies / manifest.id
        if not target.exists():
            return False
        installed = {
            _normalized_distribution(path.name.split("-", 1)[0])
            for path in target.glob("*.dist-info")
        }
        return all(_dependency_name(requirement) in installed for requirement in manifest.dependencies)

    def _load_entrypoint(self, manifest: PluginManifest, target: Path) -> None:
        module_name, function_name = (manifest.entrypoint.split(":", 1) + ["register"])[:2] if ":" in manifest.entrypoint else (manifest.entrypoint, "register")
        module_path = target / (module_name.replace(".", "/") + ".py")
        if not module_path.exists():
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口文件不存在。", {"entrypoint": manifest.entrypoint}))
        spec = importlib.util.spec_from_file_location(f"installed_plugin_{manifest.id.replace('.', '_')}", module_path)
        if spec is None or spec.loader is None:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "无法加载插件入口。"))
        module = importlib.util.module_from_spec(spec)
        search_paths = [target, self._paths.plugin_dependencies / manifest.id]
        added_paths: list[str] = []
        try:
            for search_path in reversed(search_paths):
                value = str(search_path)
                if search_path.exists() and value not in sys.path:
                    sys.path.insert(0, value)
                    added_paths.append(value)
            spec.loader.exec_module(module)
        except BackendServiceError:
            raise
        except Exception as exc:  # noqa: BLE001 - import errors are plugin-local
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口导入失败，已隔离该插件。", {"exception": type(exc).__name__})) from exc
        finally:
            for value in added_paths:
                try:
                    sys.path.remove(value)
                except ValueError:
                    pass
        register = getattr(module, function_name, None)
        if not callable(register):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口函数不可调用。"))
        context = PluginContext(manifest, self._services, self._bus, self._paths.plugin_data)
        try:
            register(context)
        except BackendServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件注册失败，已隔离该插件。", {"exception": type(exc).__name__})) from exc
        registered_points = {point for point, _contribution_id, _value in context.registered_contributions}
        missing_points = set(manifest.extension_points) - registered_points
        if missing_points:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件清单声明的扩展点没有实际注册。", {"extension_points": sorted(point.value for point in missing_points)}))
        for point, contribution_id, _value in context.registered_contributions:
            for other_plugin, contributions in self._contributions.items():
                if other_plugin != manifest.id and any(existing_point is point and existing_id == contribution_id for existing_point, existing_id, _existing in contributions):
                    raise BackendServiceError(make_error(ErrorCode.CONFLICT, "插件扩展 ID 与已加载插件冲突。", {"extension_id": contribution_id, "plugin_id": other_plugin}))
        self._contributions[manifest.id] = context.registered_contributions

    def set_enabled(self, plugin_id: str, enabled: bool) -> PluginRecord:
        with self.session() as session:
            row = session.get(PluginRow, plugin_id)
            if row is None:
                raise not_found("插件", plugin_id)
            manifest = PluginManifest.model_validate(json_loads(row.manifest_json, {}))
            install_path = row.install_path
        if enabled and not manifest.builtin and install_path:
            if manifest.dependencies and not self._dependencies_available(manifest):
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "插件依赖尚未安装，请先确认并安装本地 wheel。", {"dependencies": manifest.dependencies}))
            try:
                self._validate_entrypoint_source(manifest, Path(install_path))
                self._load_entrypoint(manifest, Path(install_path))
            except BackendServiceError:
                self._mark_error(plugin_id, "插件启用自检失败，已隔离。")
                raise
        state = PluginState.ENABLED if enabled else PluginState.DISABLED
        with self.session(write=True) as session:
            row = session.get(PluginRow, plugin_id)
            row.state = state.value
            row.error_message = None
            session.flush()
            record = PluginRecord(plugin_id=plugin_id, manifest=manifest, state=state)
        self._emit(record)
        return record

    def install_dependencies(self, plugin_id: str, wheels: list[Path], *, confirmed: bool = False) -> None:
        """显式安装教师选择的本地 wheel；永不连接 PyPI。"""
        if not confirmed:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "安装插件依赖需要教师明确确认。"))
        record = next((item for item in self.list_plugins() if item.plugin_id == plugin_id), None)
        if record is None:
            raise not_found("插件", plugin_id)
        checked: list[str] = []
        wheel_distributions: set[str] = set()
        for wheel in wheels:
            path = Path(wheel).resolve()
            if not path.is_file() or path.suffix.lower() != ".whl":
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "只能安装本地 .whl 依赖。", {"path": str(wheel)}))
            checked.append(str(path))
            wheel_distributions.add(_normalized_distribution(path.name.split("-", 1)[0]))
        missing = [requirement for requirement in record.manifest.dependencies if _dependency_name(requirement) not in wheel_distributions]
        if missing:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "所选 wheel 不满足插件依赖声明。", {"dependencies": missing}))
        dependency_root = self._paths.plugin_dependencies.resolve()
        target = (dependency_root / plugin_id).resolve()
        if dependency_root not in target.parents:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "插件依赖目录不安全。"))
        dependency_root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f".{plugin_id}-", dir=dependency_root))
        previous = target.with_name(f".{target.name}.previous-{uuid4().hex}")
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--target", str(staging), *checked],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=120,
                check=False,
            )
            if completed.returncode != 0:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "本地插件依赖安装失败。", {"returncode": completed.returncode}))
            installed = {
                _normalized_distribution(path.name.split("-", 1)[0])
                for path in staging.glob("*.dist-info")
            }
            missing_after_install = [
                requirement
                for requirement in record.manifest.dependencies
                if _dependency_name(requirement) not in installed
            ]
            if missing_after_install:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "本地 wheel 安装后仍缺少声明的依赖。", {"dependencies": missing_after_install}))
            if target.exists():
                target.replace(previous)
            try:
                staging.replace(target)
            except OSError:
                if previous.exists() and not target.exists():
                    previous.replace(target)
                raise
            if previous.exists():
                shutil.rmtree(previous, ignore_errors=True)
        except BackendServiceError:
            raise
        except subprocess.TimeoutExpired as exc:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "本地插件依赖安装超时。", {"timeout_seconds": 120})) from exc
        except OSError as exc:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_DEPENDENCY_MISSING, "本地插件依赖安装失败。", {"exception": type(exc).__name__})) from exc
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    def rollback(self, plugin_id: str) -> PluginRecord:
        with self.session(write=True) as session:
            row = session.get(PluginRow, plugin_id)
            if row is None:
                raise not_found("插件", plugin_id)
            if not row.backup_path or not Path(row.backup_path).exists():
                manifest = PluginManifest.model_validate(json_loads(row.manifest_json, {}))
                return PluginRecord(plugin_id=plugin_id, manifest=manifest, state=PluginState(row.state), error_message=row.error_message)
            target = Path(row.install_path or self._paths.plugins / plugin_id)
            backup = Path(row.backup_path)
            code_backup = backup / "code" if (backup / "code").exists() else backup
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(code_backup, target)
            storage_backup = backup / "storage.json"
            if storage_backup.exists():
                storage_path = self._paths.plugin_data / f"{plugin_id.replace('/', '_')}.json"
                storage_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(storage_backup, storage_path)
            manifest_path = next(target.rglob("plugin.json"), None)
            if manifest_path:
                manifest = PluginManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
                row.manifest_json = json_dumps(manifest.model_dump(mode="json"))
            else:
                manifest = PluginManifest.model_validate(json_loads(row.manifest_json, {}))
            row.state = PluginState.DISABLED.value
            row.error_message = None
            row.backup_path = None
            session.flush()
            record = PluginRecord(plugin_id=plugin_id, manifest=manifest, state=PluginState.DISABLED)
        self._emit(record)
        return record

    @staticmethod
    def _validate_manifest(manifest: PluginManifest) -> None:
        if manifest.schema_version != "1.0":
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件清单 Schema 版本不受支持。", {"schema_version": manifest.schema_version}))
        if manifest.api_version != API_VERSION:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件 API 版本与宿主不兼容。", {"api_version": manifest.api_version}))
        unknown = manifest.unknown_permissions()
        if unknown:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件声明了未知权限。", {"permissions": unknown}))
        if not PLUGIN_ID_RE.fullmatch(manifest.id):
            raise validation("插件 ID 只能包含小写字母、数字、点和连字符，长度为 3 到 64。")
        if not SEMVER_RE.fullmatch(manifest.version):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件版本必须是语义化版本。", {"version": manifest.version}))
        if not ENTRYPOINT_RE.fullmatch(manifest.entrypoint):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口必须使用 module:function 格式。", {"entrypoint": manifest.entrypoint}))
        if any(_dependency_name(requirement) is None for requirement in manifest.dependencies):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件依赖声明格式不合法。"))
        if any(point not in set(ExtensionPoint) for point in manifest.extension_points):
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件扩展点不合法。"))

    @staticmethod
    def _validate_archive(archive: zipfile.ZipFile) -> list[str]:
        errors: list[str] = []
        total = 0
        names: set[str] = set()
        for info in archive.infolist():
            total += info.file_size
            if total > MAX_PLUGIN_ZIP:
                errors.append("插件解压后内容超过 100 MB 限制。")
                break
            path = PurePosixPath(info.filename)
            normalized_name = path.as_posix().casefold()
            if normalized_name in names:
                errors.append(f"ZIP 包含重复路径：{info.filename}")
            names.add(normalized_name)
            if path.is_absolute() or ".." in path.parts or "\\" in info.filename:
                errors.append(f"路径不安全：{info.filename}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                errors.append(f"不允许符号链接：{info.filename}")
        return errors

    @staticmethod
    def _validate_entrypoint_source(manifest: PluginManifest, target: Path) -> None:
        module_name = manifest.entrypoint.split(":", 1)[0]
        module_path = (target / (module_name.replace(".", "/") + ".py")).resolve()
        if target.resolve() not in module_path.parents:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口路径不安全。"))
        try:
            tree = ast.parse(module_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise BackendServiceError(make_error(ErrorCode.PLUGIN_INVALID, "插件入口源码无法解析。")) from exc
        blocked_modules = {"subprocess", "socket", "requests", "httpx", "urllib", "multiprocessing"}
        blocked_calls = {"system", "popen", "Popen", "exec", "eval", "compile"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(alias.name.split(".")[0] in blocked_modules for alias in node.names):
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件注册入口包含禁止的联网或进程模块。"))
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in blocked_modules:
                raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件注册入口包含禁止的联网或进程模块。"))
            if isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
                if name in blocked_calls:
                    raise BackendServiceError(make_error(ErrorCode.PLUGIN_PERMISSION_DENIED, "插件注册入口包含禁止的系统调用。"))

    def _emit(self, record: PluginRecord) -> None:
        self._bus.publish(PLUGIN_STATE_CHANGED, PluginStateChangedPayload(plugin_id=record.plugin_id, state=record.state))
