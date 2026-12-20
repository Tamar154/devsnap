from PySide6.QtCore import QObject, Signal, Slot

from devsnap.entities import NoteDraft, NotePriority
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
from devsnap.session_state import SessionState
from devsnap.entities import NoteCategory


class NoteController(QObject):
    """
    Loading and managing existing notes
    """

    notes_changed = Signal(object)
    note_counts_changed = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, repository: NoteRepository, session: SessionState) -> None:
        super().__init__()

        self._repository = repository
        self._session = session
        self._category: NoteCategory | None = None
        self._priority: NotePriority | None = None

    @Slot()
    def load_notes(self) -> None:
        project_id = self._session.active_project_id

        if project_id is None:
            notes = []
            counts = {category: 0 for category in NoteCategory}
        else:
            notes = self._repository.list_notes(
                project_id, category=self._category, priority=self._priority
            )
            counts = self._repository.get_note_counts(project_id)

        self.notes_changed.emit(notes)
        self.note_counts_changed.emit(counts)

    @Slot(object)
    def set_category(self, category: NoteCategory | None) -> None:
        self._category = category
        self.load_notes()

    @Slot(object)
    def set_priority(self, priority: NotePriority | None) -> None:
        self._priority = priority
        self.load_notes()

    @Slot(int, object)
    def update_note(self, note_id: int, draft: NoteDraft) -> None:
        try:
            is_updated = self._repository.update(note_id, draft)
        except NoteStorageError as error:
            self.error_occurred.emit(str(error))
            return

        self._handle_result(is_updated)

    @Slot(int, bool)
    def set_note_done(self, note_id: int, is_done: bool) -> None:
        try:
            is_updated = self._repository.set_done(note_id, is_done)
        except NoteStorageError as error:
            self.error_occurred.emit(str(error))
            return

        self._handle_result(is_updated)

    @Slot(int)
    def delete_note(self, note_id: int) -> None:
        try:
            is_deleted = self._repository.delete(note_id)
        except NoteStorageError as error:
            self.error_occurred.emit(str(error))
            return

        self._handle_result(is_deleted)

    def _handle_result(self, success: bool) -> None:
        if not success:
            self.error_occurred.emit("Note doesn't exist")
        else:
            self.load_notes()
