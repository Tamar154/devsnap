import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.storage.database import Database
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.project_repository import ProjectRepository


@pytest.fixture
def database() -> Iterator[Database]:
    db = Database(":memory:")

    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def projects(database: Database) -> ProjectRepository:
    return ProjectRepository(database.connection)


@pytest.fixture
def captures(database: Database) -> CaptureRepository:
    return CaptureRepository(database.connection)


def test_create_and_retrieve_capture(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    transcript = "  Check the login handler.\n"

    before = datetime.now(timezone.utc)
    created = captures.create(project.id, transcript)
    after = datetime.now(timezone.utc)

    assert created.id > 0
    assert created.project_id == project.id
    assert created.transcript == transcript
    assert created.created_at.utcoffset() == timedelta(0)
    assert before <= created.created_at <= after
    assert captures.list_by_project(project.id) == [created]


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_create_rejects_blank_transcript(
    projects: ProjectRepository,
    captures: CaptureRepository,
    transcript: str,
) -> None:
    project = projects.create("DevSnap")

    with pytest.raises(ValueError):
        captures.create(project.id, transcript)

    assert captures.list_by_project(project.id) == []


def test_list_returns_empty_for_project_without_captures(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")

    assert captures.list_by_project(project.id) == []


def test_list_returns_empty_for_unknown_project(
    captures: CaptureRepository,
) -> None:
    assert captures.list_by_project(123) == []


def test_list_only_returns_requested_projects_captures(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    first_project = projects.create("First")
    second_project = projects.create("Second")

    first_capture = captures.create(first_project.id, "First thought")
    second_capture = captures.create(second_project.id, "Second thought")

    assert captures.list_by_project(first_project.id) == [first_capture]
    assert captures.list_by_project(second_project.id) == [second_capture]


def test_list_orders_by_timestamp_newest_first(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    older_time = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    # Insert the newer timestamp first to prove ordering uses the
    # timestamp rather than relying only on insertion order.
    with patch("devsnap.repositories.capture_repository.datetime") as clock:
        clock.now.return_value = newer_time
        newer = captures.create(project.id, "Newer thought")

        clock.now.return_value = older_time
        older = captures.create(project.id, "Older thought")

    assert captures.list_by_project(project.id) == [newer, older]


def test_list_uses_id_to_break_timestamp_ties(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with patch("devsnap.repositories.capture_repository.datetime") as clock:
        clock.now.return_value = timestamp

        first = captures.create(project.id, "First thought")
        second = captures.create(project.id, "Second thought")

    assert captures.list_by_project(project.id) == [second, first]


def test_create_rejects_unknown_project_and_recovers(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    with pytest.raises(CaptureStorageError) as caught:
        captures.create(123, "Thought without a project")

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)

    assert not database.connection.in_transaction
    assert captures.list_by_project(123) == []

    project = projects.create("DevSnap")
    created = captures.create(project.id, "Valid thought")

    assert captures.list_by_project(project.id) == [created]


def test_delete_project_cascades_only_to_its_captures(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    deleted_project = projects.create("Delete me")
    kept_project = projects.create("Keep me")

    captures.create(deleted_project.id, "First thought to delete")
    captures.create(deleted_project.id, "Second thought to delete")
    kept_capture = captures.create(kept_project.id, "Keep this thought")

    assert projects.delete(deleted_project.id) is True

    assert captures.list_by_project(deleted_project.id) == []
    assert captures.list_by_project(kept_project.id) == [kept_capture]


def test_capture_survives_database_reopening(tmp_path: Path) -> None:
    database_path = str(tmp_path / "devsnap.db")

    first_database = Database(database_path)

    try:
        projects = ProjectRepository(first_database.connection)
        captures = CaptureRepository(first_database.connection)

        project = projects.create("DevSnap")
        created = captures.create(project.id, "Remember this thought")
    finally:
        first_database.close()

    second_database = Database(database_path)

    try:
        captures = CaptureRepository(second_database.connection)

        assert captures.list_by_project(project.id) == [created]
    finally:
        second_database.close()
