"""Frozen Windows entry point using the real application service container."""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory


SOURCE_ROOT = Path(__file__).resolve().parents[2]

# A source checkout is not necessarily installed when this file is used to
# inspect the launcher. PyInstaller supplies the project packages separately.
if not getattr(sys, "frozen", False) and str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


def _has_required_resources(root: Path) -> bool:
    return (
        (root / "backend" / "db" / "migrations" / "env.py").is_file()
        and (root / "backend" / "db" / "migrations" / "versions").is_dir()
        and (root / "backend" / "llm" / "builtin_skills" / "general" / "SKILL.md").is_file()
        and (root / "templates" / "word").is_dir()
    )


def resource_root() -> Path:
    """Find the read-only resource root in source and PyInstaller layouts."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base = Path(meipass)
            candidates.extend((base / "resources", base))
        executable_dir = Path(sys.executable).resolve().parent
        candidates.extend((executable_dir / "resources", executable_dir))
    else:
        candidates.append(SOURCE_ROOT)

    seen: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen:
            continue
        seen.add(candidate)
        if _has_required_resources(candidate):
            return candidate
    raise RuntimeError(
        "Application resources are missing. Rebuild the Windows package "
        "from the repository root."
    )


def check_resources() -> None:
    """Run a no-UI empty-database migration check for the frozen package."""
    from backend import ApplicationContainer
    from backend.config.paths import AppPaths

    root = resource_root()
    with TemporaryDirectory(prefix="teaching-agent-package-check-") as temporary:
        paths = AppPaths.from_root(temporary, package_root=root)
        with ApplicationContainer(paths=paths) as services:
            if services.read_only:
                error = services.database.migration_error
                raise RuntimeError(f"Packaged database migration failed: {error}")
    print(f"Package resources and database migration OK: {root}")


def main() -> int:
    if "--check-resources" in sys.argv[1:]:
        check_resources()
        return 0

    from backend import ApplicationContainer
    from backend.config.paths import AppPaths
    from frontend.app import run

    paths = AppPaths.default(package_root=resource_root())
    services = ApplicationContainer(paths=paths)
    try:
        return run(services=services)
    finally:
        services.close()


if __name__ == "__main__":
    raise SystemExit(main())
