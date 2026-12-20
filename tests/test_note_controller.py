from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock, call

import pytest

from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.project_controller import ProjectController
from devsnap.entities import (
    Note,
    NoteCategory,
    NoteDraft,
    NotePriority,
    Project,
)
from devsnap.repositories.note_repository import (
    NoteRepository,
    NoteStorageError,
)
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.wiring import connect_project_note_flow

# Fixtures


@pytest.fixture
def repository():
    repository = Mock(spec=NoteRepository)

    repository.list_notes.return_value = []

    repository.get_category_counts.return_value = {
        category: 0 for category in NoteCategory
    }

    repository.get_priority_counts.return_value = {
        priority: 0 for priority in NotePriority
    }

    return repository


@pytest.fixture
def session():
    return SessionState()


@pytest.fixture
def controller(repository, session):
    return NoteController(repository, session)


@pytest.fixture
def active_project(session):
    project = Project(id=1, name="DevSnap")
    session.active_project = project
    return project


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


@pytest.fixture
def draft():
    return NoteDraft(
        content="Fix mobile login validation",
        category=NoteCategory.TASK,
        priority=NotePriority.MEDIUM,
    )


@pytest.fixture
def changed(controller):
    listener = Mock()
    controller.notes_changed.connect(listener)
    return listener


@pytest.fixture
def errors(controller):
    listener = Mock()
    controller.error_occurred.connect(listener)
    return listener


@pytest.fixture
def category_counts_changed(controller):
    listener = Mock()
    controller.category_counts_changed.connect(listener)
    return listener


@pytest.fixture
def priority_counts_changed(controller):
    listener = Mock()
    controller.priority_counts_changed.connect(listener)
    return listener


# Loading notes


def test_load_notes_for_active_project(
    controller, repository, active_project, notes, changed
):
    repository.list_notes.return_value = notes

    controller.load_notes()

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )
    changed.assert_called_once_with(notes)


def test_load_notes_without_active_project(controller, repository, changed):
    controller.load_notes()

    repository.list_notes.assert_not_called()
    repository.get_category_counts.assert_not_called()
    repository.get_priority_counts.assert_not_called()

    changed.assert_called_once_with([])


def test_load_notes_for_empty_project(controller, repository, active_project, changed):
    repository.list_notes.return_value = []

    controller.load_notes()

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([])


def test_load_notes_after_switching_projects(
    controller, repository, session, notes, changed
):
    first_project = Project(id=1, name="First project")
    second_project = Project(id=2, name="Second project")

    repository.list_notes.side_effect = [
        [notes[0]],
        [notes[1]],
    ]

    session.active_project = first_project
    controller.load_notes()

    session.active_project = second_project
    controller.load_notes()

    assert changed.call_args_list == [
        call([notes[0]]),
        call([notes[1]]),
    ]

    assert repository.list_notes.call_args_list == [
        call(1, category=None, priority=None, show_done=False),
        call(2, category=None, priority=None, show_done=False),
    ]


def test_clearing_active_project_clears_notes(
    controller, repository, session, active_project, notes, changed
):
    repository.list_notes.return_value = notes

    controller.load_notes()

    session.active_project = None
    controller.load_notes()

    assert changed.call_args_list == [
        call(notes),
        call([]),
    ]

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )


# Project controller integration


def test_selecting_project_triggers_note_loading(
    controller, repository, session, notes, changed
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

    project_controller.select_project(1)

    assert session.active_project == project

    project_repository.get.assert_called_once_with(1)

    repository.list_notes.assert_called_once_with(
        1, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with(notes)


def test_switching_projects_through_connected_controllers(
    controller, repository, session, notes, changed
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

    project_controller.select_project(1)
    project_controller.select_project(2)

    assert session.active_project == second_project

    assert repository.list_notes.call_args_list == [
        call(1, category=None, priority=None, show_done=False),
        call(2, category=None, priority=None, show_done=False),
    ]

    assert changed.call_args_list == [
        call([notes[0]]),
        call([notes[1]]),
    ]


def test_deleting_active_project_clears_notes(
    controller, repository, session, notes, changed
):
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

    project_controller.select_project(1)
    project_controller.delete_project(1)

    assert session.active_project is None

    assert changed.call_args_list == [
        call(notes),
        call([]),
    ]

    project_repository.delete.assert_called_once_with(1)

    repository.list_notes.assert_called_once_with(
        1, category=None, priority=None, show_done=False
    )


# Updating notes


def test_update_note_refreshes_notes(
    controller, repository, active_project, notes, draft, changed, errors
):
    updated_note = replace(
        notes[0],
        content=draft.content,
        category=draft.category,
        priority=draft.priority,
    )

    repository.update.return_value = True
    repository.list_notes.return_value = [updated_note, notes[1]]

    controller.update_note(notes[0].id, draft)

    repository.update.assert_called_once_with(notes[0].id, draft)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_not_called()


def test_update_nonexistent_note(
    controller, repository, active_project, draft, changed, errors
):
    repository.update.return_value = False

    controller.update_note(123, draft)

    repository.update.assert_called_once_with(123, draft)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_update_note_storage_failure(
    controller, repository, active_project, draft, changed, errors
):
    repository.update.side_effect = NoteStorageError("Could not update note.")

    controller.update_note(1, draft)

    repository.update.assert_called_once_with(1, draft)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not update note.")


# Note completion


@pytest.mark.parametrize("is_done", [True, False])
def test_set_note_done_refreshes_notes(
    controller, repository, active_project, notes, changed, errors, is_done
):
    updated_note = replace(notes[0], is_done=is_done)

    repository.set_done.return_value = True
    repository.list_notes.return_value = [updated_note, notes[1]]

    controller.set_note_done(notes[0].id, is_done)

    repository.set_done.assert_called_once_with(notes[0].id, is_done)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_not_called()


def test_set_done_nonexistent_note(
    controller, repository, active_project, changed, errors
):
    repository.set_done.return_value = False

    controller.set_note_done(123, True)

    repository.set_done.assert_called_once_with(123, True)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_set_note_done_storage_failure(
    controller, repository, active_project, changed, errors
):
    repository.set_done.side_effect = NoteStorageError(
        "Could not mark note's completion flag"
    )

    controller.set_note_done(1, True)

    repository.set_done.assert_called_once_with(1, True)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not mark note's completion flag")


# Deleting notes


def test_delete_note_refreshes_notes(
    controller, repository, active_project, notes, changed, errors
):
    repository.delete.return_value = True
    repository.list_notes.return_value = [notes[1]]

    controller.delete_note(notes[0].id)

    repository.delete.assert_called_once_with(notes[0].id)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([notes[1]])
    errors.assert_not_called()


def test_delete_last_note_clears_notes(
    controller, repository, active_project, changed, errors
):
    repository.delete.return_value = True
    repository.list_notes.return_value = []

    controller.delete_note(1)

    repository.delete.assert_called_once_with(1)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([])
    errors.assert_not_called()


def test_delete_nonexistent_note(
    controller, repository, active_project, changed, errors
):
    repository.delete.return_value = False

    controller.delete_note(123)

    repository.delete.assert_called_once_with(123)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Note doesn't exist")


def test_delete_note_storage_failure(
    controller, repository, active_project, changed, errors
):
    repository.delete.side_effect = NoteStorageError("Could not delete note.")

    controller.delete_note(1)

    repository.delete.assert_called_once_with(1)
    repository.list_notes.assert_not_called()

    changed.assert_not_called()
    errors.assert_called_once_with("Could not delete note.")


# Recovery after failure


def test_controller_recovers_after_storage_failure(
    controller, repository, active_project, notes, draft, changed, errors
):
    repository.update.side_effect = NoteStorageError("Update failed.")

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

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=None, show_done=False
    )

    changed.assert_called_once_with([updated_note, notes[1]])
    errors.assert_called_once_with("Update failed.")


# Category filtering


def test_set_category_reloads_filtered_notes(
    controller, repository, active_project, notes, changed
):
    repository.list_notes.return_value = [notes[0]]

    controller.set_category(NoteCategory.BUG)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=NoteCategory.BUG, priority=None, show_done=False
    )

    changed.assert_called_once_with([notes[0]])


def test_clearing_category_filter_reloads_all_notes(
    controller, repository, active_project, notes, changed
):
    repository.list_notes.side_effect = [
        [notes[0]],
        notes,
    ]

    controller.set_category(NoteCategory.BUG)
    controller.set_category(None)

    assert repository.list_notes.call_args_list == [
        call(1, category=NoteCategory.BUG, priority=None, show_done=False),
        call(1, category=None, priority=None, show_done=False),
    ]

    assert changed.call_args_list == [
        call([notes[0]]),
        call(notes),
    ]


def test_category_filter_is_preserved_after_project_switch(
    controller, repository, session, active_project
):
    controller.set_category(NoteCategory.BUG)

    session.active_project = Project(id=2, name="Second project")
    controller.load_notes()

    assert repository.list_notes.call_args_list == [
        call(1, category=NoteCategory.BUG, priority=None, show_done=False),
        call(2, category=NoteCategory.BUG, priority=None, show_done=False),
    ]


def test_category_filter_is_preserved_after_deletion(
    controller, repository, active_project
):
    repository.delete.return_value = True

    controller.set_category(NoteCategory.BUG)
    controller.delete_note(1)

    assert repository.list_notes.call_args_list == [
        call(1, category=NoteCategory.BUG, priority=None, show_done=False),
        call(1, category=NoteCategory.BUG, priority=None, show_done=False),
    ]


# Category counts


def test_load_notes_emits_category_counts(
    controller, repository, active_project, notes, category_counts_changed
):
    counts = {category: 0 for category in NoteCategory}
    counts[NoteCategory.BUG] = 1
    counts[NoteCategory.IDEA] = 1

    repository.list_notes.return_value = notes
    repository.get_category_counts.return_value = counts

    controller.load_notes()

    repository.get_category_counts.assert_called_once_with(
        active_project.id, show_done=False
    )

    category_counts_changed.assert_called_once_with(counts)


def test_no_active_project_emits_zero_counts(
    controller, repository, category_counts_changed
):
    controller.load_notes()

    repository.get_category_counts.assert_not_called()

    category_counts_changed.assert_called_once_with(
        {category: 0 for category in NoteCategory}
    )


def test_category_filter_does_not_affect_counts(
    controller, repository, active_project, notes, category_counts_changed
):
    counts = {category: 0 for category in NoteCategory}
    counts[NoteCategory.BUG] = 1
    counts[NoteCategory.IDEA] = 1

    repository.list_notes.side_effect = [
        notes,
        [notes[0]],
    ]

    repository.get_category_counts.return_value = counts

    controller.load_notes()
    controller.set_category(NoteCategory.BUG)

    assert repository.get_category_counts.call_args_list == [
        call(1, show_done=False),
        call(1, show_done=False),
    ]

    assert category_counts_changed.call_args_list == [
        call(counts),
        call(counts),
    ]


def test_counts_refresh_after_switching_projects(
    controller, repository, session, active_project, category_counts_changed
):
    first_counts = {category: 0 for category in NoteCategory}
    first_counts[NoteCategory.BUG] = 2

    second_counts = {category: 0 for category in NoteCategory}
    second_counts[NoteCategory.IDEA] = 3

    repository.get_category_counts.side_effect = [
        first_counts,
        second_counts,
    ]

    controller.load_notes()

    session.active_project = Project(id=2, name="Second")
    controller.load_notes()

    assert repository.get_category_counts.call_args_list == [
        call(1, show_done=False),
        call(2, show_done=False),
    ]

    assert category_counts_changed.call_args_list == [
        call(first_counts),
        call(second_counts),
    ]


def test_counts_refresh_after_deleting_note(
    controller, repository, active_project, category_counts_changed
):
    before = {category: 0 for category in NoteCategory}
    before[NoteCategory.BUG] = 1

    after = {category: 0 for category in NoteCategory}

    repository.get_category_counts.side_effect = [before, after]
    repository.delete.return_value = True

    controller.load_notes()
    controller.delete_note(1)

    assert category_counts_changed.call_args_list == [
        call(before),
        call(after),
    ]


def test_counts_refresh_after_updating_note(
    controller, repository, active_project, draft, category_counts_changed
):
    before = {category: 0 for category in NoteCategory}
    before[NoteCategory.BUG] = 1

    after = {category: 0 for category in NoteCategory}
    after[draft.category] = 1

    repository.get_category_counts.side_effect = [before, after]
    repository.update.return_value = True

    controller.load_notes()
    controller.update_note(1, draft)

    assert category_counts_changed.call_args_list == [
        call(before),
        call(after),
    ]


# Priority filtering


def test_set_priority_reloads_filtered_notes(
    controller, repository, active_project, notes, changed
):
    repository.list_notes.return_value = [notes[0]]

    controller.set_priority(NotePriority.HIGH)

    repository.list_notes.assert_called_once_with(
        active_project.id, category=None, priority=NotePriority.HIGH, show_done=False
    )

    changed.assert_called_once_with([notes[0]])


def test_category_and_priority_filters_work_together(
    controller, repository, active_project
):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
        show_done=False,
    )


def test_clearing_priority_preserves_category(controller, repository, active_project):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)
    controller.set_priority(None)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=NoteCategory.BUG,
        priority=None,
        show_done=False,
    )


def test_clearing_category_preserves_priority(controller, repository, active_project):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)
    controller.set_category(None)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=None,
        priority=NotePriority.HIGH,
        show_done=False,
    )


def test_priority_filter_is_preserved_after_project_switch(
    controller, repository, session, active_project
):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)

    session.active_project = Project(id=2, name="Second project")
    controller.load_notes()

    repository.list_notes.assert_called_with(
        2,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
        show_done=False,
    )


def test_priority_filter_is_preserved_after_deletion(
    controller, repository, active_project
):
    repository.delete.return_value = True

    controller.set_priority(NotePriority.HIGH)
    controller.delete_note(1)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=None,
        priority=NotePriority.HIGH,
        show_done=False,
    )


# Priority counts


def test_load_notes_emits_priority_counts(
    controller, repository, active_project, priority_counts_changed
):
    counts = {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 0,
    }

    repository.get_priority_counts.return_value = counts

    controller.load_notes()

    repository.get_priority_counts.assert_called_once_with(
        active_project.id, category=None, show_done=False
    )

    priority_counts_changed.assert_called_once_with(counts)


def test_no_active_project_emits_zero_priority_counts(
    controller, repository, priority_counts_changed
):
    controller.load_notes()

    repository.get_priority_counts.assert_not_called()

    priority_counts_changed.assert_called_once_with(
        {priority: 0 for priority in NotePriority}
    )


def test_priority_counts_depend_on_selected_category(
    controller, repository, active_project, priority_counts_changed
):
    all_counts = {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }

    bug_counts = {
        NotePriority.HIGH: 1,
        NotePriority.MEDIUM: 0,
        NotePriority.LOW: 1,
    }

    repository.get_priority_counts.side_effect = [
        all_counts,
        bug_counts,
    ]

    controller.load_notes()
    controller.set_category(NoteCategory.BUG)

    assert repository.get_priority_counts.call_args_list == [
        call(1, category=None, show_done=False),
        call(1, category=NoteCategory.BUG, show_done=False),
    ]

    assert priority_counts_changed.call_args_list == [
        call(all_counts),
        call(bug_counts),
    ]


def test_priority_selection_does_not_affect_priority_counts(
    controller, repository, active_project, priority_counts_changed
):
    counts = {
        NotePriority.HIGH: 2,
        NotePriority.MEDIUM: 1,
        NotePriority.LOW: 1,
    }

    repository.get_priority_counts.return_value = counts

    controller.load_notes()
    controller.set_priority(NotePriority.HIGH)

    assert repository.get_priority_counts.call_args_list == [
        call(1, category=None, show_done=False),
        call(1, category=None, show_done=False),
    ]

    assert priority_counts_changed.call_args_list == [
        call(counts),
        call(counts),
    ]


# Completion filtering


def test_show_done_is_disabled_by_default(controller, repository, active_project):
    controller.load_notes()

    repository.list_notes.assert_called_once_with(
        active_project.id,
        category=None,
        priority=None,
        show_done=False,
    )


@pytest.mark.parametrize("show_done", [True, False])
def test_set_show_done_reloads_notes(
    controller, repository, active_project, changed, notes, show_done
):
    repository.list_notes.return_value = notes

    controller.set_show_done(show_done)

    repository.list_notes.assert_called_once_with(
        active_project.id,
        category=None,
        priority=None,
        show_done=show_done,
    )

    changed.assert_called_once_with(notes)


def test_show_done_preserves_category_and_priority_filters(
    controller, repository, active_project
):
    controller.set_category(NoteCategory.BUG)
    controller.set_priority(NotePriority.HIGH)
    controller.set_show_done(True)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=NoteCategory.BUG,
        priority=NotePriority.HIGH,
        show_done=True,
    )


def test_category_and_priority_changes_preserve_show_done(
    controller, repository, active_project
):
    controller.set_show_done(True)
    controller.set_category(NoteCategory.IDEA)
    controller.set_priority(NotePriority.LOW)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=NoteCategory.IDEA,
        priority=NotePriority.LOW,
        show_done=True,
    )


def test_show_done_is_preserved_after_project_switch(
    controller, repository, session, active_project
):
    controller.set_show_done(True)

    session.active_project = Project(id=2, name="Second project")
    controller.load_notes()

    repository.list_notes.assert_called_with(
        2,
        category=None,
        priority=None,
        show_done=True,
    )


def test_show_done_is_preserved_after_note_completion(
    controller, repository, active_project
):
    repository.set_done.return_value = True

    controller.set_show_done(True)
    controller.set_note_done(1, True)

    repository.list_notes.assert_called_with(
        active_project.id,
        category=None,
        priority=None,
        show_done=True,
    )


# Counts with completion filtering


@pytest.mark.parametrize("show_done", [True, False])
def test_show_done_is_passed_to_both_count_queries(
    controller, repository, active_project, show_done
):
    controller.set_category(NoteCategory.BUG)

    repository.reset_mock()

    controller.set_show_done(show_done)

    repository.get_category_counts.assert_called_once_with(
        active_project.id,
        show_done=show_done,
    )

    repository.get_priority_counts.assert_called_once_with(
        active_project.id,
        category=NoteCategory.BUG,
        show_done=show_done,
    )


def test_toggling_show_done_refreshes_both_counts(
    controller,
    repository,
    active_project,
    category_counts_changed,
    priority_counts_changed,
):
    incomplete_categories = {category: 0 for category in NoteCategory}
    incomplete_categories[NoteCategory.BUG] = 1

    all_categories = {category: 0 for category in NoteCategory}
    all_categories[NoteCategory.BUG] = 2

    incomplete_priorities = {priority: 0 for priority in NotePriority}
    incomplete_priorities[NotePriority.HIGH] = 1

    all_priorities = {priority: 0 for priority in NotePriority}
    all_priorities[NotePriority.HIGH] = 2

    repository.get_category_counts.side_effect = [
        incomplete_categories,
        all_categories,
        incomplete_categories,
    ]

    repository.get_priority_counts.side_effect = [
        incomplete_priorities,
        all_priorities,
        incomplete_priorities,
    ]

    controller.load_notes()
    controller.set_show_done(True)
    controller.set_show_done(False)

    assert category_counts_changed.call_args_list == [
        call(incomplete_categories),
        call(all_categories),
        call(incomplete_categories),
    ]

    assert priority_counts_changed.call_args_list == [
        call(incomplete_priorities),
        call(all_priorities),
        call(incomplete_priorities),
    ]


def test_changing_show_done_without_active_project(
    controller, repository, changed, category_counts_changed, priority_counts_changed
):
    controller.set_show_done(True)

    repository.list_notes.assert_not_called()
    repository.get_category_counts.assert_not_called()
    repository.get_priority_counts.assert_not_called()

    changed.assert_called_once_with([])

    category_counts_changed.assert_called_once_with(
        {category: 0 for category in NoteCategory}
    )

    priority_counts_changed.assert_called_once_with(
        {priority: 0 for priority in NotePriority}
    )
