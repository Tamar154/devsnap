import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.database import Database
from devsnap.entities import NotePriority, NoteStatus, NoteType
from devsnap.extraction_models import ExtractedNote
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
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


@pytest.fixture
def notes(database: Database) -> NoteRepository:
    return NoteRepository(database.connection)


@pytest.fixture
def capture_id(
    projects: ProjectRepository,
    captures: CaptureRepository,
) -> int:
    project = projects.create("DevSnap")
    return captures.create(project.id, "Original transcript").id


def extracted(content: str) -> ExtractedNote:
    return ExtractedNote(
        content=content,
        type=NoteType.TASK,
        priority=NotePriority.MEDIUM,
    )


def test_create_many_saves_complete_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Two thoughts")
    inputs = [
        ExtractedNote(
            content="Fix the login crash.",
            type=NoteType.BUG,
            priority=NotePriority.HIGH,
        ),
        extracted("Add a login test."),
    ]

    before = datetime.now(timezone.utc)
    saved = notes.create_many(capture.id, inputs)
    after = datetime.now(timezone.utc)

    assert len(saved) == 2
    assert len({note.id for note in saved}) == 2

    for note, source in zip(saved, inputs, strict=True):
        assert note.id > 0
        assert note.capture_id == capture.id
        assert note.content == source.content
        assert note.type is source.type
        assert note.priority is source.priority
        assert note.status is NoteStatus.ACTIVE
        assert before <= note.created_at <= after
        assert note.created_at.utcoffset() == timedelta(0)

    assert saved[0].created_at == saved[1].created_at

    loaded = notes.list_by_project(project.id)
    assert loaded == list(reversed(saved))
    assert loaded[0].type is NoteType.TASK
    assert loaded[0].priority is NotePriority.MEDIUM
    assert loaded[0].status is NoteStatus.ACTIVE


def test_empty_batch_creates_nothing(
    database: Database,
    notes: NoteRepository,
    capture_id: int,
) -> None:
    assert notes.create_many(capture_id, []) == []
    assert database.connection.execute(
        "SELECT COUNT(*) FROM notes"
    ).fetchone()[0] == 0


def test_project_without_notes_returns_empty_list(
    projects: ProjectRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("Empty")

    assert notes.list_by_project(project.id) == []


def test_unknown_project_returns_empty_list(
    notes: NoteRepository,
) -> None:
    assert notes.list_by_project(999) == []


def test_list_includes_all_project_captures_but_excludes_other_projects(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    first_project = projects.create("First")
    second_project = projects.create("Second")

    first_capture = captures.create(first_project.id, "First capture")
    another_capture = captures.create(first_project.id, "Another capture")
    other_capture = captures.create(second_project.id, "Other project")

    first = notes.create_many(first_capture.id, [extracted("First task")])
    another = notes.create_many(another_capture.id, [extracted("Another task")])
    other = notes.create_many(other_capture.id, [extracted("Other task")])

    assert {
        note.id for note in notes.list_by_project(first_project.id)
    } == {first[0].id, another[0].id}
    assert notes.list_by_project(second_project.id) == other


def test_list_orders_by_timestamp_then_id(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Transcript")
    older_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = newer_time
        newer = notes.create_many(
            capture.id,
            [extracted("First newer task"), extracted("Second newer task")],
        )

        # Insert the older timestamp last to verify timestamp ordering.
        clock.now.return_value = older_time
        older = notes.create_many(capture.id, [extracted("Older task")])

    assert notes.list_by_project(project.id) == [
        newer[1],
        newer[0],
        older[0],
    ]


def test_unknown_capture_raises_storage_error(
    database: Database,
    notes: NoteRepository,
) -> None:
    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(999, [extracted("Task")])

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert database.connection.execute(
        "SELECT COUNT(*) FROM notes"
    ).fetchone()[0] == 0


def test_failed_batch_rolls_back_all_its_notes(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Transcript")
    existing = notes.create_many(capture.id, [extracted("Existing task")])

    # Force a database failure on the second insert of the next batch.
    database.connection.execute("""
        CREATE TEMP TRIGGER reject_test_note
        BEFORE INSERT ON notes
        WHEN NEW.content = 'Reject this task'
        BEGIN
            SELECT RAISE(ABORT, 'Forced test failure');
        END
    """)
    database.connection.commit()

    with pytest.raises(NoteStorageError):
        notes.create_many(
            capture.id,
            [
                extracted("This insert succeeds first"),
                extracted("Reject this task"),
            ],
        )

    assert not database.connection.in_transaction
    assert notes.list_by_project(project.id) == existing

    # A failed batch must not prevent subsequent successful saves.
    recovered = notes.create_many(capture.id, [extracted("Recovery task")])
    assert {
        note.id for note in notes.list_by_project(project.id)
    } == {existing[0].id, recovered[0].id}


def test_deleting_project_removes_its_notes_only(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    database: Database,
) -> None:
    deleted_project = projects.create("Delete")
    kept_project = projects.create("Keep")
    deleted_capture = captures.create(deleted_project.id, "Delete transcript")
    kept_capture = captures.create(kept_project.id, "Keep transcript")

    notes.create_many(deleted_capture.id, [extracted("Delete task")])
    kept = notes.create_many(kept_capture.id, [extracted("Keep task")])

    projects.delete(deleted_project.id)

    # Check the notes table directly: a JOIN could hide orphaned notes.
    remaining_ids = {
        row["id"]
        for row in database.connection.execute("SELECT id FROM notes")
    }
    assert remaining_ids == {kept[0].id}
    assert notes.list_by_project(kept_project.id) == kept


def test_notes_survive_database_reopening(tmp_path: Path) -> None:
    path = str(tmp_path / "devsnap.db")
    first_db = Database(path)

    try:
        project = ProjectRepository(first_db.connection).create("DevSnap")
        capture = CaptureRepository(first_db.connection).create(
            project.id, "Transcript"
        )
        saved = NoteRepository(first_db.connection).create_many(
            capture.id, [extracted("Remember this task")]
        )
    finally:
        first_db.close()

    second_db = Database(path)

    try:
        loaded = NoteRepository(second_db.connection).list_by_project(project.id)
        assert loaded == saved
    finally:
        second_db.close()