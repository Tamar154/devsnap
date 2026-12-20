from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from unittest.mock import Mock, patch

import pytest

from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.project_controller import ProjectController
from devsnap.entities import Note, NoteCategory, NoteDraft, NotePriority, Project
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.storage.database import Database
from devsnap.wiring import connect_project_note_flow


@dataclass
class NoteEvents:
    notes: list[list[Note]] = field(default_factory=list)
    categories: list[dict[NoteCategory, int]] = field(default_factory=list)
    priorities: list[dict[NotePriority, int]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def clear(self) -> None:
        self.notes.clear()
        self.categories.clear()
        self.priorities.clear()
        self.errors.clear()


@dataclass
class ProjectNotes:
    project: Project
    bug: Note
    low_bug: Note
    done_bug: Note
    idea: Note
    task: Note | None = None

    @property
    def open_notes(self) -> list[Note]:
        notes = [self.bug, self.low_bug, self.idea]
        if self.task is not None:
            notes.append(self.task)
        return notes

    @property
    def all_notes(self) -> list[Note]:
        return [*self.open_notes, self.done_bug]


@pytest.fixture
def database() -> Iterator[Database]:
    db = Database(":memory:")
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def repository(database):
    return NoteRepository(database.connection)


@pytest.fixture
def projects(database):
    return ProjectRepository(database.connection)


@pytest.fixture
def session():
    return SessionState()


@pytest.fixture
def controller(repository, session):
    return NoteController(repository, session)


@pytest.fixture
def events(controller):
    recorded = NoteEvents()
    controller.notes_changed.connect(recorded.notes.append)
    controller.category_counts_changed.connect(recorded.categories.append)
    controller.priority_counts_changed.connect(recorded.priorities.append)
    controller.error_occurred.connect(recorded.errors.append)
    return recorded


@pytest.fixture
def project_controller(projects, session, controller):
    project_controller = ProjectController(projects, session)
    connect_project_note_flow(project_controller, controller)
    return project_controller


@pytest.fixture
def dataset(database, projects, repository, session):
    project = projects.create("DevSnap")
    capture = CaptureRepository(database.connection).create(project.id, "Thoughts")

    bug, low_bug, done_bug, idea, task = repository.create_many(
        capture.id,
        [
            NoteDraft("Fix login", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Fix alignment", NoteCategory.BUG, NotePriority.LOW),
            NoteDraft("Fix crash", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Add dark mode", NoteCategory.IDEA, NotePriority.HIGH),
            NoteDraft("Write tests", NoteCategory.TASK, NotePriority.MEDIUM),
        ],
    )
    assert repository.set_done(done_bug.id, True)
    session.active_project = project

    return ProjectNotes(
        project, bug, low_bug, replace(done_bug, is_done=True), idea, task
    )


@pytest.fixture
def other_project(database, projects, repository):
    project = projects.create("Other")
    capture = CaptureRepository(database.connection).create(
        project.id, "Other thoughts"
    )
    bug, low_bug, done_bug, idea = repository.create_many(
        capture.id,
        [
            NoteDraft("Fix other login", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Fix other alignment", NoteCategory.BUG, NotePriority.LOW),
            NoteDraft("Fix other crash", NoteCategory.BUG, NotePriority.HIGH),
            NoteDraft("Improve settings", NoteCategory.IDEA, NotePriority.LOW),
        ],
    )
    assert repository.set_done(done_bug.id, True)
    return ProjectNotes(project, bug, low_bug, replace(done_bug, is_done=True), idea)


@pytest.fixture
def draft():
    return NoteDraft("Fix mobile login", NoteCategory.TASK, NotePriority.MEDIUM)


def assert_view(
    events: NoteEvents,
    visible: list[Note],
    eligible: list[Note],
    category: NoteCategory | None = None,
) -> None:
    """Verify one complete UI refresh, then consume the recorded signals.

    visible: notes expected in the list after all filters.
    eligible: project notes allowed by the completion filter, before category
    or priority filtering. Category counts use all of these; priority counts
    use only those in the selected category, if any.
    """
    expected_notes = sorted(
        visible, key=lambda note: (note.created_at, note.id), reverse=True
    )
    categories = Counter(note.category for note in eligible)
    priorities = Counter(
        note.priority
        for note in eligible
        if category is None or note.category == category
    )

    assert events.notes == [expected_notes]
    assert events.categories == [
        {category: categories[category] for category in NoteCategory}
    ]
    assert events.priorities == [
        {priority: priorities[priority] for priority in NotePriority}
    ]
    assert events.errors == []
    events.clear()


# Loading and switching projects


def test_load_notes_for_active_project(controller, dataset, events):
    controller.load_notes()

    assert_view(events, dataset.open_notes, dataset.open_notes)


def test_load_notes_for_empty_project(controller, projects, session, events):
    session.active_project = projects.create("Empty")

    controller.load_notes()

    assert_view(events, [], [])


def test_no_active_project_does_not_query_repository():
    repository = Mock(spec=NoteRepository)
    controller = NoteController(repository, SessionState())
    events = NoteEvents()
    controller.notes_changed.connect(events.notes.append)
    controller.category_counts_changed.connect(events.categories.append)
    controller.priority_counts_changed.connect(events.priorities.append)
    controller.error_occurred.connect(events.errors.append)

    controller.load_notes()
    assert_view(events, [], [])

    controller.set_category(NoteCategory.BUG)
    assert_view(events, [], [])

    controller.set_priority(NotePriority.HIGH)
    assert_view(events, [], [])

    controller.set_show_done(True)
    assert_view(events, [], [])

    # No database access should occur when there is no active project.
    assert repository.method_calls == []


def test_clearing_active_project_clears_view(controller, dataset, session, events):
    controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    session.active_project = None
    controller.load_notes()

    assert_view(events, [], [])


@pytest.mark.parametrize("connected", [False, True])
def test_switching_projects_refreshes_notes_and_counts(
    controller, project_controller, dataset, other_project, session, events, connected
):
    if connected:
        session.active_project = None
        project_controller.select_project(dataset.project.id)
    else:
        session.active_project = dataset.project
        controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    if connected:
        project_controller.select_project(other_project.project.id)
    else:
        session.active_project = other_project.project
        controller.load_notes()

    assert session.active_project == other_project.project
    assert_view(events, other_project.open_notes, other_project.open_notes)


def test_deleting_active_project_clears_view(
    project_controller, dataset, events, repository, session
):
    project_controller.select_project(dataset.project.id)
    assert_view(events, dataset.open_notes, dataset.open_notes)

    project_controller.delete_project(dataset.project.id)

    assert session.active_project is None
    assert_view(events, [], [])
    assert repository.list_notes(dataset.project.id, show_done=True) == []


# Filter behavior


def test_category_filter_and_reset(controller, dataset, events):
    controller.set_category(NoteCategory.BUG)
    assert_view(
        events, [dataset.bug, dataset.low_bug], dataset.open_notes, NoteCategory.BUG
    )

    controller.set_category(None)
    assert_view(events, dataset.open_notes, dataset.open_notes)


def test_priority_filter_and_reset(controller, dataset, events):
    controller.set_priority(NotePriority.HIGH)
    assert_view(events, [dataset.bug, dataset.idea], dataset.open_notes)

    controller.set_priority(None)
    assert_view(events, dataset.open_notes, dataset.open_notes)


@pytest.mark.parametrize("clear_category", [False, True])
def test_combined_filters_and_reset(controller, dataset, events, clear_category):
    controller.set_category(NoteCategory.BUG)
    assert_view(
        events, [dataset.bug, dataset.low_bug], dataset.open_notes, NoteCategory.BUG
    )

    controller.set_priority(NotePriority.HIGH)
    assert_view(events, [dataset.bug], dataset.open_notes, NoteCategory.BUG)

    if clear_category:
        controller.set_category(None)
        assert_view(events, [dataset.bug, dataset.idea], dataset.open_notes)
    else:
        controller.set_priority(None)
        assert_view(
            events, [dataset.bug, dataset.low_bug], dataset.open_notes, NoteCategory.BUG
        )


def test_show_done_toggles_notes_and_both_counts(controller, dataset, events):
    controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    controller.set_show_done(True)
    assert_view(events, dataset.all_notes, dataset.all_notes)

    controller.set_show_done(False)
    assert_view(events, dataset.open_notes, dataset.open_notes)


@pytest.mark.parametrize("completion_first", [False, True])
def test_completion_filter_combines_with_other_filters(
    controller, dataset, events, completion_first
):
    if completion_first:
        controller.set_show_done(True)
        assert_view(events, dataset.all_notes, dataset.all_notes)

    controller.set_category(NoteCategory.BUG)
    eligible = dataset.all_notes if completion_first else dataset.open_notes
    visible = [dataset.bug, dataset.low_bug]
    if completion_first:
        visible.append(dataset.done_bug)
    assert_view(events, visible, eligible, NoteCategory.BUG)

    controller.set_priority(NotePriority.HIGH)
    visible = [dataset.bug, dataset.done_bug] if completion_first else [dataset.bug]
    assert_view(events, visible, eligible, NoteCategory.BUG)

    if not completion_first:
        controller.set_show_done(True)
        assert_view(
            events, [dataset.bug, dataset.done_bug], dataset.all_notes, NoteCategory.BUG
        )

    controller.set_show_done(False)
    assert_view(events, [dataset.bug], dataset.open_notes, NoteCategory.BUG)


@pytest.mark.parametrize("show_done", [False, True])
@pytest.mark.parametrize(
    ("category", "priority", "visible_names"),
    [
        (None, None, ("bug", "low_bug", "idea", "done_bug")),
        (NoteCategory.BUG, None, ("bug", "low_bug", "done_bug")),
        (None, NotePriority.HIGH, ("bug", "done_bug")),
        (NoteCategory.BUG, NotePriority.HIGH, ("bug", "done_bug")),
        (NoteCategory.IDEA, NotePriority.LOW, ("idea",)),
    ],
)
def test_filters_survive_project_switch(
    controller,
    project_controller,
    dataset,
    other_project,
    events,
    show_done,
    category,
    priority,
    visible_names,
):
    controller.set_category(category)
    controller.set_priority(priority)
    controller.set_show_done(show_done)
    events.clear()

    project_controller.select_project(other_project.project.id)

    visible = [
        getattr(other_project, name)
        for name in visible_names
        if show_done or name != "done_bug"
    ]
    eligible = other_project.all_notes if show_done else other_project.open_notes
    assert_view(events, visible, eligible, category)


# Note management


def test_update_note_refreshes_notes_and_counts(
    controller, repository, dataset, draft, events
):
    controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    controller.update_note(dataset.bug.id, draft)

    updated = replace(
        dataset.bug,
        content=draft.content,
        category=draft.category,
        priority=draft.priority,
    )
    expected = [
        updated,
        *[note for note in dataset.open_notes if note.id != dataset.bug.id],
    ]
    assert_view(events, expected, expected)
    assert set(repository.list_notes(dataset.project.id)) == set(expected)


def test_edit_can_move_note_out_of_selected_filter(controller, dataset, draft, events):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)
    events.clear()

    controller.update_note(dataset.bug.id, draft)

    updated = replace(
        dataset.bug,
        content=draft.content,
        category=draft.category,
        priority=draft.priority,
    )
    eligible = [
        updated,
        *[note for note in dataset.open_notes if note.id != dataset.bug.id],
    ]
    assert_view(events, [], eligible, NoteCategory.BUG)


@pytest.mark.parametrize("show_done", [False, True])
def test_completion_and_reopening_refresh_view(
    controller, repository, dataset, events, show_done
):
    controller.set_show_done(show_done)
    events.clear()

    controller.set_note_done(dataset.bug.id, True)

    completed = replace(dataset.bug, is_done=True)
    expected = [note for note in dataset.open_notes if note.id != dataset.bug.id]
    if show_done:
        expected += [completed, dataset.done_bug]
    assert_view(events, expected, expected)
    assert completed in repository.list_notes(dataset.project.id, show_done=True)

    controller.set_note_done(dataset.bug.id, False)

    expected = dataset.all_notes if show_done else dataset.open_notes
    assert_view(events, expected, expected)
    assert dataset.bug in repository.list_notes(dataset.project.id, show_done=True)


def test_delete_note_refreshes_notes_and_counts(
    controller, repository, dataset, events
):
    controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    controller.delete_note(dataset.bug.id)

    expected = [note for note in dataset.open_notes if note.id != dataset.bug.id]
    assert_view(events, expected, expected)
    assert {
        note.id for note in repository.list_notes(dataset.project.id, show_done=True)
    } == {note.id for note in [*expected, dataset.done_bug]}


@pytest.mark.parametrize(
    ("category", "priority", "visible_ids"),
    [
        (NoteCategory.BUG, None, ("low_bug",)),
        (None, NotePriority.HIGH, ("idea",)),
        (NoteCategory.BUG, NotePriority.HIGH, ()),
    ],
)
def test_filters_survive_deletion(
    controller, dataset, events, category, priority, visible_ids
):
    controller.set_category(category)
    controller.set_priority(priority)
    events.clear()

    controller.delete_note(dataset.bug.id)

    visible = [getattr(dataset, name) for name in visible_ids]
    eligible = [note for note in dataset.open_notes if note.id != dataset.bug.id]
    assert_view(events, visible, eligible, category)


def test_delete_last_note_clears_view(
    controller, repository, database, projects, session, events
):
    project = projects.create("Single note")
    session.active_project = project
    capture = CaptureRepository(database.connection).create(project.id, "A thought")
    note = repository.create_many(
        capture.id, [NoteDraft("Fix login", NoteCategory.BUG, NotePriority.HIGH)]
    )[0]
    controller.load_notes()
    assert_view(events, [note], [note])

    controller.delete_note(note.id)

    assert_view(events, [], [])
    assert repository.list_notes(project.id, show_done=True) == []


# Error handling


@pytest.mark.parametrize("operation", ["update", "set_done", "delete"])
def test_nonexistent_note_reports_error(controller, dataset, events, draft, operation):
    if operation == "update":
        controller.update_note(999, draft)
    elif operation == "set_done":
        controller.set_note_done(999, True)
    else:
        controller.delete_note(999)

    assert events.errors == ["Note doesn't exist"]
    assert events.notes == []
    assert events.categories == []
    assert events.priorities == []


@pytest.mark.parametrize("operation", ["update", "set_done", "delete"])
def test_storage_error_does_not_refresh_and_controller_recovers(
    controller, repository, dataset, events, draft, operation
):
    controller.load_notes()
    assert_view(events, dataset.open_notes, dataset.open_notes)

    # Simulate failure at the repository boundary, not a particular SQL query.
    with patch.object(
        repository, operation, side_effect=NoteStorageError("Save failed.")
    ):
        if operation == "update":
            controller.update_note(dataset.bug.id, draft)
        elif operation == "set_done":
            controller.set_note_done(dataset.bug.id, True)
        else:
            controller.delete_note(dataset.bug.id)

    assert events.errors == ["Save failed."]
    assert events.notes == []
    assert events.categories == []
    assert events.priorities == []
    assert set(repository.list_notes(dataset.project.id, show_done=True)) == set(
        dataset.all_notes
    )
    events.clear()

    # Retry the same action against the working repository.
    remaining = [note for note in dataset.open_notes if note.id != dataset.bug.id]
    if operation == "update":
        controller.update_note(dataset.bug.id, draft)
        remaining.append(
            replace(
                dataset.bug,
                content=draft.content,
                category=draft.category,
                priority=draft.priority,
            )
        )
    elif operation == "set_done":
        controller.set_note_done(dataset.bug.id, True)
    else:
        controller.delete_note(dataset.bug.id)

    assert_view(events, remaining, remaining)
