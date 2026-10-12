from enum import Enum, auto

from PySide6.QtCore import QObject, Signal, Slot


from devsnap.extraction_models import ExtractedNote
from devsnap.repositories.note_repository import (
    NoteRepository,
    NoteStorageError,
)
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.audio_recorder import AudioRecorder, SAMPLE_RATE
from devsnap.entities import Project

MIN_RECORDING_DURATION_SECONDS = 0.5


class AppState(Enum):
    READY = auto()
    RECORDING = auto()
    TRANSCRIBING = auto()
    EXTRACTING = auto()


class CaptureController(QObject):
    state_changed = Signal(object)
    transcription_requested = Signal(object)  # carries the waveform to the worker
    extraction_requested = Signal(object)  # carries a saved Capture
    transcript_ready = Signal(str)  # carries completed text to the UI
    error_occurred = Signal(str)  # carries an error message to the UI
    notes_ready = Signal(object)  # carries list[Note] after successful saving
    storage_error_occurred = Signal(str)
    extraction_error_occurred = Signal(str)

    def __init__(
        self,
        audio_recorder: AudioRecorder,
        capture_repository: CaptureRepository,
        note_repository: NoteRepository,
        *,
        extraction_enabled: bool,
    ) -> None:
        super().__init__()

        self._recorder = audio_recorder
        self._capture_repository = capture_repository
        self._note_repository = note_repository
        self._extraction_enabled = extraction_enabled
        self._state = AppState.READY
        self._active_project_id: int | None = None
        self._extracting_capture_id: int | None = None

    @Slot()
    def handle_hotkey_pressed(self) -> None:
        if self._state is not AppState.READY:
            return

        if self._active_project_id is None:
            self.error_occurred.emit("Select a project before recording.")
            return

        self._recorder.start()
        self._change_emit_state(AppState.RECORDING)

    @Slot()
    def handle_hotkey_released(self) -> None:
        if self._state is not AppState.RECORDING:
            return

        waveform = self._recorder.stop()

        # Empty waveform
        if waveform.size == 0:
            self._change_emit_state(AppState.READY)
            self.error_occurred.emit("No audio was captured")
            return

        # Waveform's duration is too short
        duration_seconds = waveform.size / SAMPLE_RATE
        if duration_seconds < MIN_RECORDING_DURATION_SECONDS:
            self._change_emit_state(AppState.READY)
            self.error_occurred.emit("Audio was too short.")
            return

        self._change_emit_state(AppState.TRANSCRIBING)

        self.transcription_requested.emit(waveform)

    @Slot(str)
    def handle_transcription_completed(self, transcript: str) -> None:
        if self._state is not AppState.TRANSCRIBING:
            return

        if not transcript.strip():
            self._change_emit_state(AppState.READY)
            self.error_occurred.emit("No speech was recognized.")
            return

        capture = None
        storage_error: str | None = None

        if self._active_project_id is None:
            storage_error = "There is no active project."
        else:
            try:
                capture = self._capture_repository.create(
                    self._active_project_id,
                    transcript,
                )
            except CaptureStorageError as error:
                storage_error = str(error)

        # Preserve the transcript on screen even if saving failed.
        self.transcript_ready.emit(transcript)

        if capture is None:
            self._change_emit_state(AppState.READY)
            self.storage_error_occurred.emit(
                f"{storage_error}\n\n"
                "The transcript was not saved. "
                "Copy it before recording again or closing DevSnap."
            )
            return

        if not self._extraction_enabled:
            self._change_emit_state(AppState.READY)
            self.extraction_error_occurred.emit(
                "The transcript was saved, but note extraction is unavailable "
                "because GROQ_API_KEY is not configured."
            )
            return

        self._extracting_capture_id = capture.id
        self._change_emit_state(AppState.EXTRACTING)
        self.extraction_requested.emit(capture)

    @Slot(str)
    def handle_transcription_failed(self, message: str) -> None:
        if self._state is not AppState.TRANSCRIBING:
            return

        self._change_emit_state(AppState.READY)
        self.error_occurred.emit(message)

    @Slot(int, object)
    def handle_extraction_completed(
        self,
        capture_id: int,
        extracted_notes: list[ExtractedNote],
    ) -> None:
        if self._state is not AppState.EXTRACTING:
            return

        if capture_id != self._extracting_capture_id:
            return

        try:
            notes = self._note_repository.save_extraction(
                capture_id,
                extracted_notes,
            )
        except NoteStorageError as error:
            self.handle_extraction_failed(capture_id, str(error))
            return

        self._extracting_capture_id = None
        self._change_emit_state(AppState.READY)
        self.notes_ready.emit(notes)

    @Slot(int, str)
    def handle_extraction_failed(
        self,
        capture_id: int,
        message: str,
    ) -> None:
        if self._state is not AppState.EXTRACTING:
            return

        if capture_id != self._extracting_capture_id:
            return

        warning = (
            f"{message}\n\n"
            "The transcript is saved, but note extraction did not complete."
        )

        try:
            self._capture_repository.mark_extraction_failed(capture_id)
        except CaptureStorageError:
            warning += "\nThe extraction status could not be updated in the database."

        self._extracting_capture_id = None
        self._change_emit_state(AppState.READY)
        self.extraction_error_occurred.emit(warning)

    @Slot(object)
    def set_active_project(self, project: Project | None) -> None:
        self._active_project_id = project.id if project is not None else None

    def _change_emit_state(self, state: AppState) -> None:
        """
        Updates the current state and emits the change.
        """
        self._state = state
        self.state_changed.emit(self._state)
