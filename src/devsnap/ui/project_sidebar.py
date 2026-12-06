from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QMenu,
    QToolButton,
)

from devsnap.entities import Project


class ProjectSidebar(QWidget):
    project_creation_requested = Signal(str)
    project_selection_requested = Signal(int)
    project_rename_requested = Signal(int, str)
    project_deletion_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._project_list = QListWidget()
        self._project_list.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )  # prevent arrow keys from changing selection
        self._add_project_button = QPushButton("+")
        self._add_project_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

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

    def _request_project_rename(self, project: Project) -> None:
        name, accepted = QInputDialog.getText(
            self, "Rename project", "Project name:", text=project.name
        )

        if accepted:
            self.project_rename_requested.emit(project.id, name)

    def _request_project_deletion(self, project: Project) -> None:
        confirmation, accepted = QInputDialog.getText(
            self,
            "Delete project",
            (
                f'Type "{project.name}" to permanently delete this project '
                "and all its saved captures.\n"
                "This cannot be undone."
            ),
        )

        if not accepted:
            return

        if confirmation != project.name:
            QMessageBox.warning(
                self,
                "Project not deleted",
                "The name did not match. The project was not deleted.",
            )
            return

        self.project_deletion_requested.emit(project.id)

    @Slot(object)
    def show_projects(self, projects: list[Project]) -> None:
        self._project_list.clear()

        for project in projects:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, project.id)
            self._project_list.addItem(item)

            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 4, 8, 4)

            name_label = QLabel(project.name)
            name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

            menu_button = QToolButton()
            menu_button.setText("⋯")
            menu_button.setAccessibleName(f"Actions for {project.name}")
            menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

            menu = QMenu(menu_button)
            rename_action = menu.addAction("Rename")
            rename_action.triggered.connect(
                lambda checked=False, selected_project=project: self._request_project_rename(
                    selected_project
                )
            )

            delete_action = menu.addAction("Delete")
            delete_action.triggered.connect(
                lambda checked=False, selected_project=project: self._request_project_deletion(
                    selected_project
                )
            )

            menu_button.setMenu(menu)

            row_layout.addWidget(name_label, 1)
            row_layout.addWidget(menu_button)

            item.setSizeHint(row.sizeHint())
            self._project_list.setItemWidget(item, row)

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
