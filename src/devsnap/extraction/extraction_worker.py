from PySide6.QtCore import QObject, Signal, Slot

from devsnap.extraction.note_extractor import NoteExtractor
from devsnap.entities import Capture


class ExtractionWorker(QObject):
    completed = Signal(int, object)
    failed = Signal(str)

    def __init__(self, extractor: NoteExtractor) -> None:
        super().__init__()

        self._extractor = extractor

    @Slot(object)
    def extract(self, capture: Capture) -> None:
        print("Extraction worker reached")
        try:
            extracted_notes = self._extractor.extract(capture.transcript)
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.completed.emit(capture.id, extracted_notes)
