from datetime import datetime, timezone
from unittest.mock import Mock, call

import pytest

from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.project_controller import ProjectController
from devsnap.entities import Note, NoteCategory, NotePriority, Project
from devsnap.repositories.note_repository import NoteRepository
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.wiring import connect_project_note_flow


@pytest.fixture
def repository():
    return Mock(spec=NoteRepository)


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
    repository.list_by_project.return_value = notes

    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_by_project.assert_called_once_with(1)
    changed.assert_called_once_with(notes)


def test_load_notes_without_active_project(controller, repository):
    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_by_project.assert_not_called()
    changed.assert_called_once_with([])


def test_load_notes_for_empty_project(controller, repository, session):
    session.active_project = Project(id=1, name="Empty project")
    repository.list_by_project.return_value = []

    changed = Mock()
    controller.notes_changed.connect(changed)

    controller.load_notes()

    repository.list_by_project.assert_called_once_with(1)
    changed.assert_called_once_with([])


def test_load_notes_after_switching_projects(controller, repository, session, notes):
    first_project = Project(id=1, name="First project")
    second_project = Project(id=2, name="Second project")

    repository.list_by_project.side_effect = [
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

    assert repository.list_by_project.call_args_list == [
        call(1),
        call(2),
    ]


def test_clearing_active_project_clears_notes(controller, repository, session, notes):
    session.active_project = Project(id=1, name="DevSnap")
    repository.list_by_project.return_value = notes

    emitted = []
    controller.notes_changed.connect(emitted.append)

    controller.load_notes()

    session.active_project = None
    controller.load_notes()

    assert emitted == [notes, []]
    repository.list_by_project.assert_called_once_with(1)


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
    repository.list_by_project.return_value = notes

    changed = Mock()
    controller.notes_changed.connect(changed)

    project_controller.select_project(1)

    assert session.active_project == project
    project_repository.get.assert_called_once_with(1)
    repository.list_by_project.assert_called_once_with(1)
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

    repository.list_by_project.side_effect = [
        [notes[0]],
        [notes[1]],
    ]

    emitted = []
    controller.notes_changed.connect(emitted.append)

    project_controller.select_project(1)
    project_controller.select_project(2)

    assert session.active_project == second_project

    assert repository.list_by_project.call_args_list == [
        call(1),
        call(2),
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

    repository.list_by_project.return_value = notes

    emitted = []
    controller.notes_changed.connect(emitted.append)

    project_controller.select_project(1)
    project_controller.delete_project(1)

    assert session.active_project is None
    assert emitted == [notes, []]

    project_repository.delete.assert_called_once_with(1)
    repository.list_by_project.assert_called_once_with(1)
