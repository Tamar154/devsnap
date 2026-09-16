import sys

from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPlainTextEdit, QVBoxLayout

from devsnap.audio_recorder import AudioRecorder
from devsnap.controller import AppState, ApplicationController
from devsnap.hotkey import HotKeyListener


def main() -> None:
    app = QApplication(sys.argv)

    recorder = AudioRecorder()
    controller = ApplicationController(audio_recorder=recorder)

    window = QWidget()
    window.setWindowTitle("DevSnap")

    status_label = QLabel("🟢 Ready")

    def update_status(state: AppState) -> None:
        if state is AppState.READY:
            status_label.setText("🟢 Ready")
        elif state is AppState.RECORDING:
            status_label.setText("🔴 Recording")

    hotkey = HotKeyListener()
    hotkey.pressed.connect(controller.handle_hotkey_pressed)
    hotkey.released.connect(controller.handle_hotkey_released)
    controller.state_changed.connect(update_status)

    transcript_box = QPlainTextEdit()
    transcript_box.setReadOnly(True)
    transcript_box.setPlaceholderText("Transcript will appear here")

    layout = QVBoxLayout(window)
    layout.addWidget(status_label)
    layout.addWidget(transcript_box)

    app.aboutToQuit.connect(hotkey.stop)
    app.aboutToQuit.connect(recorder.close)
    hotkey.start()

    window.resize(500, 300)
    window.show()
    sys.exit(app.exec())
