import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.database import Database
from devsnap.entities import ExtractionStatus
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


# Creation and retrieval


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
    assert created.extraction_status is ExtractionStatus.PENDING

    loaded = captures.list_by_project(project.id)
    assert loaded == [created]
    assert loaded[0].extraction_status is ExtractionStatus.PENDING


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

    # Insert the newer timestamp first to verify timestamp ordering,
    # rather than relying only on insertion order.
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


# Deletion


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


# Extraction failure status


@pytest.mark.parametrize(
    "initial_status",
    [ExtractionStatus.PENDING, ExtractionStatus.FAILED],
)
def test_mark_extraction_failed_preserves_capture(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    initial_status: ExtractionStatus,
) -> None:
    project = projects.create("DevSnap")
    created = captures.create(project.id, "Keep the original transcript.")

    database.connection.execute(
        "UPDATE captures SET extraction_status = ? WHERE id = ?",
        (initial_status.value, created.id),
    )
    database.connection.commit()

    captures.mark_extraction_failed(created.id)

    loaded = captures.list_by_project(project.id)
    assert len(loaded) == 1

    capture = loaded[0]
    assert capture.id == created.id
    assert capture.project_id == created.project_id
    assert capture.transcript == created.transcript
    assert capture.created_at == created.created_at
    assert capture.extraction_status is ExtractionStatus.FAILED
    assert not database.connection.in_transaction


def test_mark_extraction_failed_does_not_change_other_captures(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    first = captures.create(project.id, "First thought")
    second = captures.create(project.id, "Second thought")

    captures.mark_extraction_failed(first.id)

    loaded = {capture.id: capture for capture in captures.list_by_project(project.id)}

    assert loaded[first.id].extraction_status is ExtractionStatus.FAILED
    assert loaded[second.id] == second


def test_mark_extraction_failed_rejects_succeeded_capture(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    created = captures.create(project.id, "Processed transcript")

    database.connection.execute(
        "UPDATE captures SET extraction_status = ? WHERE id = ?",
        (ExtractionStatus.SUCCEEDED.value, created.id),
    )
    database.connection.commit()

    with pytest.raises(CaptureStorageError):
        captures.mark_extraction_failed(created.id)

    loaded = captures.list_by_project(project.id)
    assert loaded[0].extraction_status is ExtractionStatus.SUCCEEDED
    assert not database.connection.in_transaction


def test_mark_extraction_failed_rejects_unknown_capture(
    database: Database,
    captures: CaptureRepository,
) -> None:
    with pytest.raises(CaptureStorageError):
        captures.mark_extraction_failed(999)

    assert not database.connection.in_transaction


def test_mark_extraction_failed_rolls_back_database_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> None:
    project = projects.create("DevSnap")
    created = captures.create(project.id, "Keep this transcript")

    # Simulate a database failure when updating the status.
    database.connection.execute("""
        CREATE TEMP TRIGGER reject_failed_status
        BEFORE UPDATE OF extraction_status ON captures
        WHEN NEW.extraction_status = 'failed'
        BEGIN
            SELECT RAISE(ABORT, 'Forced test failure');
        END
    """)
    database.connection.commit()

    with pytest.raises(CaptureStorageError) as caught:
        captures.mark_extraction_failed(created.id)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert captures.list_by_project(project.id) == [created]
    assert not database.connection.in_transaction

    # Remove the simulated failure and verify recovery.
    database.connection.execute("DROP TRIGGER reject_failed_status")
    database.connection.commit()

    captures.mark_extraction_failed(created.id)

    loaded = captures.list_by_project(project.id)
    assert loaded[0].extraction_status is ExtractionStatus.FAILED


# File storage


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


def test_failed_status_survives_database_reopening(tmp_path: Path) -> None:
    database_path = str(tmp_path / "devsnap.db")
    first_database = Database(database_path)

    try:
        projects = ProjectRepository(first_database.connection)
        captures = CaptureRepository(first_database.connection)

        project = projects.create("DevSnap")
        created = captures.create(project.id, "Retry this thought")
        captures.mark_extraction_failed(created.id)
    finally:
        first_database.close()

    second_database = Database(database_path)

    try:
        captures = CaptureRepository(second_database.connection)
        loaded = captures.list_by_project(project.id)

        assert len(loaded) == 1
        assert loaded[0].id == created.id
        assert loaded[0].transcript == created.transcript
        assert loaded[0].extraction_status is ExtractionStatus.FAILED
    finally:
        second_database.close()
