import sys

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from devsnap.audio_recorder import AudioRecorder
from devsnap.controllers.capture_controller import (
    CaptureController,
)
from devsnap.hotkey import HotKeyListener
from devsnap.main_window import MainWindow
from devsnap.transcriber import Transcriber
from devsnap.transcription_worker import TranscriptionWorker


class DevSnapApplication:
    def __init__(self, argv: list[str]) -> None:
        self.qt_app = QApplication(argv)
        self.window = MainWindow()

        self.recorder = AudioRecorder()
        self.capture_controller = CaptureController(self.recorder)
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

    def run(self) -> int:
        self.transcription_thread.start()
        self.hotkey.start()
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


def main() -> None:
    application = DevSnapApplication(sys.argv)

    try:
        exit_code = application.run()
    except KeyboardInterrupt:
        exit_code = 130

    sys.exit(exit_code)
