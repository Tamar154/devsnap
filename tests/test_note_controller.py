import pytest

from datetime import datetime, timezone
from unittest.mock import Mock, call
from dataclasses import replace

from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.project_controller import ProjectController
from devsnap.entities import Note, NoteCategory, NotePriority, Project, NoteDraft
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.wiring import connect_project_note_flow


@pytest.fixture
def repository():
    repository = Mock(spec=NoteRepository)

    repository.get_note_counts.return_value = {category: 0 for category in NoteCategory}

    return repository


@pytest.fixture
def session():
    return SessionState()


@pytest.fixture
def controller(repository, session):
    return NoteController(repository, session)


@pytest.fixture
def notes():
    return [
        Note(
            id=1,
            capture_id=1,
            content="Fix login validation",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
            is_done=False,
            created_at=datetime.now(timezone.utc),
        ),
        Note(
            id=2,
            capture_id=2,
            content="Add dark mode",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
            is_done=False,
            created_at=datetime.now(timezone.utc),
        ),
    ]


def test_load_notes_for_active_project(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")
    repository.list_notes.return_value = notes

    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_notes.assert_called_once_with(1, None)
    changed.assert_called_once_with(notes)


def test_load_notes_without_active_project(controller, repository):
    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_notes.assert_not_called()
    changed.assert_called_once_with([])


def test_load_notes_for_empty_project(controller, repository, session):
    session.active_project = Project(id=1, name="Empty project")
    repository.list_notes.return_value = []

    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_notes.assert_called_once_with(1, None)
    changed.assert_called_once_with([])


def test_load_notes_after_switching_projects(controller, repository, session, notes):
    first_project = Project(id=1, name="First project")
    second_project = Project(id=2, name="Second project")

    repository.list_notes.side_effect = [
        [notes[0]],
        [notes[1]],
    ]

    emitted = []
    controller.notes_changed.connect(emitted.append)

    session.active_project = first_project
    controller.load_notes()

    session.active_project = second_project
    controller.load_notes()

    assert emitted == [
        [notes[0]],
        [notes[1]],
    ]

    assert repository.list_notes.call_args_list == [
        call(1, None),
        call(2, None),
    ]


def test_clearing_active_project_clears_notes(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")
    repository.list_notes.return_value = notes

    emitted = []
    controller.notes_changed.connect(emitted.append)

    controller.load_notes()

    session.active_project = None
    controller.load_notes()

    assert emitted == [notes, []]
    repository.list_notes.assert_called_once_with(1, None)


def test_selecting_project_triggers_note_loading(
    controller, repository, session, notes
):
    project_repository = Mock(spec=ProjectRepository)

    project_controller = ProjectController(project_repository, session)

    connect_project_note_flow(
        projects=project_controller,
        note_controller=controller,
    )

    project = Project(id=1, name="DevSnap")

    project_repository.get.return_value = project
    repository.list_notes.return_value = notes

    changed = Mock()
    controller.notes_changed.connect(changed)

    project_controller.select_project(1)

    assert session.active_project == project
    project_repository.get.assert_called_once_with(1)
    repository.list_notes.assert_called_once_with(1, None)
    changed.assert_called_once_with(notes)


def test_switching_projects_through_connected_controllers(
    controller, repository, session, notes
):
    project_repository = Mock(spec=ProjectRepository)

    project_controller = ProjectController(project_repository, session)

    connect_project_note_flow(
        projects=project_controller,
        note_controller=controller,
    )

    first_project = Project(id=1, name="First project")
    second_project = Project(id=2, name="Second project")

    project_repository.get.side_effect = [
        first_project,
        second_project,
    ]

    repository.list_notes.side_effect = [
        [notes[0]],
        [notes[1]],
    ]

    emitted = []
    controller.notes_changed.connect(emitted.append)

    project_controller.select_project(1)
    project_controller.select_project(2)

    assert session.active_project == second_project

    assert repository.list_notes.call_args_list == [
        call(1, None),
        call(2, None),
    ]

    assert emitted == [
        [notes[0]],
        [notes[1]],
    ]


def test_deleting_active_project_clears_notes(controller, repository, session, notes):
    project_repository = Mock(spec=ProjectRepository)

    project_controller = ProjectController(project_repository, session)

    connect_project_note_flow(
        projects=project_controller,
        note_controller=controller,
    )

    project = Project(id=1, name="DevSnap")

    project_repository.get.return_value = project
    project_repository.delete.return_value = True
    project_repository.list_all.return_value = []

    repository.list_notes.return_value = notes

    emitted = []
    controller.notes_changed.connect(emitted.append)

    project_controller.select_project(1)
    project_controller.delete_project(1)

    assert session.active_project is None
    assert emitted == [notes, []]

    project_repository.delete.assert_called_once_with(1)
    repository.list_notes.assert_called_once_with(1, None)


@pytest.fixture
def draft() -> NoteDraft:
    return NoteDraft(
        content="Fix mobile login validation",
        category=NoteCategory.TASK,
        priority=NotePriority.MEDIUM,
    )


# Updating notes


def test_update_note_refreshes_notes(controller, repository, session, notes, draft):
    session.active_project = Project(id=1, name="DevSnap")

    updated_note = replace(
        notes[0],
        content=draft.content,
        category=draft.category,
        priority=draft.priority,
    )

    repository.update.return_value = True
    repository.list_notes.return_value = [updated_note, notes[1]]

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.update_note(notes[0].id, draft)

    repository.update.assert_called_once_with(notes[0].id, draft)
    repository.list_notes.assert_called_once_with(1, None)

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_not_called()


def test_update_nonexistent_note(controller, repository, session, draft):
    session.active_project = Project(id=1, name="DevSnap")
    repository.update.return_value = False

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.update_note(123, draft)

    repository.update.assert_called_once_with(123, draft)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_update_note_storage_failure(controller, repository, session, draft):
    session.active_project = Project(id=1, name="DevSnap")

    repository.update.side_effect = NoteStorageError("Could not update note.")

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.update_note(1, draft)

    repository.update.assert_called_once_with(1, draft)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not update note.")


# Note completion


@pytest.mark.parametrize("is_done", [True, False])
def test_set_note_done_refreshes_notes(controller, repository, session, notes, is_done):
    session.active_project = Project(id=1, name="DevSnap")

    updated_note = replace(notes[0], is_done=is_done)

    repository.set_done.return_value = True
    repository.list_notes.return_value = [updated_note, notes[1]]

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.set_note_done(notes[0].id, is_done)

    repository.set_done.assert_called_once_with(notes[0].id, is_done)
    repository.list_notes.assert_called_once_with(1, None)

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_not_called()


def test_set_done_nonexistent_note(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")
    repository.set_done.return_value = False

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.set_note_done(123, True)

    repository.set_done.assert_called_once_with(123, True)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_set_note_done_storage_failure(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")

    repository.set_done.side_effect = NoteStorageError(
        "Could not mark note's completion flag"
    )

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.set_note_done(1, True)

    repository.set_done.assert_called_once_with(1, True)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not mark note's completion flag")


# Deleting notes


def test_delete_note_refreshes_notes(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")

    repository.delete.return_value = True
    repository.list_notes.return_value = [notes[1]]

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.delete_note(notes[0].id)

    repository.delete.assert_called_once_with(notes[0].id)
    repository.list_notes.assert_called_once_with(1, None)

    changed.assert_called_once_with([notes[1]])
    errors.assert_not_called()


def test_delete_last_note_clears_notes(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")

    repository.delete.return_value = True
    repository.list_notes.return_value = []

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.delete_note(1)

    repository.delete.assert_called_once_with(1)
    repository.list_notes.assert_called_once_with(1, None)

    changed.assert_called_once_with([])
    errors.assert_not_called()


def test_delete_nonexistent_note(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")
    repository.delete.return_value = False

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.delete_note(123)

    repository.delete.assert_called_once_with(123)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_delete_note_storage_failure(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")

    repository.delete.side_effect = NoteStorageError("Could not delete note.")

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.delete_note(1)

    repository.delete.assert_called_once_with(1)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not delete note.")


# Recovery after failure


def test_controller_recovers_after_storage_failure(
    controller, repository, session, notes, draft
):
    session.active_project = Project(id=1, name="DevSnap")

    repository.update.side_effect = NoteStorageError("Update failed.")

    changed = Mock()
    errors = Mock()

    controller.notes_changed.connect(changed)
    controller.error_occurred.connect(errors)

    controller.update_note(notes[0].id, draft)

    errors.assert_called_once_with("Update failed.")
    changed.assert_not_called()
    repository.list_notes.assert_not_called()

    repository.update.side_effect = None
    repository.update.return_value = True

    updated_note = replace(
        notes[0],
        content=draft.content,
        category=draft.category,
        priority=draft.priority,
    )

    repository.list_notes.return_value = [updated_note, notes[1]]

    controller.update_note(notes[0].id, draft)

    assert repository.update.call_count == 2
    repository.list_notes.assert_called_once_with(1, None)

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_called_once_with("Update failed.")


# Category filtering


def test_set_category_reloads_filtered_notes(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")
    repository.list_notes.return_value = [notes[0]]

    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.set_category(NoteCategory.BUG)

    repository.list_notes.assert_called_once_with(1, NoteCategory.BUG)

    changed.assert_called_once_with([notes[0]])


def test_clearing_category_filter_reloads_all_notes(
    controller, repository, session, notes
):
    session.active_project = Project(id=1, name="DevSnap")

    repository.list_notes.side_effect = [
        [notes[0]],
        notes,
    ]

    emitted = []
    controller.notes_changed.connect(emitted.append)

    controller.set_category(NoteCategory.BUG)
    controller.set_category(None)

    assert repository.list_notes.call_args_list == [
        call(1, NoteCategory.BUG),
        call(1, None),
    ]

    assert emitted == [[notes[0]], notes]


def test_category_filter_is_preserved_after_project_switch(
    controller, repository, session
):
    session.active_project = Project(id=1, name="First")
    repository.list_notes.return_value = []

    controller.set_category(NoteCategory.BUG)

    session.active_project = Project(id=2, name="Second")
    controller.load_notes()

    assert repository.list_notes.call_args_list == [
        call(1, NoteCategory.BUG),
        call(2, NoteCategory.BUG),
    ]


def test_category_filter_is_preserved_after_deletion(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")

    repository.list_notes.return_value = []
    repository.delete.return_value = True

    controller.set_category(NoteCategory.BUG)
    controller.delete_note(1)

    assert repository.list_notes.call_args_list == [
        call(1, NoteCategory.BUG),
        call(1, NoteCategory.BUG),
    ]


# Category counts


def test_load_notes_emits_category_counts(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")

    counts = {category: 0 for category in NoteCategory}
    counts[NoteCategory.BUG] = 1
    counts[NoteCategory.IDEA] = 1

    repository.list_notes.return_value = notes
    repository.get_note_counts.return_value = counts

    changed = Mock()
    controller.note_counts_changed.connect(changed)

    controller.load_notes()

    repository.get_note_counts.assert_called_once_with(1)
    changed.assert_called_once_with(counts)


def test_no_active_project_emits_zero_counts(controller, repository):
    changed = Mock()
    controller.note_counts_changed.connect(changed)

    controller.load_notes()

    repository.get_note_counts.assert_not_called()

    changed.assert_called_once_with({category: 0 for category in NoteCategory})


def test_category_filter_does_not_affect_counts(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")

    counts = {category: 0 for category in NoteCategory}
    counts[NoteCategory.BUG] = 1
    counts[NoteCategory.IDEA] = 1

    repository.list_notes.side_effect = [
        notes,
        [notes[0]],
    ]

    repository.get_note_counts.return_value = counts

    emitted = []
    controller.note_counts_changed.connect(emitted.append)

    controller.load_notes()
    controller.set_category(NoteCategory.BUG)

    assert repository.get_note_counts.call_args_list == [
        call(1),
        call(1),
    ]

    assert emitted == [counts, counts]


def test_counts_refresh_after_switching_projects(controller, repository, session):
    first_counts = {category: 0 for category in NoteCategory}
    first_counts[NoteCategory.BUG] = 2

    second_counts = {category: 0 for category in NoteCategory}
    second_counts[NoteCategory.IDEA] = 3

    repository.list_notes.return_value = []
    repository.get_note_counts.side_effect = [
        first_counts,
        second_counts,
    ]

    emitted = []
    controller.note_counts_changed.connect(emitted.append)

    session.active_project = Project(id=1, name="First")
    controller.load_notes()

    session.active_project = Project(id=2, name="Second")
    controller.load_notes()

    assert repository.get_note_counts.call_args_list == [
        call(1),
        call(2),
    ]

    assert emitted == [first_counts, second_counts]


def test_counts_refresh_after_deleting_note(controller, repository, session):
    session.active_project = Project(id=1, name="DevSnap")

    before = {category: 0 for category in NoteCategory}
    before[NoteCategory.BUG] = 1

    after = {category: 0 for category in NoteCategory}

    repository.list_notes.return_value = []
    repository.get_note_counts.side_effect = [before, after]
    repository.delete.return_value = True

    emitted = []
    controller.note_counts_changed.connect(emitted.append)

    controller.load_notes()
    controller.delete_note(1)

    assert emitted == [before, after]


def test_counts_refresh_after_updating_note(controller, repository, session, draft):
    session.active_project = Project(id=1, name="DevSnap")

    before = {category: 0 for category in NoteCategory}
    before[NoteCategory.BUG] = 1

    after = {category: 0 for category in NoteCategory}
    after[draft.category] = 1

    repository.list_notes.return_value = []
    repository.get_note_counts.side_effect = [before, after]
    repository.update.return_value = True

    emitted = []
    controller.note_counts_changed.connect(emitted.append)

    controller.load_notes()
    controller.update_note(1, draft)

    assert emitted == [before, after]
