from PySide6.QtCore import Slot
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from devsnap.controllers.capture_controller import AppState

STATUS_TEXT = {
    AppState.READY: "🟢 Ready",
    AppState.RECORDING: "🔴 Recording",
    AppState.TRANSCRIBING: "🟡 Transcribing",
}


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self._status_label = QLabel(STATUS_TEXT[AppState.READY])
        self._transcript_box = QPlainTextEdit(
            readOnly=True,
            placeholderText="Transcript will appear here",
        )

        layout = QVBoxLayout(self)
        layout.addWidget(self._status_label)
        layout.addWidget(self._transcript_box)

        self.setWindowTitle("DevSnap")
        self.resize(500, 300)

    @Slot(object)
    def show_state(self, state: AppState) -> None:
        self._status_label.setText(STATUS_TEXT[state])

    @Slot(str)
    def show_transcript(self, transcript: str) -> None:
        self._transcript_box.setPlainText(transcript)

    @Slot(str)
    def show_error(self, message: str) -> None:
        self._transcript_box.setPlainText(f"Error: {message}")
