import sys
from pathlib import Path

from PySide6.QtCore import QThread, QStandardPaths
from PySide6.QtWidgets import QApplication

from devsnap.audio_recorder import AudioRecorder
from devsnap.controllers.capture_controller import (
    CaptureController,
)
from devsnap.hotkey import HotKeyListener
from devsnap.main_window import MainWindow
from devsnap.transcriber import Transcriber
from devsnap.transcription_worker import TranscriptionWorker
from devsnap.database import Database
from devsnap.controllers.project_controller import ProjectController
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository


class DevSnapApplication:
    def __init__(self, argv: list[str]) -> None:
        self.qt_app = QApplication(argv)
        self.qt_app.setApplicationName("DevSnap")
        self.qt_app.setOrganizationName("DevSnap")

        data_directory = Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppLocalDataLocation
            )
        )

        data_directory.mkdir(parents=True, exist_ok=True)

        self.database = Database(str(data_directory / "devsnap.db"))

        self.project_repository = ProjectRepository(self.database.connection)
        self.capture_repository = CaptureRepository(self.database.connection)
        self.note_repository = NoteRepository(self.database.connection)

        self.window = MainWindow()

        self.project_controller = ProjectController(self.project_repository)
        self.capture_controller = CaptureController(
            self.recorder, self.capture_repository, self.note_repository
        )

        self.recorder = AudioRecorder()
        self.hotkey = HotKeyListener()

        self.transcription_thread = QThread()
        self.transcription_worker = TranscriptionWorker(Transcriber())
        self.transcription_worker.moveToThread(self.transcription_thread)

        self._connect_signals()

    def _connect_signals(self) -> None:
        self.hotkey.pressed.connect(self.capture_controller.handle_hotkey_pressed)
        self.hotkey.released.connect(self.capture_controller.handle_hotkey_released)

        self.capture_controller.transcription_requested.connect(
            self.transcription_worker.transcribe
        )
        self.transcription_worker.completed.connect(
            self.capture_controller.handle_transcription_completed
        )
        self.transcription_worker.failed.connect(
            self.capture_controller.handle_transcription_failed
        )

        self.capture_controller.state_changed.connect(self.window.show_state)
        self.capture_controller.transcript_ready.connect(self.window.show_transcript)
        self.capture_controller.error_occurred.connect(self.window.show_error)

        sidebar = self.window.project_sidebar

        # User requests: sidebar → controller
        sidebar.project_creation_requested.connect(
            self.project_controller.create_project
        )
        sidebar.project_selection_requested.connect(
            self.project_controller.select_project
        )
        sidebar.project_rename_requested.connect(self.project_controller.rename_project)
        sidebar.project_deletion_requested.connect(
            self.project_controller.delete_project
        )

        # Project updated: project controller -> capture controller
        self.project_controller.active_project_changed.connect(
            self.capture_controller.set_active_project
        )
        self.capture_controller.storage_error_occurred.connect(
            self.window.show_storage_error
        )

        # Project updates: controller → sidebar
        self.project_controller.projects_changed.connect(sidebar.show_projects)
        self.project_controller.active_project_changed.connect(
            sidebar.show_active_project
        )

        # Project updates: controller → main window
        self.project_controller.active_project_changed.connect(
            self.window.show_active_project
        )
        self.project_controller.error_occurred.connect(self.window.show_project_error)

    def run(self) -> int:
        self.transcription_thread.start()
        self.hotkey.start()
        self.project_controller.load_projects()

        self.window.show()

        try:
            return self.qt_app.exec()
        finally:
            self._shutdown()

    def _shutdown(self) -> None:
        self.database.close()
        self.hotkey.stop()
        self.recorder.close()
        self.transcription_thread.quit()
        self.transcription_thread.wait()


def main() -> None:
    application = DevSnapApplication(sys.argv)

    try:
        exit_code = application.run()
    except KeyboardInterrupt:
        exit_code = 130

    sys.exit(exit_code)
