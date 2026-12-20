from dataclasses import dataclass, field

import pytest

from devsnap.controllers.project_controller import ProjectController
from devsnap.entities import Project
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState


@dataclass
class ControllerEvents:
    project_lists: list[list[Project]] = field(default_factory=list)
    active_projects: list[Project | None] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    order: list[str] = field(default_factory=list)

    def on_projects_changed(self, projects: list[Project]) -> None:
        self.project_lists.append(list(projects))
        self.order.append("projects")

    def on_active_project_changed(self, project: Project | None) -> None:
        self.active_projects.append(project)
        self.order.append("active")

    def on_error(self, message: str) -> None:
        self.errors.append(message)
        self.order.append("error")

    def clear(self) -> None:
        self.project_lists.clear()
        self.active_projects.clear()
        self.errors.clear()
        self.order.clear()


@pytest.fixture
def controller(
    project_repository: ProjectRepository,
    session: SessionState,
) -> ProjectController:
    return ProjectController(project_repository, session)


@pytest.fixture
def events(controller: ProjectController) -> ControllerEvents:
    recorded = ControllerEvents()

    controller.projects_changed.connect(recorded.on_projects_changed)
    controller.active_project_changed.connect(recorded.on_active_project_changed)
    controller.error_occurred.connect(recorded.on_error)

    return recorded


def assert_refresh(
    events: ControllerEvents,
    projects: list[Project],
    active_project: Project | None,
) -> None:
    assert events.project_lists == [projects]
    assert events.active_projects == [active_project]
    assert events.errors == []
    assert events.order == ["projects", "active"]


def assert_error_only(events: ControllerEvents) -> None:
    assert len(events.errors) == 1
    assert events.errors[0]
    assert events.project_lists == []
    assert events.active_projects == []
    assert events.order == ["error"]


# Loading


def test_load_empty_projects(
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    controller.load_projects()

    assert events.project_lists == [[]]
    assert events.active_projects == []
    assert events.errors == []


def test_load_projects_does_not_activate_one(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    zebra = project_repository.create("Zebra")
    alpha = project_repository.create("Alpha")

    controller.load_projects()

    assert events.project_lists == [[alpha, zebra]]
    assert events.active_projects == []
    assert events.errors == []


# Creation


def test_create_persists_and_activates_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    controller.create_project("DevSnap")

    projects = project_repository.list_all()
    assert len(projects) == 1

    created = projects[0]
    assert created.name == "DevSnap"
    assert_refresh(events, [created], created)


def test_create_new_project_replaces_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    first = project_repository.create("First")
    controller.select_project(first.id)
    events.clear()

    controller.create_project("Second")

    projects = project_repository.list_all()
    second = next(project for project in projects if project.name == "Second")

    assert_refresh(events, [first, second], second)


@pytest.mark.parametrize("invalid_name", ["", "   ", "existing"])
def test_invalid_creation_preserves_data_and_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
    invalid_name: str,
) -> None:
    existing = project_repository.create("Existing")
    controller.select_project(existing.id)
    events.clear()

    controller.create_project(invalid_name)

    assert_error_only(events)
    assert project_repository.list_all() == [existing]

    # A later mutation reveals whether the active project was preserved.
    other = project_repository.create("Other")
    events.clear()
    controller.delete_project(other.id)

    assert_refresh(events, [existing], existing)


# Selection


def test_select_existing_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    project = project_repository.create("DevSnap")

    controller.select_project(project.id)

    assert events.active_projects == [project]
    assert events.project_lists == []
    assert events.errors == []


def test_select_missing_project_reports_error_and_refreshes_list(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    existing = project_repository.create("Existing")
    controller.select_project(existing.id)
    events.clear()

    controller.select_project(existing.id + 1000)

    assert len(events.errors) == 1
    assert events.errors[0]
    assert events.project_lists == [[existing]]

    # Verify the failed selection did not replace the active project.
    other = project_repository.create("Other")
    events.clear()
    controller.delete_project(other.id)

    assert_refresh(events, [existing], existing)


# Rename


def test_rename_active_project_updates_snapshot_and_list_order(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Alpha")
    other = project_repository.create("Middle")
    controller.select_project(active.id)
    events.clear()

    controller.rename_project(active.id, "Zebra")

    renamed = Project(id=active.id, name="Zebra")
    assert project_repository.get(active.id) == renamed
    assert_refresh(events, [other, renamed], renamed)


def test_rename_other_project_preserves_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    other = project_repository.create("Other")
    controller.select_project(active.id)
    events.clear()

    controller.rename_project(other.id, "Renamed")

    renamed = Project(id=other.id, name="Renamed")
    assert project_repository.get(other.id) == renamed
    assert_refresh(events, [active, renamed], active)


def test_rename_without_active_project_keeps_none(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    project = project_repository.create("Original")

    controller.rename_project(project.id, "Renamed")

    renamed = Project(id=project.id, name="Renamed")
    assert_refresh(events, [renamed], None)


@pytest.mark.parametrize("invalid_name", ["", "   ", "other"])
def test_invalid_rename_preserves_data_and_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
    invalid_name: str,
) -> None:
    active = project_repository.create("Active")
    other = project_repository.create("Other")
    controller.select_project(active.id)
    events.clear()

    controller.rename_project(active.id, invalid_name)

    assert_error_only(events)
    assert project_repository.list_all() == [active, other]

    events.clear()
    controller.delete_project(other.id)

    assert_refresh(events, [active], active)


def test_rename_missing_project_reports_error(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    other = project_repository.create("Other")
    controller.select_project(active.id)
    events.clear()

    controller.rename_project(other.id + 1000, "Renamed")

    assert_error_only(events)
    assert project_repository.list_all() == [active, other]

    events.clear()
    controller.delete_project(other.id)

    assert_refresh(events, [active], active)


# Deletion


def test_delete_active_project_clears_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    other = project_repository.create("Other")
    controller.select_project(active.id)
    events.clear()

    controller.delete_project(active.id)

    assert project_repository.get(active.id) is None
    assert_refresh(events, [other], None)


def test_delete_other_project_preserves_active_project(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    other = project_repository.create("Other")
    controller.select_project(active.id)
    events.clear()

    controller.delete_project(other.id)

    assert project_repository.get(other.id) is None
    assert_refresh(events, [active], active)


def test_delete_without_active_project_keeps_none(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    project = project_repository.create("Project")

    controller.delete_project(project.id)

    assert project_repository.list_all() == []
    assert_refresh(events, [], None)


def test_delete_missing_project_reports_error_and_preserves_active(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    controller.select_project(active.id)
    events.clear()

    controller.delete_project(active.id + 1000)

    assert project_repository.list_all() == [active]
    assert events.project_lists == [[active]]
    assert events.active_projects == [active]
    assert len(events.errors) == 1
    assert events.errors[0]


def test_delete_already_missing_active_project_clears_stale_state(
    project_repository: ProjectRepository,
    controller: ProjectController,
    events: ControllerEvents,
) -> None:
    active = project_repository.create("Active")
    controller.select_project(active.id)

    # Simulate deletion outside the controller.
    project_repository.delete(active.id)
    events.clear()

    controller.delete_project(active.id)

    assert events.project_lists == [[]]
    assert events.active_projects == [None]
    assert len(events.errors) == 1
    assert events.errors[0]
