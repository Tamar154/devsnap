import pytest

from devsnap.session_state import SessionState


@pytest.fixture
def session() -> SessionState:
    return SessionState()
