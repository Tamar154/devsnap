from dataclasses import dataclass, field
from datetime import datetime, timezone
from unittest.mock import Mock

import numpy as np
import pytest

from devsnap.audio_recorder import SAMPLE_RATE
from devsnap.controllers.capture_controller import AppState, CaptureController
from devsnap.entities import (
    Capture,
    Note,
    NotePriority,
    NoteStatus,
    NoteType,
    Project,
)
from devsnap.extraction_models import ExtractedNote
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.note_repository import NoteRepository, NoteStorageError


class FakeRecorder:
    def __init__(self) -> None:
        self.waveform = np.zeros(SAMPLE_RATE, dtype=np.float32)
        self.start_count = 0
        self.stop_count = 0

    def start(self) -> None:
        self.start_count += 1

    def stop(self) -> np.ndarray:
        self.stop_count += 1
        return self.waveform


@dataclass
class CaptureEvents:
    states: list[AppState] = field(default_factory=list)
    transcripts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    storage_errors: list[str] = field(default_factory=list)
    extraction_errors: list[str] = field(default_factory=list)
    waveforms: list[np.ndarray] = field(default_factory=list)
    extraction_requests: list[Capture] = field(default_factory=list)
    saved_notes: list[list[Note]] = field(default_factory=list)
    order: list[str] = field(default_factory=list)

    def on_state(self, state: AppState) -> None:
        self.states.append(state)
        self.order.append(state.name)

    def on_transcript(self, transcript: str) -> None:
        self.transcripts.append(transcript)
        self.order.append("transcript")

    def on_error(self, message: str) -> None:
        self.errors.append(message)
        self.order.append("error")

    def on_storage_error(self, message: str) -> None:
        self.storage_errors.append(message)
        self.order.append("storage_error")

    def on_extraction_error(self, message: str) -> None:
        self.extraction_errors.append(message)
        self.order.append("extraction_error")

    def on_transcription_requested(self, waveform: np.ndarray) -> None:
        self.waveforms.append(waveform)

    def on_extraction_requested(self, capture: Capture) -> None:
        self.extraction_requests.append(capture)
        self.order.append("extraction_requested")

    def on_notes_ready(self, notes: list[Note]) -> None:
        self.saved_notes.append(notes)
        self.order.append("notes")


@pytest.fixture
def recorder() -> FakeRecorder:
    return FakeRecorder()


@pytest.fixture
def repository() -> Mock:
    repository = Mock(spec=CaptureRepository)

    # Return realistic saved entities instead of an unconfigured Mock.
    def create(project_id: int, transcript: str) -> Capture:
        return Capture(
            id=10,
            project_id=project_id,
            transcript=transcript,
            created_at=datetime.now(timezone.utc),
        )

    repository.create.side_effect = create
    return repository


@pytest.fixture
def note_repository() -> Mock:
    return Mock(spec=NoteRepository)


@pytest.fixture(params=[True])
def extraction_enabled(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.fixture
def controller(
    recorder: FakeRecorder,
    repository: Mock,
    note_repository: Mock,
    extraction_enabled: bool,
) -> CaptureController:
    return CaptureController(
        recorder,  # type: ignore[arg-type]
        repository,
        note_repository,
        extraction_enabled=extraction_enabled,
    )


@pytest.fixture
def events(controller: CaptureController) -> CaptureEvents:
    recorded = CaptureEvents()

    controller.state_changed.connect(recorded.on_state)
    controller.transcript_ready.connect(recorded.on_transcript)
    controller.error_occurred.connect(recorded.on_error)
    controller.storage_error_occurred.connect(recorded.on_storage_error)
    controller.extraction_error_occurred.connect(recorded.on_extraction_error)
    controller.transcription_requested.connect(recorded.on_transcription_requested)
    controller.extraction_requested.connect(recorded.on_extraction_requested)
    controller.notes_ready.connect(recorded.on_notes_ready)

    return recorded


def begin_transcription(
    controller: CaptureController,
    project_id: int = 7,
) -> None:
    controller.set_active_project(Project(id=project_id, name="DevSnap"))
    controller.handle_hotkey_pressed()
    controller.handle_hotkey_released()


def begin_extraction(
    controller: CaptureController,
    events: CaptureEvents,
) -> Capture:
    begin_transcription(controller)
    controller.handle_transcription_completed("Add a login test.")
    return events.extraction_requests[-1]


def extracted_note() -> ExtractedNote:
    return ExtractedNote(
        content="Add a login test.",
        type=NoteType.TASK,
        priority=NotePriority.MEDIUM,
    )


def saved_note(capture_id: int) -> Note:
    return Note(
        id=100,
        capture_id=capture_id,
        content="Add a login test.",
        type=NoteType.TASK,
        priority=NotePriority.MEDIUM,
        status=NoteStatus.ACTIVE,
        created_at=datetime.now(timezone.utc),
    )


# Recording


def test_recording_requires_active_project(
    controller: CaptureController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    controller.handle_hotkey_pressed()
    controller.handle_hotkey_released()

    assert recorder.start_count == 0
    assert recorder.stop_count == 0
    assert events.states == []
    assert events.waveforms == []
    assert len(events.errors) == 1
    assert events.errors[0]
    repository.create.assert_not_called()


def test_clearing_active_project_blocks_recording(
    controller: CaptureController,
    recorder: FakeRecorder,
    events: CaptureEvents,
) -> None:
    controller.set_active_project(Project(id=7, name="DevSnap"))
    controller.set_active_project(None)

    controller.handle_hotkey_pressed()

    assert recorder.start_count == 0
    assert len(events.errors) == 1


def test_valid_recording_requests_transcription(
    controller: CaptureController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)

    assert recorder.start_count == 1
    assert recorder.stop_count == 1
    assert events.states == [
        AppState.RECORDING,
        AppState.TRANSCRIBING,
    ]
    assert len(events.waveforms) == 1
    assert events.waveforms[0] is recorder.waveform
    repository.create.assert_not_called()


@pytest.mark.parametrize("sample_count", [0, SAMPLE_RATE // 4])
def test_invalid_audio_returns_to_ready(
    controller: CaptureController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
    sample_count: int,
) -> None:
    recorder.waveform = np.zeros(sample_count, dtype=np.float32)

    begin_transcription(controller)

    assert events.states == [AppState.RECORDING, AppState.READY]
    assert len(events.errors) == 1
    assert events.waveforms == []
    repository.create.assert_not_called()


# Transcription and capture storage


def test_saved_transcript_requests_extraction(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller, project_id=42)
    events.order.clear()

    capture = Capture(
        id=12,
        project_id=42,
        transcript="  Check the login handler.\n",
        created_at=datetime.now(timezone.utc),
    )

    def record_save(project_id: int, transcript: str) -> Capture:
        events.order.append("save")
        return capture

    repository.create.side_effect = record_save

    controller.handle_transcription_completed(capture.transcript)

    repository.create.assert_called_once_with(42, capture.transcript)
    assert events.transcripts == [capture.transcript]
    assert events.extraction_requests == [capture]
    assert events.states[-1] == AppState.EXTRACTING
    assert events.order == [
        "save",
        "transcript",
        "EXTRACTING",
        "extraction_requested",
    ]
    assert events.errors == []
    assert events.storage_errors == []


def test_failed_capture_save_preserves_transcript(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)
    repository.create.side_effect = CaptureStorageError("Save failed")

    controller.handle_transcription_completed("Keep this thought.")

    assert events.transcripts == ["Keep this thought."]
    assert events.states[-1] == AppState.READY
    assert len(events.storage_errors) == 1
    assert "not saved" in events.storage_errors[0].lower()
    assert events.extraction_requests == []
    assert events.errors == []
    repository.mark_extraction_failed.assert_not_called()


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_blank_transcription_is_not_saved(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
    transcript: str,
) -> None:
    begin_transcription(controller)

    controller.handle_transcription_completed(transcript)

    repository.create.assert_not_called()
    assert events.transcripts == []
    assert events.extraction_requests == []
    assert events.states[-1] == AppState.READY
    assert len(events.errors) == 1


def test_missing_project_preserves_transcript_without_saving(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)

    # Defensive case; normal sidebar interaction is disabled here.
    controller.set_active_project(None)
    controller.handle_transcription_completed("Keep this thought.")

    repository.create.assert_not_called()
    assert events.transcripts == ["Keep this thought."]
    assert events.states[-1] == AppState.READY
    assert len(events.storage_errors) == 1
    assert events.extraction_requests == []


def test_transcription_failure_does_not_save(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)

    controller.handle_transcription_failed("Transcription failed.")

    repository.create.assert_not_called()
    assert events.transcripts == []
    assert events.errors == ["Transcription failed."]
    assert events.states[-1] == AppState.READY
    assert events.extraction_requests == []


@pytest.mark.parametrize("extraction_enabled", [False], indirect=True)
def test_disabled_extraction_saves_capture_without_requesting_extraction(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)

    controller.handle_transcription_completed("Keep this thought.")

    repository.create.assert_called_once_with(7, "Keep this thought.")
    repository.mark_extraction_failed.assert_not_called()
    note_repository.save_extraction.assert_not_called()

    assert events.transcripts == ["Keep this thought."]
    assert events.extraction_requests == []
    assert events.states[-1] == AppState.READY
    assert len(events.extraction_errors) == 1
    assert events.storage_errors == []


def test_duplicate_transcription_result_is_ignored(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    begin_transcription(controller)

    controller.handle_transcription_completed("One thought")
    controller.handle_transcription_completed("One thought")

    repository.create.assert_called_once_with(7, "One thought")
    assert len(events.extraction_requests) == 1
    assert events.transcripts == ["One thought"]


# Successful extraction


def test_extraction_success_saves_notes_before_ready(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)
    inputs = [extracted_note()]
    saved = [saved_note(capture.id)]
    events.order.clear()

    def record_save(capture_id: int, extracted_notes: list) -> list[Note]:
        events.order.append("save_notes")
        return saved

    note_repository.save_extraction.side_effect = record_save

    controller.handle_extraction_completed(capture.id, inputs)

    note_repository.save_extraction.assert_called_once_with(capture.id, inputs)
    repository.mark_extraction_failed.assert_not_called()
    assert events.saved_notes == [saved]
    assert events.order == ["save_notes", "READY", "notes"]
    assert events.extraction_errors == []


def test_zero_notes_is_successful(
    controller: CaptureController,
    note_repository: Mock,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)
    note_repository.save_extraction.return_value = []

    controller.handle_extraction_completed(capture.id, [])

    note_repository.save_extraction.assert_called_once_with(capture.id, [])
    repository.mark_extraction_failed.assert_not_called()
    assert events.saved_notes == [[]]
    assert events.states[-1] == AppState.READY
    assert events.extraction_errors == []


# Extraction failures


def test_extraction_failure_marks_capture_failed(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)

    controller.handle_extraction_failed(capture.id, "Groq unavailable")

    repository.mark_extraction_failed.assert_called_once_with(capture.id)
    note_repository.save_extraction.assert_not_called()
    assert events.states[-1] == AppState.READY
    assert events.transcripts == [capture.transcript]
    assert events.saved_notes == []
    assert len(events.extraction_errors) == 1
    assert "Groq unavailable" in events.extraction_errors[0]
    assert events.errors == []


def test_note_save_failure_uses_extraction_failure_path(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)
    note_repository.save_extraction.side_effect = NoteStorageError(
        "Could not save notes"
    )

    controller.handle_extraction_completed(capture.id, [extracted_note()])

    repository.mark_extraction_failed.assert_called_once_with(capture.id)
    assert events.states[-1] == AppState.READY
    assert events.saved_notes == []
    assert events.transcripts == [capture.transcript]
    assert len(events.extraction_errors) == 1
    assert "Could not save notes" in events.extraction_errors[0]


def test_failure_to_update_status_still_returns_to_ready(
    controller: CaptureController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)
    repository.mark_extraction_failed.side_effect = CaptureStorageError(
        "Database unavailable"
    )

    controller.handle_extraction_failed(capture.id, "Extraction failed")

    assert events.states[-1] == AppState.READY
    assert events.transcripts == [capture.transcript]
    assert len(events.extraction_errors) == 1
    assert "Extraction failed" in events.extraction_errors[0]
    assert "status could not be updated" in events.extraction_errors[0]


# State and result guards


def test_results_while_ready_are_ignored(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    controller.handle_transcription_completed("Unexpected transcript")
    controller.handle_extraction_completed(10, [extracted_note()])
    controller.handle_extraction_failed(10, "Unexpected failure")

    repository.create.assert_not_called()
    repository.mark_extraction_failed.assert_not_called()
    note_repository.save_extraction.assert_not_called()
    assert events.order == []


@pytest.mark.parametrize("result_kind", ["success", "failure"])
def test_extraction_result_for_another_capture_is_ignored(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
    result_kind: str,
) -> None:
    capture = begin_extraction(controller, events)
    events.order.clear()

    if result_kind == "success":
        controller.handle_extraction_completed(capture.id + 1, [extracted_note()])
    else:
        controller.handle_extraction_failed(capture.id + 1, "Unrelated failure")

    note_repository.save_extraction.assert_not_called()
    repository.mark_extraction_failed.assert_not_called()
    assert events.order == []
    assert events.states[-1] == AppState.EXTRACTING

    # The correct result is still accepted.
    note_repository.save_extraction.return_value = []
    controller.handle_extraction_completed(capture.id, [])

    assert events.states[-1] == AppState.READY


def test_duplicate_extraction_results_are_ignored(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    capture = begin_extraction(controller, events)
    inputs = [extracted_note()]
    note_repository.save_extraction.return_value = [saved_note(capture.id)]

    controller.handle_extraction_completed(capture.id, inputs)
    controller.handle_extraction_completed(capture.id, inputs)
    controller.handle_extraction_failed(capture.id, "Late failure")

    note_repository.save_extraction.assert_called_once_with(capture.id, inputs)
    repository.mark_extraction_failed.assert_not_called()
    assert len(events.saved_notes) == 1
    assert events.extraction_errors == []


@pytest.mark.parametrize("stage", ["recording", "transcribing", "extracting"])
def test_hotkey_press_is_ignored_while_busy(
    controller: CaptureController,
    recorder: FakeRecorder,
    events: CaptureEvents,
    stage: str,
) -> None:
    controller.set_active_project(Project(id=7, name="DevSnap"))
    controller.handle_hotkey_pressed()

    if stage in ("transcribing", "extracting"):
        controller.handle_hotkey_released()

    if stage == "extracting":
        controller.handle_transcription_completed("A thought")

    states_before = list(events.states)

    controller.handle_hotkey_pressed()

    assert recorder.start_count == 1
    assert events.states == states_before


def test_new_capture_can_complete_after_extraction_failure(
    controller: CaptureController,
    repository: Mock,
    note_repository: Mock,
    events: CaptureEvents,
) -> None:
    first = begin_extraction(controller, events)
    controller.handle_extraction_failed(first.id, "Temporary failure")

    second = Capture(
        id=first.id + 1,
        project_id=7,
        transcript="Second thought",
        created_at=datetime.now(timezone.utc),
    )
    repository.create.side_effect = None
    repository.create.return_value = second
    note_repository.save_extraction.return_value = []

    controller.handle_hotkey_pressed()
    controller.handle_hotkey_released()
    controller.handle_transcription_completed(second.transcript)

    # A delayed reply from the previous capture must not finish this one.
    controller.handle_extraction_completed(first.id, [])
    note_repository.save_extraction.assert_not_called()

    controller.handle_extraction_completed(second.id, [])

    note_repository.save_extraction.assert_called_once_with(second.id, [])
    assert events.extraction_requests == [first, second]
    assert events.states[-1] == AppState.READY
