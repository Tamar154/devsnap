from PySide6.QtCore import QObject, Signal, Slot

from devsnap.repositories.project_repository import (
    ProjectRepository,
    ProjectNameAlreadyExistsError,
)
from devsnap.session_state import SessionState


class ProjectController(QObject):
    projects_changed = Signal(object)
    active_project_changed = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, repository: ProjectRepository, session: SessionState) -> None:
        super().__init__()

        self._repository = repository
        self._session = session

    @Slot()
    def load_projects(self) -> None:
        projects = self._repository.list_all()
        self.projects_changed.emit(projects)

    @Slot(str)
    def create_project(self, name: str) -> None:
        try:
            new_project = self._repository.create(name)
        except (ValueError, ProjectNameAlreadyExistsError) as error:
            self.error_occurred.emit(str(error))
            return

        self._session.active_project = new_project
        self.load_projects()  # refresh the list
        self.active_project_changed.emit(new_project)

    @Slot(int)
    def select_project(self, project_id: int) -> None:
        project = self._repository.get(project_id)

        if project is None:
            self.error_occurred.emit("The selected project no longer exists")
            self.load_projects()
            return

        self._session.active_project = project
        self.active_project_changed.emit(project)

    @Slot(int, str)
    def rename_project(self, project_id: int, new_name: str) -> None:
        try:
            renamed_project = self._repository.rename(project_id, new_name)
        except (ValueError, ProjectNameAlreadyExistsError) as error:
            self.error_occurred.emit(str(error))
            return

        if renamed_project is None:
            self.error_occurred.emit("The project no longer exists")
            return

        if (
            self._session.active_project is not None
            and self._session.active_project.id == project_id
        ):
            self._session.active_project = renamed_project

        self.load_projects()
        self.active_project_changed.emit(self._session.active_project)

    @Slot(int)
    def delete_project(self, project_id: int) -> None:
        deleted = self._repository.delete(project_id)

        # Update active project if the deleted one was active
        if (
            self._session.active_project is not None
            and self._session.active_project.id == project_id
        ):
            self._session.active_project = None

        self.load_projects()
        self.active_project_changed.emit(self._session.active_project)

        if not deleted:
            self.error_occurred.emit("The project no longer exists")
