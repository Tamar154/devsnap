import numpy as np

from PySide6.QtCore import QObject, Signal, Slot

from devsnap.transcription.transcriber import Transcriber


class TranscriptionWorker(QObject):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, transcriber: Transcriber) -> None:
        super().__init__()

        self._transcriber = transcriber

    @Slot(object)
    def transcribe(self, audio: np.ndarray) -> None:
        try:
            transcription = self._transcriber.transcribe(audio=audio)
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.completed.emit(transcription)
