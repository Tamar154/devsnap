import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from devsnap.entities import Capture, NoteCategory, NotePriority, NoteDraft, Project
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


@pytest.fixture
def project(projects: ProjectRepository) -> Project:
    return projects.create("DevSnap")


@pytest.fixture
def capture(project: Project, captures: CaptureRepository) -> Capture:
    return captures.create(project.id, "A thought")


# Creation tests


def test_create_and_retrieve_note(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    extracted = NoteDraft(
        "Handle expired sessions.", NoteCategory.EDGE_CASE, NotePriority.HIGH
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    extracted = [
        NoteDraft("Fix login", NoteCategory.BUG, NotePriority.HIGH),
        NoteDraft("Add dark mode", NoteCategory.IDEA, NotePriority.LOW),
        NoteDraft("Write repository tests", NoteCategory.TASK, NotePriority.MEDIUM),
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    assert notes.create_many(capture.id, []) == []
    assert notes.list_notes(project.id) == []


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_create_many_rejects_blank_content(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
    content: str,
) -> None:
    extracted = NoteDraft(content, NoteCategory.IDEA, NotePriority.LOW)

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
    extracted = NoteDraft("Orphan note", NoteCategory.IDEA, NotePriority.LOW)

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(123, [extracted])

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction

    project = projects.create("DevSnap")
    capture = captures.create(project.id, "Valid thought")

    created = notes.create_many(
        capture.id, [NoteDraft("Valid note", NoteCategory.TASK, NotePriority.MEDIUM)]
    )

    assert notes.list_notes(project.id) == created


def test_create_many_rolls_back_on_partial_failure(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    existing = notes.create_many(
        capture.id,
        [NoteDraft("Previously saved note", NoteCategory.IDEA, NotePriority.LOW)],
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
        NoteDraft("First note", NoteCategory.BUG, NotePriority.HIGH),
        NoteDraft("Fail this note", NoteCategory.TASK, NotePriority.MEDIUM),
        NoteDraft("Third note", NoteCategory.IDEA, NotePriority.LOW),
    ]

    with pytest.raises(NoteStorageError) as caught:
        notes.create_many(capture.id, extracted)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [existing]


def test_create_many_recovers_after_failure(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    valid = NoteDraft("Valid note", NoteCategory.TASK, NotePriority.MEDIUM)

    invalid = NoteDraft("   ", NoteCategory.BUG, NotePriority.HIGH)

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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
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
        first_capture.id, [NoteDraft("First note", NoteCategory.IDEA, NotePriority.LOW)]
    )[0]

    second_note = notes.create_many(
        second_capture.id,
        [NoteDraft("Second note", NoteCategory.TASK, NotePriority.HIGH)],
    )[0]

    third_note = notes.create_many(
        third_capture.id,
        [NoteDraft("Third note", NoteCategory.BUG, NotePriority.MEDIUM)],
    )[0]

    assert set(notes.list_notes(first_project.id)) == {
        first_note,
        third_note,
    }
    assert notes.list_notes(second_project.id) == [second_note]


def test_list_orders_by_timestamp_newest_first(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    older_time = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    newer_time = older_time + timedelta(minutes=1)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = newer_time

        newer = notes.create_many(
            capture.id, [NoteDraft("Newer note", NoteCategory.TASK, NotePriority.HIGH)]
        )[0]

        clock.now.return_value = older_time

        older = notes.create_many(
            capture.id, [NoteDraft("Older note", NoteCategory.IDEA, NotePriority.LOW)]
        )[0]

    assert notes.list_notes(project.id) == [newer, older]


def test_list_uses_id_to_break_timestamp_ties(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with patch("devsnap.repositories.note_repository.datetime") as clock:
        clock.now.return_value = timestamp

        first, second = notes.create_many(
            capture.id,
            [
                NoteDraft("First note", NoteCategory.IDEA, NotePriority.LOW),
                NoteDraft("Second note", NoteCategory.TASK, NotePriority.HIGH),
            ],
        )

    assert notes.list_notes(project.id) == [second, first]


# Update tests


def test_update_note(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Original content", NoteCategory.IDEA, NotePriority.LOW)]
    )[0]

    draft = NoteDraft("Updated content", NoteCategory.BUG, NotePriority.HIGH)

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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Original task", NoteCategory.TASK, NotePriority.LOW)]
    )[0]

    assert notes.set_done(original.id, True) is True

    draft = NoteDraft("Updated task", NoteCategory.TASK, NotePriority.HIGH)

    assert notes.update(original.id, draft) is True

    updated = notes.list_notes(project.id, show_done=True)[0]

    assert updated.content == draft.content
    assert updated.is_done is True


def test_update_only_changes_requested_note(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    first, second = notes.create_many(
        capture.id,
        [
            NoteDraft("First note", NoteCategory.IDEA, NotePriority.LOW),
            NoteDraft("Second note", NoteCategory.TASK, NotePriority.MEDIUM),
        ],
    )

    draft = NoteDraft("Updated first note", NoteCategory.BUG, NotePriority.HIGH)

    assert notes.update(first.id, draft) is True

    retrieved = {note.id: note for note in notes.list_notes(project.id)}

    assert len(retrieved) == 2
    assert retrieved[first.id].content == draft.content
    assert retrieved[second.id] == second


def test_update_returns_false_for_unknown_note(
    database: Database,
    notes: NoteRepository,
) -> None:
    draft = NoteDraft("Updated content", NoteCategory.TASK, NotePriority.HIGH)

    assert notes.update(123, draft) is False
    assert not database.connection.in_transaction


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_update_rejects_blank_content(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
    content: str,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Valid content", NoteCategory.IDEA, NotePriority.LOW)]
    )[0]

    invalid = NoteDraft(content, NoteCategory.BUG, NotePriority.HIGH)

    with pytest.raises(NoteStorageError) as caught:
        notes.update(original.id, invalid)

    assert isinstance(caught.value.__cause__, ValueError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]


def test_update_rolls_back_on_database_failure(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Original content", NoteCategory.IDEA, NotePriority.LOW)]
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

    rejected = NoteDraft("Reject this update", NoteCategory.BUG, NotePriority.HIGH)

    with pytest.raises(NoteStorageError) as caught:
        notes.update(original.id, rejected)

    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert not database.connection.in_transaction
    assert notes.list_notes(project.id) == [original]

    valid = NoteDraft("Successful update", NoteCategory.TASK, NotePriority.MEDIUM)

    assert notes.update(original.id, valid) is True

    updated = notes.list_notes(project.id)[0]
    assert updated.content == valid.content


# Completion tests


def test_set_done_marks_note_as_completed(
    database: Database,
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Write tests", NoteCategory.TASK, NotePriority.HIGH)]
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Write tests", NoteCategory.TASK, NotePriority.HIGH)]
    )[0]

    assert notes.set_done(original.id, True) is True
    assert notes.list_notes(project.id, show_done=True)[0].is_done is True

    assert notes.set_done(original.id, False) is True
    assert notes.list_notes(project.id) == [original]


def test_set_done_is_idempotent(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Write tests", NoteCategory.TASK, NotePriority.HIGH)]
    )[0]

    assert notes.set_done(original.id, True) is True
    completed = notes.list_notes(project.id, show_done=True)[0]

    assert notes.set_done(original.id, True) is True
    assert notes.list_notes(project.id, show_done=True) == [completed]

    assert notes.set_done(original.id, False) is True
    assert notes.set_done(original.id, False) is True
    assert notes.list_notes(project.id) == [original]


def test_set_done_only_changes_requested_note(
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    first, second = notes.create_many(
        capture.id,
        [
            NoteDraft("First task", NoteCategory.TASK, NotePriority.HIGH),
            NoteDraft("Second task", NoteCategory.TASK, NotePriority.LOW),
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Write tests", NoteCategory.TASK, NotePriority.HIGH)]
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    deleted, kept = notes.create_many(
        capture.id,
        [
            NoteDraft("Delete this note", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Keep this note", NoteCategory.IDEA, NotePriority.LOW),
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
    project: Project,
    capture: Capture,
    notes: NoteRepository,
) -> None:
    original = notes.create_many(
        capture.id, [NoteDraft("Keep this note", NoteCategory.IDEA, NotePriority.LOW)]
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
        [NoteDraft("Delete this note", NoteCategory.BUG, NotePriority.HIGH)],
    )[0]

    kept_note = notes.create_many(
        kept_capture.id,
        [NoteDraft("Keep this note", NoteCategory.IDEA, NotePriority.LOW)],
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
                    "Remember this note", NoteCategory.QUESTION, NotePriority.MEDIUM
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


# Filtering and counts
#
# Each test gets a fresh database. The six rows span category, priority,
# completion status and multiple captures. A second project has a matching note
# to catch missing project restrictions. QUESTION deliberately has no notes.


@pytest.fixture
def filter_dataset(project, capture, projects, captures, notes):
    first = notes.create_many(
        capture.id,
        [
            NoteDraft("Open high bug", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Done high bug", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Open low bug", NoteCategory.BUG, NotePriority.LOW),
        ],
    )
    another_capture = captures.create(project.id, "More thoughts")
    second = notes.create_many(
        another_capture.id,
        [
            NoteDraft("Open low idea", NoteCategory.IDEA, NotePriority.LOW),
            NoteDraft(
                "Open medium edge case", NoteCategory.EDGE_CASE, NotePriority.MEDIUM
            ),
            NoteDraft("Done medium task", NoteCategory.TASK, NotePriority.MEDIUM),
        ],
    )

    assert notes.set_done(first[1].id, True)
    assert notes.set_done(second[2].id, True)

    other = projects.create("Other project")
    other_capture = captures.create(other.id, "Other thoughts")
    other_note = notes.create_many(
        other_capture.id,
        [NoteDraft("Other high bug", NoteCategory.BUG, NotePriority.HIGH)],
    )[0]

    # Expected state comes from the inserted notes and explicitly requested
    # status changes, not from the listing query being tested.
    expected = [
        first[0],
        replace(first[1], is_done=True),
        first[2],
        second[0],
        second[1],
        replace(second[2], is_done=True),
    ]
    return expected, other, other_note


@pytest.mark.parametrize("category", [None, *NoteCategory])
@pytest.mark.parametrize("priority", [None, *NotePriority])
@pytest.mark.parametrize("show_done", [False, True])
def test_list_notes_filter_combinations(
    notes, project, filter_dataset, category, priority, show_done
):
    expected, other, other_note = filter_dataset

    # An independent, in-memory reference result for the SQL query.
    matching = [
        note
        for note in expected
        if (category is None or note.category == category)
        and (priority is None or note.priority == priority)
        and (show_done or not note.is_done)
    ]
    matching.sort(key=lambda note: (note.created_at, note.id), reverse=True)

    assert notes.list_notes(project.id, category, priority, show_done) == matching

    other_matches = (category is None or category == other_note.category) and (
        priority is None or priority == other_note.priority
    )
    assert notes.list_notes(other.id, category, priority, show_done) == (
        [other_note] if other_matches else []
    )


def test_list_notes_hides_completed_by_default(notes, project, filter_dataset):
    expected, _, _ = filter_dataset

    assert set(notes.list_notes(project.id)) == {
        note for note in expected if not note.is_done
    }


def test_all_notes_completed(notes, project, filter_dataset):
    expected, _, _ = filter_dataset

    for note in expected:
        assert notes.set_done(note.id, True)

    assert notes.list_notes(project.id) == []
    assert set(notes.list_notes(project.id, show_done=True)) == {
        replace(note, is_done=True) for note in expected
    }
    assert notes.get_category_counts(project.id) == {
        category: 0 for category in NoteCategory
    }
    assert notes.get_priority_counts(project.id) == {
        priority: 0 for priority in NotePriority
    }


@pytest.mark.parametrize("show_done", [False, True])
def test_category_counts(notes, project, filter_dataset, show_done):
    _, other, _ = filter_dataset
    counts = notes.get_category_counts(project.id, show_done=show_done)

    assert counts == {
        NoteCategory.BUG: 3 if show_done else 2,
        NoteCategory.IDEA: 1,
        NoteCategory.EDGE_CASE: 1,
        NoteCategory.TASK: 1 if show_done else 0,
        NoteCategory.QUESTION: 0,
    }
    assert sum(counts.values()) == (6 if show_done else 4)
    assert all(isinstance(key, NoteCategory) for key in counts)
    assert all(type(value) is int for value in counts.values())
    assert notes.get_category_counts(other.id, show_done=show_done) == {
        category: int(category is NoteCategory.BUG) for category in NoteCategory
    }


@pytest.mark.parametrize(
    ("category", "open_counts", "all_counts"),
    [
        (None, (1, 1, 2), (2, 2, 2)),
        (NoteCategory.BUG, (1, 0, 1), (2, 0, 1)),
        (NoteCategory.IDEA, (0, 0, 1), (0, 0, 1)),
        (NoteCategory.EDGE_CASE, (0, 1, 0), (0, 1, 0)),
        (NoteCategory.TASK, (0, 0, 0), (0, 1, 0)),
        (NoteCategory.QUESTION, (0, 0, 0), (0, 0, 0)),
    ],
)
@pytest.mark.parametrize("show_done", [False, True])
def test_priority_counts(
    notes, project, filter_dataset, category, open_counts, all_counts, show_done
):
    _, other, _ = filter_dataset
    priorities = (NotePriority.HIGH, NotePriority.MEDIUM, NotePriority.LOW)

    counts = notes.get_priority_counts(project.id, category, show_done)

    expected = all_counts if show_done else open_counts
    assert counts == dict(zip(priorities, expected))
    assert all(isinstance(key, NotePriority) for key in counts)
    assert all(type(value) is int for value in counts.values())

    assert notes.get_priority_counts(other.id, category, show_done) == {
        NotePriority.HIGH: int(category is None or category is NoteCategory.BUG),
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 0,
    }


@pytest.mark.parametrize("unknown_project", [False, True])
@pytest.mark.parametrize("show_done", [False, True])
def test_counts_for_empty_or_unknown_project(
    notes, projects, unknown_project, show_done
):
    project_id = 123 if unknown_project else projects.create("Empty").id

    assert notes.list_notes(project_id, show_done=show_done) == []
    assert notes.get_category_counts(project_id, show_done=show_done) == {
        category: 0 for category in NoteCategory
    }
    assert notes.get_priority_counts(project_id, show_done=show_done) == {
        priority: 0 for priority in NotePriority
    }
    assert notes.get_priority_counts(
        project_id, category=NoteCategory.BUG, show_done=show_done
    ) == {priority: 0 for priority in NotePriority}


def test_counts_reflect_category_change(notes, project, filter_dataset):
    expected, _, _ = filter_dataset
    note = expected[0]

    assert notes.update(
        note.id, NoteDraft(note.content, NoteCategory.TASK, note.priority)
    )

    assert notes.get_category_counts(project.id) == {
        NoteCategory.BUG: 1,
        NoteCategory.IDEA: 1,
        NoteCategory.EDGE_CASE: 1,
        NoteCategory.TASK: 1,
        NoteCategory.QUESTION: 0,
    }
    assert notes.get_priority_counts(project.id, NoteCategory.BUG) == {
        NotePriority.HIGH: 0,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 1,
    }
    assert notes.get_priority_counts(project.id, NoteCategory.TASK) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 0,
    }


def test_counts_reflect_priority_change(notes, project, filter_dataset):
    expected, _, _ = filter_dataset
    note = expected[0]

    assert notes.update(
        note.id, NoteDraft(note.content, note.category, NotePriority.LOW)
    )

    assert notes.get_priority_counts(project.id, NoteCategory.BUG) == {
        NotePriority.HIGH: 0,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 2,
    }
    assert notes.get_category_counts(project.id)[NoteCategory.BUG] == 2


def test_counts_reflect_deletion(notes, project, filter_dataset):
    expected, _, _ = filter_dataset

    assert notes.delete(expected[0].id)
    assert notes.get_category_counts(project.id) == {
        NoteCategory.BUG: 1,
        NoteCategory.IDEA: 1,
        NoteCategory.EDGE_CASE: 1,
        NoteCategory.TASK: 0,
        NoteCategory.QUESTION: 0,
    }
    assert notes.get_priority_counts(project.id) == {
        NotePriority.HIGH: 0,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 2,
    }


def test_counts_after_deleting_last_note(notes, project, capture):
    note = notes.create_many(
        capture.id, [NoteDraft("Fix login", NoteCategory.BUG, NotePriority.HIGH)]
    )[0]

    assert notes.delete(note.id)
    assert notes.get_category_counts(project.id) == {
        category: 0 for category in NoteCategory
    }
    assert notes.get_priority_counts(project.id) == {
        priority: 0 for priority in NotePriority
    }


def test_list_and_counts_reflect_completion_changes(notes, project, capture):
    note = notes.create_many(
        capture.id, [NoteDraft("Fix login", NoteCategory.BUG, NotePriority.HIGH)]
    )[0]

    for is_done in (True, False):
        assert notes.set_done(note.id, is_done)

        assert notes.list_notes(project.id) == ([] if is_done else [note])
        assert notes.list_notes(project.id, show_done=True) == [
            replace(note, is_done=is_done)
        ]
        assert notes.get_category_counts(project.id)[NoteCategory.BUG] == int(
            not is_done
        )
        assert notes.get_priority_counts(project.id)[NotePriority.HIGH] == int(
            not is_done
        )
        assert (
            notes.get_category_counts(project.id, show_done=True)[NoteCategory.BUG] == 1
        )
        assert (
            notes.get_priority_counts(project.id, show_done=True)[NotePriority.HIGH]
            == 1
        )


def test_default_counts_exclude_completed_notes(notes, project, filter_dataset):
    assert notes.get_category_counts(project.id) == {
        NoteCategory.BUG: 2,
        NoteCategory.IDEA: 1,
        NoteCategory.EDGE_CASE: 1,
        NoteCategory.TASK: 0,
        NoteCategory.QUESTION: 0,
    }
    assert notes.get_priority_counts(project.id) == {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 2,
    }
