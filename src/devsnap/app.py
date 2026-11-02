import os
import sys
from pathlib import Path
from groq import Groq
from dotenv import load_dotenv

from PySide6.QtCore import QThread, QStandardPaths
from PySide6.QtWidgets import QApplication

from devsnap.audio_recorder import AudioRecorder
from devsnap.controllers.capture_controller import (
    CaptureController,
)
from devsnap.controllers.note_controller import NoteController
from devsnap.hotkey import HotKeyListener
from devsnap.main_window import MainWindow
from devsnap.transcriber import Transcriber
from devsnap.transcription_worker import TranscriptionWorker
from devsnap.database import Database
from devsnap.controllers.project_controller import ProjectController
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository
from devsnap.extraction_worker import ExtractionWorker
from devsnap.note_extractor import NoteExtractor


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

        self.note_controller = NoteController(self.note_repository)

        self.window = MainWindow()

        self.project_controller = ProjectController(self.project_repository)

        load_dotenv()
        groq_api_key = os.environ.get("GROQ_API_KEY", "").strip()

        self.recorder = AudioRecorder()

        self.capture_controller = CaptureController(
            self.recorder,
            self.capture_repository,
            self.note_repository,
            extraction_enabled=bool(groq_api_key),
        )

        self.hotkey = HotKeyListener()

        self.transcription_thread = QThread()
        self.transcription_worker = TranscriptionWorker(Transcriber())
        self.transcription_worker.moveToThread(self.transcription_thread)

        self.groq_client: Groq | None = None
        self.extraction_thread: QThread | None = None
        self.extraction_worker: ExtractionWorker | None = None

        if groq_api_key:
            self.groq_client = Groq(
                api_key=groq_api_key,
                timeout=30.0,
                max_retries=0,
            )

            self.extraction_thread = QThread()
            self.extraction_worker = ExtractionWorker(NoteExtractor(self.groq_client))
            self.extraction_worker.moveToThread(self.extraction_thread)

            self.extraction_thread.finished.connect(self.extraction_worker.deleteLater)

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
        self.capture_controller.extraction_error_occurred.connect(
            self.window.show_extraction_error
        )

        if self.extraction_worker is not None:
            self.capture_controller.extraction_requested.connect(
                self.extraction_worker.extract
            )
            self.extraction_worker.completed.connect(
                self.capture_controller.handle_extraction_completed
            )
            self.extraction_worker.failed.connect(
                self.capture_controller.handle_extraction_failed
            )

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

        # Selecting a project loads its saved notes.
        self.project_controller.active_project_changed.connect(
            self.note_controller.set_active_project
        )

        # Loaded notes are displayed in the window.
        self.note_controller.notes_changed.connect(self.window.show_notes)

        # Successful extraction refreshes the project's complete note list.
        self.capture_controller.notes_ready.connect(self.note_controller.load_notes)

    def run(self) -> int:
        self.transcription_thread.start()

        if self.extraction_thread is not None:
            self.extraction_thread.start()

        self.hotkey.start()
        self.project_controller.load_projects()

        self.window.show()

        try:
            return self.qt_app.exec()
        finally:
            self._shutdown()

    def _shutdown(self) -> None:
        self.hotkey.stop()
        self.recorder.close()

        self.transcription_thread.quit()
        self.transcription_thread.wait()

        if self.extraction_thread is not None:
            self.extraction_thread.quit()
            self.extraction_thread.wait()

        if self.groq_client is not None:
            self.groq_client.close()

        self.database.close()


def main() -> None:
    application = DevSnapApplication(sys.argv)

    try:
        exit_code = application.run()
    except KeyboardInterrupt:
        exit_code = 130

    sys.exit(exit_code)
