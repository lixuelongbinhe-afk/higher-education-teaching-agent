from __future__ import annotations

from pathlib import Path

import pytest

from backend import ApplicationContainer


@pytest.fixture()
def services(tmp_path: Path):
    container = ApplicationContainer(data_dir=tmp_path / "app")
    try:
        yield container
    finally:
        container.close()
