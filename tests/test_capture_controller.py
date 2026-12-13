from dataclasses import dataclass, field
from unittest.mock import Mock
from datetime import datetime, timezone
import numpy as np
import pytest

from devsnap.audio.audio_recorder import SAMPLE_RATE
from devsnap.controllers.processing_controller import (
    AppState,
    ProcessingController,
)
from devsnap.entities import Project, Capture
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.note_repository import NoteRepository
from devsnap.session_state import SessionState


class FakeRecorder:
    def __init__(self) -> None:
        # One second of audio passes the minimum-duration check.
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
    waveforms: list[np.ndarray] = field(default_factory=list)
    order: list[str] = field(default_factory=list)
    captures: list[list[Capture]] = field(default_factory=list)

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

    def on_transcription_requested(self, waveform: np.ndarray) -> None:
        self.waveforms.append(waveform)

    def on_captures_changed(self, captures: list[Capture]) -> None:
        self.captures.append(captures)


@pytest.fixture
def recorder() -> FakeRecorder:
    return FakeRecorder()


@pytest.fixture
def repository() -> Mock:
    repository = Mock(spec=CaptureRepository)
    repository.list_by_project.return_value = []
    return repository


@pytest.fixture
def controller(
    recorder: FakeRecorder,
    repository: Mock,
    session: SessionState,
) -> ProcessingController:
    return ProcessingController(
        audio_recorder=recorder,  # type: ignore[arg-type]
        capture_repository=repository,
        note_repository=Mock(spec=NoteRepository),
        session=session,
    )


@pytest.fixture
def events(controller: ProcessingController) -> CaptureEvents:
    recorded = CaptureEvents()

    controller.state_changed.connect(recorded.on_state)
    controller.transcript_ready.connect(recorded.on_transcript)
    controller.error_occurred.connect(recorded.on_error)
    controller.storage_error_occurred.connect(recorded.on_storage_error)
    controller.transcription_requested.connect(recorded.on_transcription_requested)
    controller.captures_changed.connect(recorded.on_captures_changed)

    return recorded


def begin_transcription(
    controller: ProcessingController,
    session: SessionState,
    project_id: int = 7,
) -> None:
    session.active_project = Project(
        id=project_id,
        name="DevSnap",
    )
    controller.start_recording()
    controller.stop_recording()


def test_recording_requires_active_project(
    controller: ProcessingController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    controller.start_recording()
    controller.stop_recording()

    assert recorder.start_count == 0
    assert recorder.stop_count == 0
    assert events.states == []
    assert events.waveforms == []
    assert len(events.errors) == 1
    assert events.errors[0]
    repository.create.assert_not_called()


def test_clearing_active_project_blocks_recording(
    controller: ProcessingController,
    recorder: FakeRecorder,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    session.active_project = Project(id=7, name="DevSnap")
    session.active_project = None

    controller.start_recording()

    assert recorder.start_count == 0
    assert len(events.errors) == 1


def test_valid_recording_requests_transcription(
    controller: ProcessingController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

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
def test_invalid_audio_returns_to_ready_without_saving(
    controller: ProcessingController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
    sample_count: int,
    session: SessionState,
) -> None:
    recorder.waveform = np.zeros(sample_count, dtype=np.float32)

    begin_transcription(controller, session)

    assert events.states == [
        AppState.RECORDING,
        AppState.READY,
    ]
    assert len(events.errors) == 1
    assert events.waveforms == []
    repository.create.assert_not_called()


def test_successful_transcription_saves_before_ready(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session, project_id=42)
    events.order.clear()

    def record_save(project_id: int, transcript: str) -> None:
        events.order.append("save")

    repository.create.side_effect = record_save

    controller.on_transcription_completed("  Check the login handler.\n")

    repository.create.assert_called_once_with(
        42,
        "  Check the login handler.\n",
    )
    assert events.transcripts == ["  Check the login handler.\n"]
    assert events.order == ["save", "transcript", "EXTRACTING"]
    assert events.errors == []
    assert events.storage_errors == []


def test_failed_save_preserves_transcript_and_reports_warning(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)
    events.order.clear()

    repository.create.side_effect = CaptureStorageError(
        "Could not save the transcript."
    )

    controller.on_transcription_completed("Keep this thought.")

    repository.create.assert_called_once_with(7, "Keep this thought.")
    assert events.transcripts == ["Keep this thought."]
    assert events.states[-1] == AppState.READY
    assert events.errors == []
    assert len(events.storage_errors) == 1
    assert "not saved" in events.storage_errors[0].lower()
    assert events.order == [
        "transcript",
        "READY",
        "storage_error",
    ]

    repository.list_by_project.assert_not_called()
    assert events.captures == []


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_blank_transcription_is_not_saved(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    transcript: str,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    controller.on_transcription_completed(transcript)

    repository.create.assert_not_called()
    assert events.transcripts == []
    assert events.states[-1] == AppState.READY
    assert len(events.errors) == 1
    assert events.storage_errors == []


def test_missing_project_at_completion_preserves_transcript(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    # Exercise the defensive branch; the disabled sidebar prevents
    # this through normal user interaction.
    session.active_project = None

    controller.on_transcription_completed("Keep this thought.")

    repository.create.assert_not_called()
    assert events.transcripts == ["Keep this thought."]
    assert events.states[-1] == AppState.READY
    assert events.errors == []
    assert len(events.storage_errors) == 1


def test_transcription_failure_does_not_save(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    controller.on_transcription_failed("Transcription failed.")

    repository.create.assert_not_called()
    assert events.transcripts == []
    assert events.errors == ["Transcription failed."]
    assert events.storage_errors == []
    assert events.states[-1] == AppState.READY


def test_completion_while_ready_is_ignored(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
) -> None:
    controller.on_transcription_completed("Unexpected result")

    repository.create.assert_not_called()
    assert events.transcripts == []
    assert events.states == []
    assert events.errors == []
    assert events.storage_errors == []


def test_duplicate_completion_does_not_save_twice(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    controller.on_transcription_completed("One thought")
    controller.on_transcription_completed("One thought")

    repository.create.assert_called_once_with(7, "One thought")
    assert events.transcripts == ["One thought"]


def test_hotkey_is_ignored_during_transcription(
    controller: ProcessingController,
    recorder: FakeRecorder,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    controller.start_recording()
    controller.stop_recording()

    assert recorder.start_count == 1
    assert recorder.stop_count == 1
    assert events.states[-1] == AppState.TRANSCRIBING
    assert len(events.waveforms) == 1


def test_recording_can_resume_after_storage_failure(
    controller: ProcessingController,
    recorder: FakeRecorder,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session)

    repository.create.side_effect = CaptureStorageError("Save failed")

    controller.on_transcription_completed("First thought")

    repository.create.side_effect = None
    repository.create.reset_mock()

    controller.start_recording()
    controller.stop_recording()
    controller.on_transcription_completed("Second thought")

    assert recorder.start_count == 2
    assert recorder.stop_count == 2
    repository.create.assert_called_once_with(7, "Second thought")
    assert events.transcripts == [
        "First thought",
        "Second thought",
    ]
    assert events.states[-1] == AppState.EXTRACTING


def test_load_captures_for_active_project(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    session.active_project = Project(id=7, name="DevSnap")

    captures = [
        Capture(
            id=1,
            project_id=7,
            transcript="First thought",
            created_at=datetime.now(timezone.utc),
        ),
        Capture(
            id=2,
            project_id=7,
            transcript="Second thought",
            created_at=datetime.now(timezone.utc),
        ),
    ]

    repository.list_by_project.return_value = captures

    controller.load_captures()

    repository.list_by_project.assert_called_once_with(7)
    assert events.captures == [captures]


def test_load_captures_without_active_project(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    session.active_project = None

    controller.load_captures()

    repository.list_by_project.assert_not_called()
    assert events.captures == [[]]


def test_successful_transcription_refreshes_captures(
    controller: ProcessingController,
    repository: Mock,
    events: CaptureEvents,
    session: SessionState,
) -> None:
    begin_transcription(controller, session, project_id=7)

    capture = Capture(
        id=1,
        project_id=7,
        transcript="New thought",
        created_at=datetime.now(timezone.utc),
    )

    repository.create.return_value = capture
    repository.list_by_project.return_value = [capture]

    controller.on_transcription_completed("New thought")

    repository.create.assert_called_once_with(7, "New thought")
    repository.list_by_project.assert_called_once_with(7)

    assert events.captures == [[capture]]
    assert events.states[-1] == AppState.EXTRACTING
