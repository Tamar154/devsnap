from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from devsnap.entities import Project


class ProjectSidebar(QWidget):
    project_creation_requested = Signal(str)
    project_selection_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._project_list = QListWidget()
        self._add_project_button = QPushButton("+")

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("PROJECTS"))
        header_layout.addStretch()
        header_layout.addWidget(self._add_project_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header_layout)
        layout.addWidget(self._project_list)

        self._add_project_button.clicked.connect(self._request_project_creation)
        self._project_list.itemClicked.connect(self._request_project_selection)

    @Slot()
    def _request_project_creation(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Create project",
            "Project name:",
        )

        if accepted:
            self.project_creation_requested.emit(name)

    @Slot(object)
    def _request_project_selection(self, item: QListWidgetItem) -> None:
        project_id = item.data(Qt.ItemDataRole.UserRole)

        if project_id is not None:
            self.project_selection_requested.emit(project_id)

    @Slot(object)
    def show_projects(self, projects: list[Project]) -> None:
        self._project_list.clear()

        for project in projects:
            item = QListWidgetItem(project.name)
            item.setData(Qt.ItemDataRole.UserRole, project.id)
            self._project_list.addItem(item)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        # self._active_project_label.setText("No project selected")
        self._project_list.setCurrentRow(-1)
        self._project_list.clearSelection()

        if project is None:
            return

        # self._active_project_label.setText(project.name)

        for index in range(self._project_list.count()):
            item = self._project_list.item(index)

            if item.data(Qt.ItemDataRole.UserRole) == project.id:
                self._project_list.setCurrentItem(item)
                break
