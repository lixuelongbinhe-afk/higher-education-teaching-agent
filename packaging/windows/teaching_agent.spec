# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder build for the Windows desktop application."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules


APP_NAME = "HigherEducationTeachingAgent"
ROOT = Path(SPECPATH).resolve().parents[1]


def _add_tree(source: Path, destination: str, result: list[tuple[str, str]]) -> None:
    if not source.is_dir():
        raise FileNotFoundError(f"Required package resource directory is missing: {source}")
    for path in source.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            relative_parent = path.relative_to(source).parent
            result.append((str(path), str(Path(destination) / relative_parent)))


datas: list[tuple[str, str]] = []
_add_tree(ROOT / "frontend" / "resources", "frontend/resources", datas)
_add_tree(ROOT / "backend" / "db" / "migrations", "resources/backend/db/migrations", datas)
_add_tree(ROOT / "backend" / "llm" / "builtin_skills", "resources/backend/llm/builtin_skills", datas)
_add_tree(ROOT / "templates" / "word", "resources/templates/word", datas)

# C extensions are optional release material. The application does not install
# them automatically; when present, the ZIP is exposed for manual selection.
plugin_examples = ROOT / "plugin_examples"
if plugin_examples.is_dir():
    _add_tree(plugin_examples, "resources/plugin_examples", datas)


hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "alembic.command",
    "alembic.config",
    "alembic.ddl.sqlite",
    "alembic.script.revision",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.dialects.sqlite.pysqlite",
    "docxtpl",
    "openpyxl",
    "xlsxwriter",
]
for package in ("backend", "frontend", "shared", "alembic", "docxtpl", "openpyxl", "xlsxwriter"):
    hiddenimports.extend(collect_submodules(package))
hiddenimports = sorted(set(hiddenimports))


a = Analysis(
    [str(ROOT / "packaging" / "windows" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    exclude_binaries=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
