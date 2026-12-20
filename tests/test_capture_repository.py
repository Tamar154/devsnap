import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.storage.database import Database
from devsnap.entities import Project
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.project_repository import ProjectRepository


def test_create_and_retrieve_capture(
    project: Project,
    capture_repository: CaptureRepository,
) -> None:
    transcript = "  Check the login handler.\n"

    before = datetime.now(timezone.utc)
    created = capture_repository.create(project.id, transcript)
    after = datetime.now(timezone.utc)

    assert created.id > 0
    assert created.project_id == project.id
    assert created.transcript == transcript
    assert created.created_at.utcoffset() == timedelta(0)
    assert before <= created.created_at <= after
    assert capture_repository.list_by_project(project.id) == [created]


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_create_rejects_blank_transcript(
    project: Project,
    capture_repository: CaptureRepository,
    transcript: str,
) -> None:

    with pytest.raises(ValueError):
        capture_repository.create(project.id, transcript)

    assert capture_repository.list_by_project(project.id) == []


def test_list_returns_empty_for_project_without_captures(
    project: Project,
    capture_repository: CaptureRepository,
) -> None:

    assert capture_repository.list_by_project(project.id) == []


def test_list_returns_empty_for_unknown_project(
    capture_repository: CaptureRepository,
) -> None:
    assert capture_repository.list_by_project(123) == []


def test_list_only_returns_requested_projects_captures(
    project_repository: ProjectRepository,
    capture_repository: CaptureRepository,
) -> None:
    first_project = project_repository.create("First")
    second_project = project_repository.create("Second")

    first_capture = capture_repository.create(first_project.id, "First thought")
    second_capture = capture_repository.create(second_project.id, "Second thought")

    assert capture_repository.list_by_project(first_project.id) == [first_capture]
    assert capture_repository.list_by_project(second_project.id) == [second_capture]


def test_list_orders_by_timestamp_newest_first(
    project: Project,
    capture_repository: CaptureRepository,
) -> None:
    older_time = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    # Insert the newer timestamp first to prove ordering uses the
    # timestamp rather than relying only on insertion order.
    with patch("devsnap.repositories.capture_repository.datetime") as clock:
        clock.now.return_value = newer_time
        newer = capture_repository.create(project.id, "Newer thought")

        clock.now.return_value = older_time
        older = capture_repository.create(project.id, "Older thought")

    assert capture_repository.list_by_project(project.id) == [newer, older]


def test_list_uses_id_to_break_timestamp_ties(
    project: Project,
    capture_repository: CaptureRepository,
) -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with patch("devsnap.repositories.capture_repository.datetime") as clock:
        clock.now.return_value = timestamp

        first = capture_repository.create(project.id, "First thought")
        second = capture_repository.create(project.id, "Second thought")

    assert capture_repository.list_by_project(project.id) == [second, first]


def test_create_rejects_unknown_project_and_recovers(
    database: Database,
    project_repository: ProjectRepository,
    capture_repository: CaptureRepository,
) -> None:
    with pytest.raises(CaptureStorageError) as caught:
        capture_repository.create(123, "Thought without a project")

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)

    assert not database.connection.in_transaction
    assert capture_repository.list_by_project(123) == []

    project = project_repository.create("DevSnap")
    created = capture_repository.create(project.id, "Valid thought")

    assert capture_repository.list_by_project(project.id) == [created]


def test_delete_project_cascades_only_to_its_captures(
    project_repository: ProjectRepository,
    capture_repository: CaptureRepository,
) -> None:
    deleted_project = project_repository.create("Delete me")
    kept_project = project_repository.create("Keep me")

    capture_repository.create(deleted_project.id, "First thought to delete")
    capture_repository.create(deleted_project.id, "Second thought to delete")
    kept_capture = capture_repository.create(kept_project.id, "Keep this thought")

    assert project_repository.delete(deleted_project.id) is True

    assert capture_repository.list_by_project(deleted_project.id) == []
    assert capture_repository.list_by_project(kept_project.id) == [kept_capture]


def test_capture_survives_database_reopening(tmp_path: Path) -> None:
    database_path = str(tmp_path / "devsnap.db")

    first_database = Database(database_path)

    try:
        project_repository = ProjectRepository(first_database.connection)
        capture_repository = CaptureRepository(first_database.connection)

        project = project_repository.create("DevSnap")
        created = capture_repository.create(project.id, "Remember this thought")
    finally:
        first_database.close()

    second_database = Database(database_path)

    try:
        capture_repository = CaptureRepository(second_database.connection)

        assert capture_repository.list_by_project(project.id) == [created]
    finally:
        second_database.close()
