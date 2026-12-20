from collections.abc import Iterator

import pytest

from devsnap.entities import Project
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.storage.database import Database


@pytest.fixture
def session() -> SessionState:
    return SessionState()


@pytest.fixture
def database() -> Iterator[Database]:
    """Provide a fresh in-memory database for each test that requests one."""
    db = Database(":memory:")
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def project_repository(database: Database) -> ProjectRepository:
    return ProjectRepository(database.connection)


@pytest.fixture
def capture_repository(database: Database) -> CaptureRepository:
    return CaptureRepository(database.connection)


@pytest.fixture
def note_repository(database: Database) -> NoteRepository:
    return NoteRepository(database.connection)


@pytest.fixture
def project(project_repository: ProjectRepository) -> Project:
    return project_repository.create("DevSnap")
