from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_launcher():
    path = Path(__file__).parents[2] / "packaging" / "windows" / "launcher.py"
    spec = importlib.util.spec_from_file_location("teaching_agent_packaging_launcher", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_windows_launcher_finds_source_resources():
    launcher = _load_launcher()
    root = launcher.resource_root()
    assert root == Path(__file__).parents[2].resolve()
    assert launcher._has_required_resources(root)


def test_windows_launcher_runs_empty_database_migration_check():
    _load_launcher().check_resources()


def test_windows_package_includes_builtin_skill_resources():
    root = Path(__file__).parents[2]
    spec_text = (root / "packaging" / "windows" / "teaching_agent.spec").read_text(
        encoding="utf-8"
    )

    assert (root / "backend" / "llm" / "builtin_skills" / "general" / "SKILL.md").is_file()
    assert 'ROOT / "backend" / "llm" / "builtin_skills"' in spec_text
    assert '"resources/backend/llm/builtin_skills"' in spec_text


def test_windows_build_python_probe_is_safe_for_powershell_5():
    build_script = (
        Path(__file__).parents[2] / "packaging" / "windows" / "build.ps1"
    ).read_text(encoding="utf-8")
    probe_line = next(
        line for line in build_script.splitlines() if line.startswith("$PythonProbe = ")
    )

    assert '"' not in probe_line
    assert "struct.calcsize(chr(80)) == 8" in probe_line
