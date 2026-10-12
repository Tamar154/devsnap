from PySide6.QtCore import QObject, Signal, Slot

from devsnap.entities import Capture
from devsnap.note_extractor import NoteExtractor, NoteExtractionError


class ExtractionWorker(QObject):
    completed = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, extractor: NoteExtractor) -> None:
        super().__init__()
        self._extractor = extractor

    @Slot(object)
    def extract(self, capture: Capture) -> None:
        try:
            notes = self._extractor.extract(capture.transcript)
        except (NoteExtractionError, ValueError) as error:
            self.failed.emit(capture.id, str(error))
        else:
            self.completed.emit(capture.id, notes)
