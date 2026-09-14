from pathlib import Path

RESOURCES_DIR = Path(__file__).parent


def load_stylesheet() -> str:
    return (RESOURCES_DIR / "styles" / "light.qss").read_text(encoding="utf-8")
