import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.entities import NoteCategory, NotePriority, NoteDraft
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


# Creation tests


def test_create_and_retrieve_note(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Check the login handler")

    extracted = NoteDraft(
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
    assert notes.list_notes(project.id) == [created]


def test_create_many_saves_multiple_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    extracted = [
        NoteDraft(
            content="Fix login",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        ),
        NoteDraft(
            content="Add dark mode",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
        ),
        NoteDraft(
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

    assert set(notes.list_notes(project.id)) == set(created)


def test_create_many_with_empty_list(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "No meaningful thoughts")

    assert notes.create_many(capture.id, []) == []
    assert notes.list_notes(project.id) == []


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_create_many_rejects_blank_content(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    content: str,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    extracted = NoteDraft(
        content=content,
        category=NoteCategory.IDEA,
        priority=NotePriority.LOW,
    )

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(capture.id, [extracted])

    assert isinstance(caught.value.__cause__, ValueError)
    assert notes.list_notes(project.id) == []


def test_create_many_rejects_unknown_capture_and_recovers(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    extracted = NoteDraft(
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
            NoteDraft(
                content="Valid note",
                category=NoteCategory.TASK,
                priority=NotePriority.MEDIUM,
            )
        ],
    )

    assert notes.list_notes(project.id) == created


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
            NoteDraft(
                content="Previously saved note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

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
        NoteDraft(
            content="First note",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        ),
        NoteDraft(
            content="Fail this note",
            category=NoteCategory.TASK,
            priority=NotePriority.MEDIUM,
        ),
        NoteDraft(
            content="Third note",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
        ),
    ]

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(capture.id, extracted)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [existing]


def test_create_many_recovers_after_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    valid = NoteDraft(
        content="Valid note",
        category=NoteCategory.TASK,
        priority=NotePriority.MEDIUM,
    )

    invalid = NoteDraft(
        content="   ",
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )

    with pytest.raises(NoteStorageError):
        notes.create_many(capture.id, [valid, invalid])

    assert notes.list_notes(project.id) == []
    assert not database.connection.in_transaction

    created = notes.create_many(capture.id, [valid])

    assert len(created) == 1
    assert notes.list_notes(project.id) == created


# Retrieval tests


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

    retrieved = notes.list_notes(
        project.id,
        show_done=True,
    )[0]

    assert retrieved.category is NoteCategory.BUG
    assert retrieved.priority is NotePriority.MEDIUM
    assert retrieved.is_done is True
    assert retrieved.created_at == timestamp
    assert isinstance(retrieved.created_at, datetime)


def test_list_returns_empty_for_project_without_notes(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    captures.create(project.id, "A capture without notes")

    assert notes.list_notes(project.id) == []


def test_list_returns_empty_for_unknown_project(
    notes: NoteRepository,
) -> None:
    assert notes.list_notes(123) == []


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
            NoteDraft(
                content="First note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    second_note = notes.create_many(
        second_capture.id,
        [
            NoteDraft(
                content="Second note",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    third_note = notes.create_many(
        third_capture.id,
        [
            NoteDraft(
                content="Third note",
                category=NoteCategory.BUG,
                priority=NotePriority.MEDIUM,
            )
        ],
    )[0]

    assert set(notes.list_notes(first_project.id)) == {
        first_note,
        third_note,
    }
    assert notes.list_notes(second_project.id) == [second_note]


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
                NoteDraft(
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
                NoteDraft(
                    content="Older note",
                    category=NoteCategory.IDEA,
                    priority=NotePriority.LOW,
                )
            ],
        )[0]

    assert notes.list_notes(project.id) == [newer, older]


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
                NoteDraft(
                    content="First note",
                    category=NoteCategory.IDEA,
                    priority=NotePriority.LOW,
                ),
                NoteDraft(
                    content="Second note",
                    category=NoteCategory.TASK,
                    priority=NotePriority.HIGH,
                ),
            ],
        )

    assert notes.list_notes(project.id) == [second, first]


# Update tests


def test_update_note(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Fix something")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Original content",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    draft = NoteDraft(
        content="Updated content",
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )

    assert notes.update(original.id, draft) is True
    assert not database.connection.in_transaction

    retrieved = notes.list_notes(project.id, show_done=True)
    assert len(retrieved) == 1

    updated = retrieved[0]

    assert updated.content == draft.content
    assert updated.category is draft.category
    assert updated.priority is draft.priority

    assert updated.id == original.id
    assert updated.capture_id == original.capture_id
    assert updated.created_at == original.created_at
    assert updated.is_done == original.is_done


def test_update_preserves_completion_status(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A completed thought")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Original task",
                category=NoteCategory.TASK,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    assert notes.set_done(original.id, True) is True

    draft = NoteDraft(
        content="Updated task",
        category=NoteCategory.TASK,
        priority=NotePriority.HIGH,
    )

    assert notes.update(original.id, draft) is True

    updated = notes.list_notes(project.id, show_done=True)[0]

    assert updated.content == draft.content
    assert updated.is_done is True


def test_update_only_changes_requested_note(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    first, second = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="First note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
            NoteDraft(
                content="Second note",
                category=NoteCategory.TASK,
                priority=NotePriority.MEDIUM,
            ),
        ],
    )

    draft = NoteDraft(
        content="Updated first note",
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )

    assert notes.update(first.id, draft) is True

    retrieved = {note.id: note for note in notes.list_notes(project.id)}

    assert len(retrieved) == 2
    assert retrieved[first.id].content == draft.content
    assert retrieved[second.id] == second


def test_update_returns_false_for_unknown_note(
    database: Database,
    notes: NoteRepository,
) -> None:
    draft = NoteDraft(
        content="Updated content",
        category=NoteCategory.TASK,
        priority=NotePriority.HIGH,
    )

    assert notes.update(123, draft) is False
    assert not database.connection.in_transaction


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_update_rejects_blank_content(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
    content: str,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Valid content",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    invalid = NoteDraft(
        content=content,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )

    with pytest.raises(NoteStorageError) as caught:
        notes.update(original.id, invalid)

    assert isinstance(caught.value.__cause__, ValueError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]


def test_update_rolls_back_on_database_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Original content",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    database.connection.execute("""
        CREATE TRIGGER reject_note_update
        BEFORE UPDATE OF content ON notes
        WHEN NEW.content = 'Reject this update'
        BEGIN
            SELECT RAISE(ABORT, 'Simulated update failure');
        END
        """)
    database.connection.commit()

    rejected = NoteDraft(
        content="Reject this update",
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    )

    with pytest.raises(NoteStorageError) as caught:
        notes.update(original.id, rejected)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]

    valid = NoteDraft(
        content="Successful update",
        category=NoteCategory.TASK,
        priority=NotePriority.MEDIUM,
    )

    assert notes.update(original.id, valid) is True

    updated = notes.list_notes(project.id)[0]
    assert updated.content == valid.content


# Completion tests


def test_set_done_marks_note_as_completed(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A task")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    assert original.is_done is False
    assert notes.set_done(original.id, True) is True
    assert not database.connection.in_transaction

    updated = notes.list_notes(project.id, show_done=True)[0]

    assert updated.is_done is True
    assert updated.id == original.id
    assert updated.capture_id == original.capture_id
    assert updated.content == original.content
    assert updated.category is original.category
    assert updated.priority is original.priority
    assert updated.created_at == original.created_at


def test_set_done_marks_note_as_incomplete(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A task")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    assert notes.set_done(original.id, True) is True
    assert notes.list_notes(project.id, show_done=True)[0].is_done is True

    assert notes.set_done(original.id, False) is True
    assert notes.list_notes(project.id) == [original]


def test_set_done_is_idempotent(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A task")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    assert notes.set_done(original.id, True) is True
    completed = notes.list_notes(project.id, show_done=True)[0]

    assert notes.set_done(original.id, True) is True
    assert notes.list_notes(project.id, show_done=True) == [completed]

    assert notes.set_done(original.id, False) is True
    assert notes.set_done(original.id, False) is True
    assert notes.list_notes(project.id) == [original]


def test_set_done_only_changes_requested_note(
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple tasks")

    first, second = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="First task",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Second task",
                category=NoteCategory.TASK,
                priority=NotePriority.LOW,
            ),
        ],
    )

    assert notes.set_done(first.id, True) is True

    retrieved = {note.id: note for note in notes.list_notes(project.id, show_done=True)}

    assert len(retrieved) == 2
    assert retrieved[first.id].is_done is True
    assert retrieved[second.id] == second


def test_set_done_returns_false_for_unknown_note(
    database: Database,
    notes: NoteRepository,
) -> None:
    assert notes.set_done(123, True) is False
    assert not database.connection.in_transaction


def test_set_done_rolls_back_on_database_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A task")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    database.connection.execute("""
        CREATE TRIGGER reject_completion
        BEFORE UPDATE OF is_done ON notes
        BEGIN
            SELECT RAISE(ABORT, 'Simulated completion failure');
        END
        """)
    database.connection.commit()

    with pytest.raises(NoteStorageError) as caught:
        notes.set_done(original.id, True)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]

    database.connection.execute("DROP TRIGGER reject_completion")
    database.connection.commit()

    assert notes.set_done(original.id, True) is True
    assert notes.list_notes(project.id, show_done=True)[0].is_done is True


# Deletion tests


def test_delete_note_preserves_other_notes_and_capture(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    deleted, kept = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Delete this note",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Keep this note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
        ],
    )

    assert notes.delete(deleted.id) is True
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [kept]

    deleted_row = database.connection.execute(
        "SELECT id FROM notes WHERE id = ?",
        (deleted.id,),
    ).fetchone()

    assert deleted_row is None

    capture_row = database.connection.execute(
        "SELECT id, transcript FROM captures WHERE id = ?",
        (capture.id,),
    ).fetchone()

    assert capture_row is not None
    assert capture_row["id"] == capture.id
    assert capture_row["transcript"] == capture.transcript

    assert projects.get(project.id) == project

    # Deleting the same note again should report that it no longer exists.
    assert notes.delete(deleted.id) is False
    assert notes.list_notes(project.id) == [kept]


def test_delete_returns_false_for_unknown_note(
    database: Database,
    notes: NoteRepository,
) -> None:
    assert notes.delete(123) is False
    assert not database.connection.in_transaction


def test_delete_rolls_back_on_database_failure(
    database: Database,
    projects: ProjectRepository,
    captures: CaptureRepository,
    notes: NoteRepository,
) -> None:
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    original = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Keep this note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    database.connection.execute("""
        CREATE TRIGGER reject_note_deletion
        BEFORE DELETE ON notes
        BEGIN
            SELECT RAISE(ABORT, 'Simulated deletion failure');
        END
        """)
    database.connection.commit()

    with pytest.raises(NoteStorageError) as caught:
        notes.delete(original.id)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]

    database.connection.execute("DROP TRIGGER reject_note_deletion")
    database.connection.commit()

    assert notes.delete(original.id) is True
    assert notes.list_notes(project.id) == []


# Cascade and persistence tests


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
            NoteDraft(
                content="Delete this note",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    kept_note = notes.create_many(
        kept_capture.id,
        [
            NoteDraft(
                content="Keep this note",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    assert projects.delete(deleted_project.id) is True

    assert notes.list_notes(deleted_project.id) == []
    assert notes.list_notes(kept_project.id) == [kept_note]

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
                NoteDraft(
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
        assert notes.list_notes(project.id) == created
    finally:
        second_database.close()


# Category filtering


def test_list_notes_filters_by_category(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    bug, idea, task = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Fix login",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Add dark mode",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.MEDIUM,
            ),
        ],
    )

    assert notes.list_notes(project.id, NoteCategory.BUG) == [bug]
    assert notes.list_notes(project.id, NoteCategory.IDEA) == [idea]
    assert notes.list_notes(project.id, NoteCategory.TASK) == [task]

    assert set(notes.list_notes(project.id)) == {bug, idea, task}


def test_list_notes_returns_empty_for_unmatched_category(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Fix login",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )

    assert notes.list_notes(project.id, NoteCategory.IDEA) == []


def test_category_filter_preserves_project_isolation(projects, captures, notes):
    first_project = projects.create("First project")
    second_project = projects.create("Second project")

    first_capture = captures.create(first_project.id, "First thought")
    second_capture = captures.create(second_project.id, "Second thought")

    first_note = notes.create_many(
        first_capture.id,
        [
            NoteDraft(
                content="First bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    second_note = notes.create_many(
        second_capture.id,
        [
            NoteDraft(
                content="Second bug",
                category=NoteCategory.BUG,
                priority=NotePriority.LOW,
            )
        ],
    )[0]

    assert notes.list_notes(first_project.id, NoteCategory.BUG) == [first_note]

    assert notes.list_notes(second_project.id, NoteCategory.BUG) == [second_note]


# Category counts


def test_get_category_counts(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="First bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Second bug",
                category=NoteCategory.BUG,
                priority=NotePriority.MEDIUM,
            ),
            NoteDraft(
                content="An idea",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
        ],
    )

    counts = notes.get_category_counts(project.id)

    assert counts == {
        NoteCategory.BUG: 2,
        NoteCategory.EDGE_CASE: 0,
        NoteCategory.IDEA: 1,
        NoteCategory.TASK: 0,
        NoteCategory.QUESTION: 0,
    }

    assert sum(counts.values()) == 3
    assert all(isinstance(key, NoteCategory) for key in counts)
    assert all(type(value) is int for value in counts.values())


def test_get_category_counts_for_empty_project(projects, notes):
    project = projects.create("Empty project")

    assert notes.get_category_counts(project.id) == {
        category: 0 for category in NoteCategory
    }


def test_get_category_counts_for_unknown_project(notes):
    assert notes.get_category_counts(123) == {category: 0 for category in NoteCategory}


def test_get_category_counts_only_includes_requested_project(projects, captures, notes):
    first_project = projects.create("First project")
    second_project = projects.create("Second project")

    first_capture = captures.create(first_project.id, "First thought")
    second_capture = captures.create(second_project.id, "Second thought")

    notes.create_many(
        first_capture.id,
        [
            NoteDraft(
                content="First bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )

    notes.create_many(
        second_capture.id,
        [
            NoteDraft(
                content="Second bug",
                category=NoteCategory.BUG,
                priority=NotePriority.LOW,
            ),
            NoteDraft(
                content="An idea",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
        ],
    )

    first_counts = notes.get_category_counts(first_project.id)
    second_counts = notes.get_category_counts(second_project.id)

    assert first_counts[NoteCategory.BUG] == 1
    assert first_counts[NoteCategory.IDEA] == 0
    assert sum(first_counts.values()) == 1

    assert second_counts[NoteCategory.BUG] == 1
    assert second_counts[NoteCategory.IDEA] == 1
    assert sum(second_counts.values()) == 2


def test_note_counts_reflect_category_update(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    note = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Fix login",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    draft = NoteDraft(
        content=note.content,
        category=NoteCategory.TASK,
        priority=note.priority,
    )

    assert notes.update(note.id, draft) is True

    counts = notes.get_category_counts(project.id)

    assert counts[NoteCategory.BUG] == 0
    assert counts[NoteCategory.TASK] == 1
    assert sum(counts.values()) == 1


def test_note_counts_reflect_deletion(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    note = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Fix login",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    assert notes.delete(note.id) is True

    assert notes.get_category_counts(project.id) == {
        category: 0 for category in NoteCategory
    }


def test_note_counts_include_completed_notes(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "A thought")

    note = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Write tests",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            )
        ],
    )[0]

    assert notes.set_done(note.id, True) is True

    counts = notes.get_category_counts(project.id, show_done=True)

    assert counts[NoteCategory.TASK] == 1
    assert sum(counts.values()) == 1


# Priority filtering


@pytest.fixture
def priority_dataset(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    created = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="High priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Low priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.LOW,
            ),
            NoteDraft(
                content="High priority task",
                category=NoteCategory.TASK,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Medium priority idea",
                category=NoteCategory.IDEA,
                priority=NotePriority.MEDIUM,
            ),
        ],
    )

    return project, created


def test_list_notes_filters_by_priority(notes, priority_dataset):
    project, created = priority_dataset

    assert set(notes.list_notes(project.id, priority=NotePriority.HIGH)) == {
        created[0],
        created[2],
    }

    assert notes.list_notes(project.id, priority=NotePriority.LOW) == [created[1]]

    assert notes.list_notes(project.id, priority=NotePriority.MEDIUM) == [created[3]]


def test_list_notes_combines_category_and_priority(notes, priority_dataset):
    project, created = priority_dataset

    assert notes.list_notes(
        project.id,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
    ) == [created[0]]


def test_combined_filters_return_empty_when_no_match(notes, priority_dataset):
    project, _ = priority_dataset

    assert (
        notes.list_notes(
            project.id,
            category=NoteCategory.BUG,
            priority=NotePriority.MEDIUM,
        )
        == []
    )


def test_priority_filter_preserves_project_isolation(
    projects, captures, notes, priority_dataset
):
    project, created = priority_dataset

    other_project = projects.create("Another project")
    other_capture = captures.create(other_project.id, "Another thought")

    notes.create_many(
        other_capture.id,
        [
            NoteDraft(
                content="Another high priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )

    assert set(notes.list_notes(project.id, priority=NotePriority.HIGH)) == {
        created[0],
        created[2],
    }


# Priority counts


def test_get_priority_counts_for_all_categories(notes, priority_dataset):
    project, _ = priority_dataset

    counts = notes.get_priority_counts(project.id)

    assert counts == {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }

    assert all(isinstance(key, NotePriority) for key in counts)
    assert all(type(value) is int for value in counts.values())


def test_get_priority_counts_for_selected_category(notes, priority_dataset):
    project, _ = priority_dataset

    assert notes.get_priority_counts(project.id, NoteCategory.BUG) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 1,
    }


def test_get_priority_counts_for_unmatched_category(notes, priority_dataset):
    project, _ = priority_dataset

    assert notes.get_priority_counts(project.id, NoteCategory.QUESTION) == {
        priority: 0 for priority in NotePriority
    }


def test_get_priority_counts_for_empty_project(projects, notes):
    project = projects.create("Empty project")

    assert notes.get_priority_counts(project.id) == {
        priority: 0 for priority in NotePriority
    }


def test_get_priority_counts_for_unknown_project(notes):
    assert notes.get_priority_counts(123) == {priority: 0 for priority in NotePriority}


def test_priority_counts_are_project_specific(
    projects, captures, notes, priority_dataset
):
    project, _ = priority_dataset

    other_project = projects.create("Another project")
    other_capture = captures.create(other_project.id, "Another thought")

    notes.create_many(
        other_capture.id,
        [
            NoteDraft(
                content="Another high priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            )
        ],
    )

    assert notes.get_priority_counts(project.id) == {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }

    assert notes.get_priority_counts(other_project.id) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 0,
    }


def test_priority_counts_reflect_priority_update(notes, priority_dataset):
    project, created = priority_dataset
    note = created[0]

    draft = NoteDraft(
        content=note.content,
        category=note.category,
        priority=NotePriority.LOW,
    )

    assert notes.update(note.id, draft) is True

    assert notes.get_priority_counts(project.id, NoteCategory.BUG) == {
        NotePriority.HIGH: 0,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 2,
    }


def test_priority_counts_reflect_category_update(notes, priority_dataset):
    project, created = priority_dataset
    note = created[0]

    draft = NoteDraft(
        content=note.content,
        category=NoteCategory.TASK,
        priority=note.priority,
    )

    assert notes.update(note.id, draft) is True

    assert notes.get_priority_counts(project.id, NoteCategory.BUG) == {
        NotePriority.HIGH: 0,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 1,
    }


def test_priority_counts_reflect_deletion(notes, priority_dataset):
    project, created = priority_dataset

    assert notes.delete(created[0].id) is True

    assert notes.get_priority_counts(project.id) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }


def test_priority_counts_include_completed_notes(notes, priority_dataset):
    project, created = priority_dataset

    assert notes.set_done(created[0].id, True) is True

    assert notes.get_priority_counts(project.id, show_done=True) == {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }


# Completion filtering


@pytest.fixture
def completion_dataset(projects, captures, notes):
    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Multiple thoughts")

    created = notes.create_many(
        capture.id,
        [
            NoteDraft(
                content="Open high priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Completed high priority bug",
                category=NoteCategory.BUG,
                priority=NotePriority.HIGH,
            ),
            NoteDraft(
                content="Open low priority idea",
                category=NoteCategory.IDEA,
                priority=NotePriority.LOW,
            ),
            NoteDraft(
                content="Completed medium priority task",
                category=NoteCategory.TASK,
                priority=NotePriority.MEDIUM,
            ),
        ],
    )

    notes.set_done(created[1].id, True)
    notes.set_done(created[3].id, True)

    return project, created


def test_list_notes_excludes_completed_notes_by_default(notes, completion_dataset):
    project, created = completion_dataset

    retrieved = notes.list_notes(project.id)

    assert {note.id for note in retrieved} == {
        created[0].id,
        created[2].id,
    }

    assert all(not note.is_done for note in retrieved)


def test_show_done_includes_completed_and_incomplete_notes(notes, completion_dataset):
    project, created = completion_dataset

    retrieved = notes.list_notes(project.id, show_done=True)

    assert {note.id for note in retrieved} == {note.id for note in created}

    assert sum(note.is_done for note in retrieved) == 2


@pytest.mark.parametrize("show_done", [True, False])
def test_completion_filter_combines_with_category_and_priority(
    notes, completion_dataset, show_done
):
    project, created = completion_dataset

    retrieved = notes.list_notes(
        project.id,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
        show_done=show_done,
    )

    expected_ids = {created[0].id}

    if show_done:
        expected_ids.add(created[1].id)

    assert {note.id for note in retrieved} == expected_ids


def test_list_notes_when_all_notes_are_completed(notes, completion_dataset):
    project, created = completion_dataset

    for note in created:
        notes.set_done(note.id, True)

    assert notes.list_notes(project.id) == []

    retrieved = notes.list_notes(project.id, show_done=True)

    assert len(retrieved) == len(created)
    assert all(note.is_done for note in retrieved)


def test_completion_filter_reflects_completion_changes(notes, completion_dataset):
    project, created = completion_dataset

    note_id = created[0].id

    assert notes.set_done(note_id, True) is True

    assert note_id not in {note.id for note in notes.list_notes(project.id)}

    assert notes.set_done(note_id, False) is True

    assert note_id in {note.id for note in notes.list_notes(project.id)}


# Category counts with completion filtering


def test_category_counts_exclude_completed_notes_by_default(notes, completion_dataset):
    project, _ = completion_dataset

    assert notes.get_category_counts(project.id) == {
        NoteCategory.BUG: 1,
        NoteCategory.EDGE_CASE: 0,
        NoteCategory.IDEA: 1,
        NoteCategory.TASK: 0,
        NoteCategory.QUESTION: 0,
    }


def test_category_counts_include_completed_notes_when_requested(
    notes, completion_dataset
):
    project, _ = completion_dataset

    assert notes.get_category_counts(project.id, show_done=True) == {
        NoteCategory.BUG: 2,
        NoteCategory.EDGE_CASE: 0,
        NoteCategory.IDEA: 1,
        NoteCategory.TASK: 1,
        NoteCategory.QUESTION: 0,
    }


def test_category_counts_reflect_completion_changes(notes, completion_dataset):
    project, created = completion_dataset

    assert notes.set_done(created[0].id, True) is True

    counts = notes.get_category_counts(project.id)

    assert counts[NoteCategory.BUG] == 0

    assert notes.set_done(created[0].id, False) is True

    counts = notes.get_category_counts(project.id)

    assert counts[NoteCategory.BUG] == 1


# Priority counts with completion filtering


def test_priority_counts_exclude_completed_notes_by_default(notes, completion_dataset):
    project, _ = completion_dataset

    assert notes.get_priority_counts(project.id) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 1,
    }


def test_priority_counts_include_completed_notes_when_requested(
    notes, completion_dataset
):
    project, _ = completion_dataset

    assert notes.get_priority_counts(project.id, show_done=True) == {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }


@pytest.mark.parametrize(
    ("show_done", "expected_count"),
    [
        (False, 1),
        (True, 2),
    ],
)
def test_priority_counts_combine_category_and_completion_filters(
    notes, completion_dataset, show_done, expected_count
):
    project, _ = completion_dataset

    assert notes.get_priority_counts(
        project.id,
        category=NoteCategory.BUG,
        show_done=show_done,
    ) == {
        NotePriority.HIGH: expected_count,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 0,
    }


def test_priority_counts_reflect_completion_changes(notes, completion_dataset):
    project, created = completion_dataset

    assert notes.set_done(created[0].id, True) is True

    counts = notes.get_priority_counts(project.id)

    assert counts[NotePriority.HIGH] == 0

    assert notes.set_done(created[0].id, False) is True

    counts = notes.get_priority_counts(project.id)

    assert counts[NotePriority.HIGH] == 1
