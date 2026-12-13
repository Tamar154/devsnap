from PySide6.QtCore import QObject, Signal, Slot

from devsnap.repositories.note_repository import NoteRepository
from devsnap.session_state import SessionState


class NoteController(QObject):
    """
    Loading and managing existing notes
    """

    notes_changed = Signal(object)

    def __init__(self, repository: NoteRepository, session: SessionState) -> None:
        super().__init__()

        self._repository = repository
        self._session = session

    @Slot()
    def load_notes(self) -> None:
        project_id = self._session.active_project_id

        if project_id is None:
            notes = []
        else:
            notes = self._repository.list_by_project(project_id)

        self.notes_changed.emit(notes)
