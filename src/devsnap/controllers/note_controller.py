from PySide6.QtCore import QObject, Signal, Slot

from devsnap.entities import Project
from devsnap.repositories.note_repository import NoteRepository


class NoteController(QObject):
    notes_changed = Signal(object)

    def __init__(self, note_repository: NoteRepository) -> None:
        super().__init__()

        self._note_repository = note_repository
        self._active_project: Project | None = None

    @Slot(object)
    def set_active_project(self, project: Project | None) -> None:
        self._active_project = project
        self.load_notes()

    @Slot()
    def load_notes(self) -> None:
        if self._active_project is None:
            self.notes_changed.emit([])
            return

        notes = self._note_repository.list_by_project(self._active_project.id)
        self.notes_changed.emit(notes)
