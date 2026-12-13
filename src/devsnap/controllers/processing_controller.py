from enum import Enum, auto
import numpy as np

from PySide6.QtCore import QObject, Signal, Slot

from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError
from devsnap.audio.audio_recorder import AudioRecorder, SAMPLE_RATE
from devsnap.session_state import SessionState
from devsnap.entities import Capture
from devsnap.extraction.note_extractor import ExtractedNote

MIN_RECORDING_DURATION_SECONDS = 0.5


class AppState(Enum):
    READY = auto()
    RECORDING = auto()
    TRANSCRIBING = auto()
    EXTRACTING = auto()


class ProcessingController(QObject):
    state_changed = Signal(object)
    transcription_requested = Signal(object)  # carries the waveform to the worker
    transcript_ready = Signal(str)  # carries completed text to the UI
    error_occurred = Signal(str)  # carries an error message to the UI
    storage_error_occurred = Signal(str)
    captures_changed = Signal(object)
    extraction_requested = Signal(object)

    def __init__(
        self,
        audio_recorder: AudioRecorder,
        capture_repository: CaptureRepository,
        note_repository: NoteRepository,
        session: SessionState,
    ) -> None:
        super().__init__()

        self._recorder = audio_recorder
        self._capture_repository = capture_repository
        self._note_repository = note_repository
        self._session = session
        self._state = AppState.READY

    @Slot()
    def start_recording(self) -> None:
        if self._state is not AppState.READY:
            return

        if self._session.active_project_id is None:
            self.error_occurred.emit("Select a project before recording.")
            return

        self._recorder.start()
        self._change_state(AppState.RECORDING)

    @Slot()
    def stop_recording(self) -> None:
        if self._state is not AppState.RECORDING:
            return

        waveform = self._recorder.stop()

        error = self._validate_recording(waveform)

        if error is not None:
            self._fail_processing(error)
            return

        self._change_state(AppState.TRANSCRIBING)
        self.transcription_requested.emit(waveform)

    @Slot(str)
    def on_transcription_completed(self, transcript: str) -> None:
        if self._state is not AppState.TRANSCRIBING:
            return

        if not transcript.strip():
            self._fail_processing("No speech was recognized.")
            return

        try:
            capture = self._save_capture(transcript)
        except CaptureStorageError as error:
            self.transcript_ready.emit(transcript)
            self._change_state(AppState.READY)
            self.storage_error_occurred.emit(
                f"{error}\n\n"
                "The transcript was not saved. "
                "It is still displayed; copy it before recording again or closing DevSnap."
            )
        else:
            self.transcript_ready.emit(transcript)
            self.load_captures()
            self._change_state(AppState.EXTRACTING)
            self.extraction_requested.emit(capture)

    @Slot(str)
    def on_transcription_failed(self, message: str) -> None:
        if self._state is not AppState.TRANSCRIBING:
            return

        self._fail_processing(message)

    @Slot(int, object)
    def on_extraction_completed(
        self, capture_id: int, notes: list[ExtractedNote]
    ) -> None:
        if self._state is not AppState.EXTRACTING:
            return

        try:
            # Save notes to DB
            self._note_repository.create_many(capture_id, notes)
        except NoteStorageError as error:
            self._fail_processing(
                f"Transcript saved, but notes could not be saved: {error}"
            )
        else:
            self._change_state(AppState.READY)

    @Slot(str)
    def on_extraction_failed(self, message: str) -> None:
        if self._state is not AppState.EXTRACTING:
            return

        self._fail_processing(
            f"Transcript saved, but note extraction failed: {message}"
        )

    def _change_state(self, state: AppState) -> None:
        """
        Updates the current state and emits the change.
        """
        self._state = state
        self.state_changed.emit(self._state)

    def _validate_recording(self, waveform: np.ndarray) -> str | None:
        """Determines whether the recorded audio is valid"""
        if waveform.size == 0:
            return "No audio was captured."

        duration_seconds = waveform.size / SAMPLE_RATE

        if duration_seconds < MIN_RECORDING_DURATION_SECONDS:
            return "Audio was too short."

        return None

    def _fail_processing(self, message: str) -> None:
        self._change_state(AppState.READY)
        self.error_occurred.emit(message)

    def _save_capture(self, transcript: str) -> Capture:
        project_id = self._session.active_project_id

        if project_id is None:
            raise CaptureStorageError("There is no active project.")

        return self._capture_repository.create(project_id, transcript)

    @Slot()
    def load_captures(self) -> None:
        project_id = self._session.active_project_id

        if project_id is None:
            captures = []
        else:
            captures = self._capture_repository.list_by_project(project_id)

        self.captures_changed.emit(captures)
