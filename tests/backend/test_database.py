from __future__ import annotations

import json
from pathlib import Path

from alembic import command
from sqlalchemy import func, inspect, select, text

from backend import ApplicationContainer
from backend.config.paths import AppPaths
from backend.config.settings import JsonConfigStore
from backend.db.database import Database
from backend.db.models import TaskRecord
from backend.services.backup import BackupService
from shared.enums import TaskState
from shared.models import ExcelExportRequest


def test_empty_database_runs_real_alembic_migration(tmp_path: Path):
    database = Database(tmp_path / "app.sqlite", backup_dir=tmp_path / "backups")
    try:
        with database.engine.connect() as connection:
            assert connection.execute(text("select version_num from alembic_version")).scalar_one() == "0002_snapshot_metadata"
            assert connection.execute(text("pragma foreign_keys")).scalar_one() == 1
            assert connection.execute(text("pragma journal_mode")).scalar_one().lower() == "wal"
            assert connection.execute(text("pragma busy_timeout")).scalar_one() == 30000
            tables = set(inspect(connection).get_table_names())
            assert {"workspaces", "projects", "questions", "assignment_snapshots", "scores", "tasks"} <= tables
            snapshot_columns = {column["name"] for column in inspect(connection).get_columns("assignment_snapshots")}
            assert "metadata_json" in snapshot_columns
    finally:
        database.close()


def test_version_0001_database_upgrades_and_backfills_snapshot_metadata(tmp_path: Path):
    database = Database(tmp_path / "old.sqlite", backup_dir=tmp_path / "backups", auto_migrate=False)
    try:
        config = database._alembic_config()
        command.upgrade(config, "0001_initial")
        with database.engine.connect() as connection:
            before = {column["name"] for column in inspect(connection).get_columns("assignment_snapshots")}
            assert "metadata_json" not in before
        with database.engine.begin() as connection:
            connection.execute(text("INSERT INTO workspaces (id, name, created_at, updated_at) VALUES ('workspace', '工作区', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
            connection.execute(text("INSERT INTO projects (id, workspace_id, name, description, is_demo, course_id, created_at, updated_at) VALUES ('project', 'workspace', '项目', '', 0, 'python-functions-101', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
            connection.execute(text("INSERT INTO questions (id, project_id, course_id, type, display_no, stem, options_json, answer_json, rubric_json, metadata_json, version, created_at, updated_at) VALUES ('question', 'project', 'python-functions-101', 'single_choice', '1', '题目', '[]', '{}', '{}', '{\"knowledge_ids\":[\"函数定义\"]}', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
            connection.execute(text("INSERT INTO assignments (id, project_id, title, status, submission_policy, selected_question_ids_json, context_json, confirmed_at, created_at, updated_at) VALUES ('assignment', 'project', '作业', 'confirmed', 'highest', '[\"question\"]', '{}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
            connection.execute(text("INSERT INTO assignment_snapshots (id, assignment_id, question_id, course_version, type, display_no, stem, options_json, answer_json, rubric_json, created_at, updated_at) VALUES ('snapshot', 'assignment', 'question', '1.0.0', 'single_choice', '1', '题目', '[]', '{}', '{}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        command.upgrade(config, "head")
        with database.engine.connect() as connection:
            assert connection.execute(text("select version_num from alembic_version")).scalar_one() == "0002_snapshot_metadata"
            after = {column["name"] for column in inspect(connection).get_columns("assignment_snapshots")}
            assert "metadata_json" in after
            metadata = connection.execute(
                text("SELECT metadata_json FROM assignment_snapshots WHERE id = 'snapshot'")
            ).scalar_one()
            assert json.loads(metadata) == {"knowledge_ids": ["函数定义"]}
    finally:
        database.close()


def test_startup_backup_retains_latest_three(tmp_path: Path):
    path = tmp_path / "app.sqlite"
    database = Database(path, backup_dir=tmp_path / "backups")
    database.close()
    for _ in range(5):
        database = Database(path, backup_dir=tmp_path / "backups")
        database.close()
    assert len(list((tmp_path / "backups").glob("*.sqlite3.bak"))) == 3


def test_backup_contains_committed_wal_rows_before_checkpoint(tmp_path: Path):
    database = Database(tmp_path / "app.sqlite", backup_dir=tmp_path / "backups")
    try:
        with database.engine.begin() as connection:
            connection.execute(
                text("INSERT INTO workspaces (id, name, created_at, updated_at) "
                     "VALUES ('wal-workspace', '最新数据', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
            )
        assert database.path.with_name(database.path.name + "-wal").exists()

        backup = database.create_backup()
        assert backup is not None
        from sqlite3 import connect

        with connect(backup) as connection:
            assert connection.execute(
                "SELECT name FROM workspaces WHERE id = 'wal-workspace'"
            ).fetchone() == ("最新数据",)
    finally:
        database.close()


def test_migration_failure_enters_read_only_without_rebuilding(tmp_path: Path, monkeypatch):
    path = tmp_path / "app.sqlite"
    original = Database(path, backup_dir=tmp_path / "backups")
    original.close()
    original_bytes = path.read_bytes()

    def fail_upgrade(*_args, **_kwargs):
        raise RuntimeError("migration failed")

    monkeypatch.setattr("backend.db.database.command.upgrade", fail_upgrade)
    database = Database(path, backup_dir=tmp_path / "backups")
    try:
        assert database.read_only
        assert isinstance(database.migration_error, RuntimeError)
        assert path.exists()
        assert path.read_bytes() == original_bytes
        assert list((tmp_path / "backups").glob("*.sqlite3.bak"))
    finally:
        database.close()


def test_restore_writes_copy_and_diagnostics_masks_key(tmp_path: Path):
    paths = AppPaths.from_root(tmp_path / "app")
    paths.ensure()
    database = Database(paths.database, backup_dir=paths.backups)
    store = JsonConfigStore(paths.config)
    store.set("model_config", {"api_key": "secret-value", "model": "deepseek-chat"})
    service = BackupService(database, paths, store)
    backup = service.create()
    assert backup is not None
    restored = service.restore_to_copy(backup, tmp_path / "restored.sqlite")
    assert restored.read_bytes() == backup.read_bytes()
    diagnostics = service.export_diagnostics(tmp_path / "diagnostics.json")
    text_value = diagnostics.read_text(encoding="utf-8")
    assert "secret-value" not in text_value
    assert "[已脱敏]" in text_value
    database.close()


def test_read_only_recovery_container_can_export_without_writing_tasks(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "recovery-app"
    with ApplicationContainer(data_dir=data_dir) as writable:
        with writable.database.session() as session:
            before = session.scalar(select(func.count()).select_from(TaskRecord))

    def fail_upgrade(*_args, **_kwargs):
        raise RuntimeError("migration failed")

    monkeypatch.setattr("backend.db.database.command.upgrade", fail_upgrade)
    with ApplicationContainer(data_dir=data_dir) as recovery:
        assert recovery.read_only
        output = tmp_path / "recovery.xlsx"
        handle = recovery.exports.export_excel(ExcelExportRequest(output_path=str(output)))
        task = recovery.tasks.get(handle.task_id)
        assert task is not None and task.state is TaskState.SUCCEEDED
        assert output.exists()
        with recovery.database.session() as session:
            after = session.scalar(select(func.count()).select_from(TaskRecord))

    assert after == before
