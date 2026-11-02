from PySide6.QtGui import QCloseEvent
from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QMessageBox,
)


from devsnap.entities import Project, Note
from devsnap.controllers.capture_controller import AppState
from devsnap.project_sidebar import ProjectSidebar

STATUS_TEXT = {
    AppState.READY: "🟢 Ready",
    AppState.RECORDING: "🔴 Recording",
    AppState.TRANSCRIBING: "🟡 Transcribing",
    AppState.EXTRACTING: "🟡 Extracting notes",
}


class MainWindow(QWidget):

    def __init__(self) -> None:
        super().__init__()

        self._capture_state = AppState.READY

        self.project_sidebar = ProjectSidebar(self)

        self._active_project_label = QLabel("No project selected")
        self._status_label = QLabel(STATUS_TEXT[AppState.READY])
        self._transcript_box = QPlainTextEdit(
            readOnly=True,
            placeholderText="Transcript will appear here",
        )

        self._notes_list = QListWidget()
        self._notes_list.setWordWrap(True)

        content_layout = QVBoxLayout()
        content_layout.addWidget(self._active_project_label)
        content_layout.addWidget(self._status_label)
        content_layout.addWidget(self._transcript_box)
        content_layout.addWidget(QLabel("Notes"))
        content_layout.addWidget(self._notes_list)

        root_layout = QHBoxLayout(self)
        root_layout.addWidget(self.project_sidebar, 1)
        root_layout.addLayout(content_layout, 3)

        self.setWindowTitle("DevSnap")
        self.resize(800, 500)

    @Slot(object)
    def show_state(self, state: AppState) -> None:
        self._capture_state = state
        self._status_label.setText(STATUS_TEXT[state])
        self.project_sidebar.setEnabled(state == AppState.READY)

    @Slot(str)
    def show_transcript(self, transcript: str) -> None:
        self._transcript_box.setPlainText(transcript)

    @Slot(object)
    def show_notes(self, notes: list[Note]) -> None:
        self._notes_list.clear()

        for note in notes:
            self._notes_list.addItem(
                f"{note.content}\n"
                f"Type: {note.type.value} | "
                f"Priority: {note.priority.value} | "
                f"Status: {note.status.value}"
            )

    @Slot(str)
    def show_error(self, message: str) -> None:
        self._transcript_box.setPlainText(f"Error: {message}")

    @Slot(str)
    def show_project_error(self, message: str) -> None:
        QMessageBox.warning(self, "Project error", message)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        self._active_project_label.setText(
            project.name if project is not None else "No project selected"
        )

    @Slot(str)
    def show_storage_error(self, message: str) -> None:
        QMessageBox.warning(self, "Transcript not saved", message)

    @Slot(str)
    def show_extraction_error(self, message: str) -> None:
        QMessageBox.warning(
            self,
            "Note extraction",
            message,
        )

    # Qt's method overridden
    def closeEvent(self, event: QCloseEvent) -> None:
        if self._capture_state is not AppState.READY:
            event.ignore()

            QMessageBox.information(
                self,
                "Capture in progress",
                "Please finish recording and wait for transcription, "
                "note extraction, and saving to complete before closing DevSnap.",
            )
            return

        super().closeEvent(event)
