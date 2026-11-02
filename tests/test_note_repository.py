from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.database import Database
from devsnap.entities import (
    ExtractionStatus,
    NotePriority,
    NoteStatus,
    NoteType,
)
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


def extracted(content: str) -> ExtractedNote:
    return ExtractedNote(
        content=content,
        type=NoteType.TASK,
        priority=NotePriority.MEDIUM,
    )


def capture_status(
    database: Database,
    capture_id: int,
) -> ExtractionStatus:
    row = database.connection.execute(
        "SELECT extraction_status FROM captures WHERE id = ?",
        (capture_id,),
    ).fetchone()

    assert row is not None
    return ExtractionStatus(row["extraction_status"])


def test_save_extraction_saves_notes_and_marks_success(
    database: Database,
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
    saved = notes.save_extraction(capture.id, inputs)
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
    assert capture_status(database, capture.id) is ExtractionStatus.SUCCEEDED

    loaded = notes.list_by_project(project.id)
    assert loaded == list(reversed(saved))
    assert loaded[0].type is NoteType.TASK
    assert loaded[0].priority is NotePriority.MEDIUM
    assert loaded[0].status is NoteStatus.ACTIVE


@pytest.mark.parametrize(
    "initial_status",
    [ExtractionStatus.PENDING, ExtractionStatus.FAILED],
)
def test_pending_or_failed_capture_can_succeed(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    initial_status: ExtractionStatus,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Transcript")

    database.connection.execute(
        "UPDATE captures SET extraction_status = ? WHERE id = ?",
        (initial_status.value, capture.id),
    )
    database.connection.commit()

    saved = notes.save_extraction(capture.id, [extracted("Task")])

    assert notes.list_by_project(project.id) == saved
    assert capture_status(database, capture.id) is ExtractionStatus.SUCCEEDED


def test_empty_extraction_still_marks_success(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "No actionable thoughts")

    assert notes.save_extraction(capture.id, []) == []

    assert notes.list_by_project(project.id) == []
    assert capture_status(database, capture.id) is ExtractionStatus.SUCCEEDED


@pytest.mark.parametrize("first_result_is_empty", [False, True])
def test_successful_capture_cannot_be_saved_again(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    first_result_is_empty: bool,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Transcript")
    first_result = [] if first_result_is_empty else [extracted("Original task")]

    saved = notes.save_extraction(capture.id, first_result)

    with pytest.raises(NoteStorageError):
        notes.save_extraction(capture.id, [extracted("Duplicate task")])

    assert notes.list_by_project(project.id) == saved
    assert capture_status(database, capture.id) is ExtractionStatus.SUCCEEDED
    assert not database.connection.in_transaction


@pytest.mark.parametrize("empty_result", [False, True])
def test_unknown_capture_is_rejected(
    database: Database,
    notes: NoteRepository,
    empty_result: bool,
) -> None:
    result = [] if empty_result else [extracted("Task")]

    with pytest.raises(NoteStorageError):
        notes.save_extraction(999, result)

    assert database.connection.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
    assert not database.connection.in_transaction


@pytest.mark.parametrize(
    "initial_status",
    [ExtractionStatus.PENDING, ExtractionStatus.FAILED],
)
def test_failed_insert_rolls_back_notes_and_status(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    initial_status: ExtractionStatus,
) -> None:
    project = projects.create("DevSnap")

    previous_capture = captures.create(project.id, "Previous transcript")
    previous_notes = notes.save_extraction(
        previous_capture.id, [extracted("Existing task")]
    )

    capture = captures.create(project.id, "New transcript")
    database.connection.execute(
        "UPDATE captures SET extraction_status = ? WHERE id = ?",
        (initial_status.value, capture.id),
    )

    # Force the second note insert to fail after the first has succeeded.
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
        notes.save_extraction(
            capture.id,
            [
                extracted("First insert"),
                extracted("Reject this task"),
            ],
        )

    assert notes.list_by_project(project.id) == previous_notes
    assert capture_status(database, capture.id) is initial_status
    assert not database.connection.in_transaction

    # The rolled-back capture remains eligible for a successful retry.
    recovered = notes.save_extraction(capture.id, [extracted("Recovery task")])

    assert capture_status(database, capture.id) is ExtractionStatus.SUCCEEDED
    assert {note.id for note in notes.list_by_project(project.id)} == {
        previous_notes[0].id,
        recovered[0].id,
    }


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


def test_notes_are_isolated_by_project(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    first_project = projects.create("First")
    second_project = projects.create("Second")

    first_capture = captures.create(first_project.id, "First capture")
    another_capture = captures.create(first_project.id, "Another capture")
    other_capture = captures.create(second_project.id, "Other project")

    first = notes.save_extraction(first_capture.id, [extracted("First task")])
    another = notes.save_extraction(another_capture.id, [extracted("Another task")])
    other = notes.save_extraction(other_capture.id, [extracted("Other task")])

    assert {note.id for note in notes.list_by_project(first_project.id)} == {
        first[0].id,
        another[0].id,
    }
    assert notes.list_by_project(second_project.id) == other


def test_list_orders_by_timestamp_then_id(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    newer_capture = captures.create(project.id, "Newer extraction")
    older_capture = captures.create(project.id, "Older extraction")

    older_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = newer_time
        newer = notes.save_extraction(
            newer_capture.id,
            [extracted("First newer task"), extracted("Second newer task")],
        )

        # Insert the older timestamp last to test timestamp ordering.
        clock.now.return_value = older_time
        older = notes.save_extraction(older_capture.id, [extracted("Older task")])

    assert notes.list_by_project(project.id) == [
        newer[1],
        newer[0],
        older[0],
    ]


def test_deleting_project_removes_its_notes_only(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    deleted_project = projects.create("Delete")
    kept_project = projects.create("Keep")
    deleted_capture = captures.create(deleted_project.id, "Delete transcript")
    kept_capture = captures.create(kept_project.id, "Keep transcript")

    notes.save_extraction(deleted_capture.id, [extracted("Delete task")])
    kept = notes.save_extraction(kept_capture.id, [extracted("Keep task")])

    projects.delete(deleted_project.id)

    # Inspect the table directly so a JOIN cannot hide orphaned notes.
    remaining_ids = {
        row["id"] for row in database.connection.execute("SELECT id FROM notes")
    }
    assert remaining_ids == {kept[0].id}
    assert notes.list_by_project(kept_project.id) == kept


def test_notes_and_status_survive_database_reopening(tmp_path: Path) -> None:
    path = str(tmp_path / "devsnap.db")
    first_db = Database(path)

    try:
        project = ProjectRepository(first_db.connection).create("DevSnap")
        capture = CaptureRepository(first_db.connection).create(
            project.id, "Transcript"
        )
        saved = NoteRepository(first_db.connection).save_extraction(
            capture.id, [extracted("Remember this task")]
        )
    finally:
        first_db.close()

    second_db = Database(path)

    try:
        loaded = NoteRepository(second_db.connection).list_by_project(project.id)

        assert loaded == saved
        assert capture_status(second_db, capture.id) is ExtractionStatus.SUCCEEDED
    finally:
        second_db.close()
