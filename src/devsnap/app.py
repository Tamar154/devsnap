import sys
from pathlib import Path

from groq import Groq
from dotenv import load_dotenv

from PySide6.QtCore import QThread, QStandardPaths
from PySide6.QtWidgets import QApplication

from devsnap.audio.audio_recorder import AudioRecorder
from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.processing_controller import (
    ProcessingController,
)
from devsnap.input.hotkey import HotKeyListener
from devsnap.ui.main_window import MainWindow
from devsnap.transcription.transcriber import Transcriber
from devsnap.transcription.transcription_worker import TranscriptionWorker
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.extraction.note_extractor import NoteExtractor
from devsnap.storage.database import Database
from devsnap.controllers.project_controller import ProjectController
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.repositories.capture_repository import CaptureRepository
from devsnap.repositories.note_repository import NoteRepository
from devsnap.session_state import SessionState
from devsnap.wiring import (
    connect_processing_flow,
    connect_project_flow,
    connect_note_flow,
    connect_project_note_flow,
)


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

        self.session = SessionState()

        self.window = MainWindow()

        self.recorder = AudioRecorder()
        self.hotkey = HotKeyListener()

        self.project_repository = ProjectRepository(self.database.connection)
        self.capture_repository = CaptureRepository(self.database.connection)
        self.note_repository = NoteRepository(self.database.connection)

        self.project_controller = ProjectController(
            self.project_repository, self.session
        )
        self.processing_controller = ProcessingController(
            self.recorder, self.capture_repository, self.note_repository, self.session
        )
        self.note_controller = NoteController(self.note_repository, self.session)

        self.transcription_thread = QThread()
        self.transcription_worker = TranscriptionWorker(Transcriber())
        self.transcription_worker.moveToThread(self.transcription_thread)

        load_dotenv()
        self.groq_client = Groq()
        self.note_extractor = NoteExtractor(self.groq_client)
        self.extraction_worker = ExtractionWorker(self.note_extractor)
        self.extraction_thread = QThread()
        self.extraction_worker.moveToThread(self.extraction_thread)

        self._connect_signals()

    def _connect_signals(self) -> None:
        connect_processing_flow(
            hotkey=self.hotkey,
            processing_controller=self.processing_controller,
            note_controller=self.note_controller,
            transcription_worker=self.transcription_worker,
            extraction_worker=self.extraction_worker,
            window=self.window,
        )

        connect_project_flow(
            controller=self.project_controller,
            sidebar=self.window.project_sidebar,
            window=self.window,
        )

        connect_note_flow(controller=self.note_controller, window=self.window)

        connect_project_note_flow(
            projects=self.project_controller, note_controller=self.note_controller
        )

    def run(self) -> int:
        self.transcription_thread.start()
        self.extraction_thread.start()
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
        self.extraction_thread.quit()
        self.extraction_thread.wait()
        self.groq_client.close()


def main() -> None:
    application = DevSnapApplication(sys.argv)

    try:
        exit_code = application.run()
    except KeyboardInterrupt:
        exit_code = 130

    sys.exit(exit_code)
