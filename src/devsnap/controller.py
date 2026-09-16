from enum import Enum, auto

from PySide6.QtCore import QObject, Signal, Slot

from devsnap.audio_recorder import AudioRecorder


class AppState(Enum):
    READY = auto()
    RECORDING = auto()


class ApplicationController(QObject):
    state_changed = Signal(object)

    def __init__(self, audio_recorder: AudioRecorder) -> None:
        super().__init__()

        self._recorder = audio_recorder
        self._state = AppState.READY

    @Slot()
    def handle_hotkey_pressed(self) -> None:
        if self._state is not AppState.READY:
            return

        self._recorder.start()
        self._state = AppState.RECORDING
        self.state_changed.emit(self._state)

    @Slot()
    def handle_hotkey_released(self) -> None:
        if self._state is not AppState.RECORDING:
            return

        self._recorder.stop()
        self._state = AppState.READY
        self.state_changed.emit(self._state)
