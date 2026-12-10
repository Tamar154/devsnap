import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.entities import NoteCategory, NotePriority
from devsnap.extraction.note_extractor import ExtractedNote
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


def test_create_and_retrieve_note(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Check the login handler")

    extracted = ExtractedNote(
        content="Handle expired sessions.",
        category=NoteCategory.EDGE_CASE,
        priority=NotePriority.HIGH,
    )

    before = datetime.now(timezone.utc)
    created = notes.create_many(capture.id, [extracted])[0]
    after = datetime.now(timezone.utc)

    assert created.id > 0
    assert created.capture_id == capture.id
    assert created.content == extracted.content
    assert created.category is NoteCategory.EDGE_CASE
    assert created.priority is NotePriority.HIGH
    assert created.is_done is False
    assert created.created_at.utcoffset() == timedelta(0)
    assert before <= created.created_at <= after
    assert notes.list_by_project(project.id) == [created]


def test_create_many_saves_multiple_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    extracted = [
        ExtractedNote(
            content="Fix login",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        ),
        ExtractedNote(
            content="Add dark mode",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
        ),
        ExtractedNote(
            content="Write repository tests",
            category=NoteCategory.TASK,
            priority=NotePriority.MEDIUM,
        ),
    ]

    created = notes.create_many(capture.id, extracted)

    assert len(created) == len(extracted)
    assert len({note.id for note in created}) == len(extracted)

    for actual, expected in zip(created, extracted):
        assert actual.capture_id == capture.id
        assert actual.content == expected.content
        assert actual.category is expected.category
        assert actual.priority is expected.priority
        assert actual.is_done is False

    assert set(notes.list_by_project(project.id)) == set(created)


def test_create_many_with_empty_list(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "No meaningful thoughts")

    assert notes.create_many(capture.id, []) == []
    assert notes.list_by_project(project.id) == []


def test_retrieved_note_has_correct_types(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Check the login handler")
    timestamp = datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc)

    database.connection.execute(
        """
        INSERT INTO notes
            (capture_id, content, category, priority, is_done, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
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
    assert retrieved.created_at == timestamp
    assert isinstance(retrieved.created_at, datetime)


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_create_many_rejects_blank_content(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    content: str,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    extracted = ExtractedNote(
        content="Valid content",
        category=NoteCategory.IDEA,
        priority=NotePriority.LOW,
    )

    # Assignment bypasses Pydantic validation by default.
    # This tests the repository's defensive validation.
    extracted.content = content

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(capture.id, [extracted])

    assert isinstance(caught.value.__cause__, ValueError)
    assert notes.list_by_project(project.id) == []


def test_list_returns_empty_for_project_without_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    captures.create(project.id, "A capture without notes")

    assert notes.list_by_project(project.id) == []


def test_list_returns_empty_for_unknown_project(
    notes: NoteRepository,
) -> None:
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

    first_note = notes.create_many(
        first_capture.id,
        [
            ExtractedNote(
                content="First note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    second_note = notes.create_many(
        second_capture.id,
        [
            ExtractedNote(
                content="Second note",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    third_note = notes.create_many(
        third_capture.id,
        [
            ExtractedNote(
                content="Third note",
                category=NoteCategory.BUG,
                priority=NotePriority.MEDIUM,
            )
        ],
    )[0]

    assert set(notes.list_by_project(first_project.id)) == {
        first_note,
        third_note,
    }
    assert notes.list_by_project(second_project.id) == [second_note]


def test_list_orders_by_timestamp_newest_first(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    older_time = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = newer_time

        newer = notes.create_many(
            capture.id,
            [
                ExtractedNote(
                    content="Newer note",
                    category=NoteCategory.TASK,
                    priority=NotePriority.HIGH,
                )
            ],
        )[0]

        clock.now.return_value = older_time

        older = notes.create_many(
            capture.id,
            [
                ExtractedNote(
                    content="Older note",
                    category=NoteCategory.IDEA,
                    priority=NotePriority.LOW,
                )
            ],
        )[0]

    assert notes.list_by_project(project.id) == [newer, older]


def test_list_uses_id_to_break_timestamp_ties(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = timestamp

        first, second = notes.create_many(
            capture.id,
            [
                ExtractedNote(
                    content="First note",
                    category=NoteCategory.IDEA,
                    priority=NotePriority.LOW,
                ),
                ExtractedNote(
                    content="Second note",
                    category=NoteCategory.TASK,
                    priority=NotePriority.HIGH,
                ),
            ],
        )

    assert notes.list_by_project(project.id) == [second, first]


def test_create_many_rejects_unknown_capture_and_recovers(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    extracted = ExtractedNote(
        content="Orphan note",
        category=NoteCategory.IDEA,
        priority=NotePriority.LOW,
    )

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(123, [extracted])

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction

    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Valid thought")

    created = notes.create_many(
        capture.id,
        [
            ExtractedNote(
                content="Valid note",
                category=NoteCategory.TASK,
                priority=NotePriority.MEDIUM,
            )
        ],
    )

    assert notes.list_by_project(project.id) == created


def test_create_many_rolls_back_on_partial_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    existing = notes.create_many(
        capture.id,
        [
            ExtractedNote(
                content="Previously saved note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    # Simulate a database failure during the second insertion.
    database.connection.execute("""
        CREATE TRIGGER reject_note
        BEFORE INSERT ON notes
        WHEN NEW.content = 'Fail this note'
        BEGIN
            SELECT RAISE(ABORT, 'Simulated insertion failure');
        END
        """)
    database.connection.commit()

    extracted = [
        ExtractedNote(
            content="First note",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        ),
        ExtractedNote(
            content="Fail this note",
            category=NoteCategory.TASK,
            priority=NotePriority.MEDIUM,
        ),
        ExtractedNote(
            content="Third note",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
        ),
    ]

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(capture.id, extracted)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction

    # Previously committed notes must remain untouched.
    assert notes.list_by_project(project.id) == [existing]


def test_create_many_recovers_after_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    valid = ExtractedNote(
        content="Valid note",
        category=NoteCategory.TASK,
        priority=NotePriority.MEDIUM,
    )

    invalid = ExtractedNote(
        content="Initially valid",
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )
    invalid.content = "   "

    with pytest.raises(NoteStorageError):
        notes.create_many(capture.id, [valid, invalid])

    assert notes.list_by_project(project.id) == []
    assert not database.connection.in_transaction

    created = notes.create_many(capture.id, [valid])

    assert len(created) == 1
    assert notes.list_by_project(project.id) == created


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

    deleted_note = notes.create_many(
        deleted_capture.id,
        [
            ExtractedNote(
                content="Delete this note",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    kept_note = notes.create_many(
        kept_capture.id,
        [
            ExtractedNote(
                content="Keep this note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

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

        created = notes.create_many(
            capture.id,
            [
                ExtractedNote(
                    content="Remember this note",
                    category=NoteCategory.QUESTION,
                    priority=NotePriority.MEDIUM,
                )
            ],
        )
    finally:
        first_database.close()

    second_database = Database(database_path)

    try:
        notes = NoteRepository(second_database.connection)
        assert notes.list_by_project(project.id) == created
    finally:
        second_database.close()
