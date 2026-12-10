import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.entities import NoteCategory, NotePriority
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.storage.database import Database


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


@pytest.fixture
def notes(database: Database) -> NoteRepository:
    return NoteRepository(database.connection)


def test_create_and_retrieve_note(projects, captures, notes) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Check the login handler")
    content = "  Handle expired sessions.\n"
    before = datetime.now(timezone.utc)
    created = notes.create(
        capture.id, content, NoteCategory.EDGE_CASE, NotePriority.HIGH
    )
    after = datetime.now(timezone.utc)

    assert created.id > 0
    assert created.capture_id == capture.id
    assert created.content == content
    assert created.category is NoteCategory.EDGE_CASE
    assert created.priority is NotePriority.HIGH
    assert created.is_done is False
    assert created.created_at.utcoffset() == timedelta(0)
    assert before <= created.created_at <= after
    assert notes.list_by_project(project.id) == [created]


def test_retrieved_note_has_correct_types(database, projects, captures, notes) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Check the login handler")
    timestamp = datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc)
    database.connection.execute(
        """INSERT INTO notes
           (capture_id, content, category, priority, is_done, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            capture.id,
            "Fix session expiry",
            "bug",
            "medium",
            True,
            timestamp.isoformat(),
        ),
    )
    database.connection.commit()

    retrieved = notes.list_by_project(project.id)[0]
    assert retrieved.category is NoteCategory.BUG
    assert retrieved.priority is NotePriority.MEDIUM
    assert retrieved.is_done is True
    assert isinstance(retrieved.is_done, bool)
    assert retrieved.created_at == timestamp
    assert isinstance(retrieved.created_at, datetime)


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_create_rejects_blank_content(projects, captures, notes, content: str) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")
    with pytest.raises(ValueError):
        notes.create(capture.id, content, NoteCategory.IDEA, NotePriority.LOW)
    assert notes.list_by_project(project.id) == []


def test_list_returns_empty_for_project_without_notes(
    projects, captures, notes
) -> None:
    project = projects.create("DevSnap")
    captures.create(project.id, "A capture without notes")
    assert notes.list_by_project(project.id) == []


def test_list_returns_empty_for_unknown_project(notes) -> None:
    assert notes.list_by_project(123) == []


def test_list_only_returns_requested_projects_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    first_project = projects.create("First")
    second_project = projects.create("Second")

    first_capture = captures.create(first_project.id, "First thought")
    second_capture = captures.create(second_project.id, "Second thought")
    third_capture = captures.create(first_project.id, "Another thought")

    first_note = notes.create(
        first_capture.id,
        "First note",
        NoteCategory.IDEA,
        NotePriority.LOW,
    )
    second_note = notes.create(
        second_capture.id,
        "Second note",
        NoteCategory.TASK,
        NotePriority.HIGH,
    )
    third_note = notes.create(
        third_capture.id,
        "Third note",
        NoteCategory.BUG,
        NotePriority.MEDIUM,
    )

    assert set(notes.list_by_project(first_project.id)) == {
        first_note,
        third_note,
    }
    assert notes.list_by_project(second_project.id) == [second_note]


def test_list_orders_by_timestamp_newest_first(projects, captures, notes) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")
    older_time = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)
    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = newer_time
        newer = notes.create(
            capture.id, "Newer note", NoteCategory.TASK, NotePriority.HIGH
        )
        clock.now.return_value = older_time
        older = notes.create(
            capture.id, "Older note", NoteCategory.IDEA, NotePriority.LOW
        )
    assert notes.list_by_project(project.id) == [newer, older]


def test_list_uses_id_to_break_timestamp_ties(projects, captures, notes) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = timestamp
        first = notes.create(
            capture.id, "First note", NoteCategory.IDEA, NotePriority.LOW
        )
        second = notes.create(
            capture.id, "Second note", NoteCategory.TASK, NotePriority.HIGH
        )
    assert notes.list_by_project(project.id) == [second, first]


def test_create_rejects_unknown_capture_and_recovers(
    database, projects, captures, notes
) -> None:
    with pytest.raises(NoteStorageError) as caught:
        notes.create(123, "Orphan note", NoteCategory.IDEA, NotePriority.LOW)
    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Valid thought")
    created = notes.create(
        capture.id, "Valid note", NoteCategory.TASK, NotePriority.MEDIUM
    )
    assert notes.list_by_project(project.id) == [created]


def test_delete_project_cascades_to_notes(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    deleted_project = projects.create("Delete me")
    kept_project = projects.create("Keep me")

    deleted_capture = captures.create(deleted_project.id, "Delete this thought")
    kept_capture = captures.create(kept_project.id, "Keep this thought")

    deleted_note = notes.create(
        deleted_capture.id,
        "Delete this note",
        NoteCategory.BUG,
        NotePriority.HIGH,
    )
    kept_note = notes.create(
        kept_capture.id,
        "Keep this note",
        NoteCategory.IDEA,
        NotePriority.LOW,
    )

    assert projects.delete(deleted_project.id) is True

    assert notes.list_by_project(deleted_project.id) == []
    assert notes.list_by_project(kept_project.id) == [kept_note]

    row = database.connection.execute(
        "SELECT id FROM notes WHERE id = ?",
        (deleted_note.id,),
    ).fetchone()

    assert row is None


def test_note_survives_database_reopening(tmp_path: Path) -> None:
    database_path = str(tmp_path / "devsnap.db")
    first_database = Database(database_path)
    try:
        projects = ProjectRepository(first_database.connection)
        captures = CaptureRepository(first_database.connection)
        notes = NoteRepository(first_database.connection)
        project = projects.create("DevSnap")
        capture = captures.create(project.id, "Remember this thought")
        created = notes.create(
            capture.id, "Remember this note", NoteCategory.QUESTION, NotePriority.MEDIUM
        )
    finally:
        first_database.close()

    second_database = Database(database_path)
    try:
        notes = NoteRepository(second_database.connection)
        assert notes.list_by_project(project.id) == [created]
    finally:
        second_database.close()
