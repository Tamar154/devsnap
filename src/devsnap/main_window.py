from PySide6.QtCore import Qt, Slot, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QListWidget,
    QListWidgetItem,
    QInputDialog,
    QPushButton,
    QMessageBox,
)

from devsnap.entities import Project
from devsnap.controllers.capture_controller import AppState

STATUS_TEXT = {
    AppState.READY: "🟢 Ready",
    AppState.RECORDING: "🔴 Recording",
    AppState.TRANSCRIBING: "🟡 Transcribing",
}


class MainWindow(QWidget):
    project_creation_requested = Signal(str)
    project_selection_requested = Signal(int)

    def __init__(self) -> None:
        super().__init__()

        self._status_label = QLabel(STATUS_TEXT[AppState.READY])
        self._transcript_box = QPlainTextEdit(
            readOnly=True,
            placeholderText="Transcript will appear here",
        )
        self._project_list = QListWidget()
        self._project_list.itemClicked.connect(self._request_project_selection)

        self._active_project_label = QLabel("No project selected")

        root_layout = QHBoxLayout(self)

        self._add_project_button = QPushButton("+")
        self._add_project_button.clicked.connect(self._request_project_creation)

        project_header_layout = QHBoxLayout()
        project_header_layout.addWidget(QLabel("PROJECTS"))
        project_header_layout.addStretch()
        project_header_layout.addWidget(self._add_project_button)

        sidebar_layout = QVBoxLayout()
        sidebar_layout.addLayout(project_header_layout)
        sidebar_layout.addWidget(self._project_list)

        content_layout = QVBoxLayout()
        content_layout.addWidget(self._active_project_label)
        content_layout.addWidget(self._status_label)
        content_layout.addWidget(self._transcript_box)

        root_layout.addLayout(sidebar_layout, 1)
        root_layout.addLayout(content_layout, 3)

        self.setWindowTitle("DevSnap")
        self.resize(800, 500)

    @Slot(object)
    def show_state(self, state: AppState) -> None:
        self._status_label.setText(STATUS_TEXT[state])

    @Slot(str)
    def show_transcript(self, transcript: str) -> None:
        self._transcript_box.setPlainText(transcript)

    @Slot(str)
    def show_error(self, message: str) -> None:
        self._transcript_box.setPlainText(f"Error: {message}")

    @Slot(object)
    def show_projects(self, projects: list[Project]) -> None:
        self._project_list.clear()

        for project in projects:
            item = QListWidgetItem(project.name)
            item.setData(Qt.ItemDataRole.UserRole, project.id)
            self._project_list.addItem(item)

    @Slot(str)
    def show_project_error(self, message: str) -> None:
        QMessageBox.warning(self, "Project error", message)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        if project is None:
            self._active_project_label.setText("No project selected")
            self._project_list.setCurrentRow(-1)
            self._project_list.clearSelection()
            return

        self._active_project_label.setText(project.name)

        for index in range(self._project_list.count()):
            item = self._project_list.item(index)

            if item.data(Qt.ItemDataRole.UserRole) == project.id:
                self._project_list.setCurrentItem(item)
                break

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
