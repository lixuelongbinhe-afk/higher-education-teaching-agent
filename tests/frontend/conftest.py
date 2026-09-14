import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from frontend.services.stubs import StubServiceContainer
from frontend.state import AppState
from shared.events import EventBus


@pytest.fixture()
def services() -> StubServiceContainer:
    return StubServiceContainer(EventBus())


@pytest.fixture()
def app_state(services) -> AppState:
    return AppState(
        services.projects.get_context(),
        services.llm.get_status(),
        bus=services.bus,
    )
