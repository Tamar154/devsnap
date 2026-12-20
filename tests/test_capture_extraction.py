from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from unittest.mock import Mock, patch
from typing import cast
import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal

from devsnap.input.hotkey import HotKeyListener
from devsnap.audio.audio_recorder import AudioRecorder, SAMPLE_RATE
from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.processing_controller import AppState, ProcessingController
from devsnap.entities import (
    Capture,
    Note,
    NoteCategory,
    NoteDraft,
    NotePriority,
    Project,
)
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.extraction.note_extractor import NoteExtractionError, NoteExtractor
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.note_repository import NoteRepository
from devsnap.repositories.project_repository import ProjectRepository
from devsnap.session_state import SessionState
from devsnap.storage.database import Database
from devsnap.transcription.transcriber import Transcriber
from devsnap.transcription.transcription_worker import TranscriptionWorker
from devsnap.wiring import connect_note_flow, connect_processing_flow

TRANSCRIPT = "Fix the login validation."
SUCCESS_STATES = [
    AppState.RECORDING,
    AppState.TRANSCRIBING,
    AppState.EXTRACTING,
    AppState.READY,
]


@dataclass
class ProcessingEvents:
    states: list[AppState] = field(default_factory=list)
    transcripts: list[str] = field(default_factory=list)
    requests: list[Capture] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    storage_errors: list[str] = field(default_factory=list)
    saved_snapshots: list[list[Note]] = field(default_factory=list)
    saved_in_transaction: list[bool] = field(default_factory=list)


@dataclass
class Pipeline:
    controller: ProcessingController
    project: Project
    session: SessionState
    captures: CaptureRepository
    notes: NoteRepository
    recorder: Mock
    events: ProcessingEvents

    def start_transcription(self) -> None:
        self.controller.start_recording()
        self.controller.stop_recording()

    def start_extraction(self) -> Capture:
        self.start_transcription()
        self.controller.on_transcription_completed(TRANSCRIPT)
        return self.events.requests[-1]

    def saved_captures(self) -> list[Capture]:
        return self.captures.list_by_project(self.project.id)

    def saved_notes(self) -> list[Note]:
        return self.notes.list_notes(self.project.id, show_done=True)


class FakeHotkey(QObject):
    pressed = Signal()
    released = Signal()


@dataclass
class ConnectedFlow:
    pipeline: Pipeline
    hotkey: FakeHotkey
    transcriber: Mock
    extractor: Mock
    window: Mock
    transcription_worker: TranscriptionWorker
    extraction_worker: ExtractionWorker
    note_controller: NoteController

    def record(self) -> None:
        self.hotkey.pressed.emit()
        self.hotkey.released.emit()


@pytest.fixture
def database() -> Iterator[Database]:
    db = Database(":memory:")
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def extracted_notes() -> list[NoteDraft]:
    return [
        NoteDraft("Fix the login validation.", NoteCategory.BUG, NotePriority.HIGH),
        NoteDraft("Write regression tests.", NoteCategory.TASK, NotePriority.MEDIUM),
    ]


@pytest.fixture
def pipeline(database) -> Pipeline:
    project = ProjectRepository(database.connection).create("Test project")
    session = SessionState(active_project=project)
    captures = CaptureRepository(database.connection)
    notes = NoteRepository(database.connection)

    recorder = Mock(spec=AudioRecorder)
    recorder.stop.return_value = np.ones(SAMPLE_RATE, dtype=np.float32)

    controller = ProcessingController(recorder, captures, notes, session)

    events = ProcessingEvents()
    controller.state_changed.connect(events.states.append)
    controller.transcript_ready.connect(events.transcripts.append)
    controller.extraction_requested.connect(events.requests.append)
    controller.error_occurred.connect(events.errors.append)
    controller.storage_error_occurred.connect(events.storage_errors.append)

    # Read the real database at emission time: the notification must arrive
    # only after notes have been persisted.
    def record_saved() -> None:
        events.saved_snapshots.append(notes.list_notes(project.id, show_done=True))
        events.saved_in_transaction.append(database.connection.in_transaction)

    controller.notes_saved.connect(record_saved)

    return Pipeline(controller, project, session, captures, notes, recorder, events)


@pytest.fixture
def connected_flow(pipeline, extracted_notes) -> ConnectedFlow:
    hotkey = FakeHotkey()

    transcriber = Mock(spec=Transcriber)
    transcriber.transcribe.return_value = TRANSCRIPT
    transcription_worker = TranscriptionWorker(transcriber)

    extractor = Mock(spec=NoteExtractor)
    extractor.extract.return_value = extracted_notes
    extraction_worker = ExtractionWorker(extractor)

    note_controller = NoteController(pipeline.notes, pipeline.session)
    window = Mock()

    connect_processing_flow(
        hotkey=cast(HotKeyListener, hotkey),
        processing_controller=pipeline.controller,
        note_controller=note_controller,
        transcription_worker=transcription_worker,
        extraction_worker=extraction_worker,
        window=window,
    )
    connect_note_flow(note_controller, window)

    # Keep all QObject instances alive for the duration of the test.
    return ConnectedFlow(
        pipeline,
        hotkey,
        transcriber,
        extractor,
        window,
        transcription_worker,
        extraction_worker,
        note_controller,
    )


@pytest.fixture
def existing_note(pipeline) -> Note:
    capture = pipeline.captures.create(pipeline.project.id, "Earlier thought")
    return pipeline.notes.create_many(
        capture.id,
        [NoteDraft("Add dark mode", NoteCategory.IDEA, NotePriority.LOW)],
    )[0]


def assert_saved_drafts(
    saved: list[Note], capture: Capture, expected: list[NoteDraft]
) -> None:
    # Compare the saved payloads, not a mock's create_many call or generated IDs.
    assert len(saved) == len(expected)
    assert all(note.capture_id == capture.id for note in saved)
    assert all(note.is_done is False for note in saved)
    assert len({note.id for note in saved}) == len(expected)
    assert [
        NoteDraft(note.content, note.category, note.priority)
        for note in sorted(saved, key=lambda note: note.id)
    ] == expected


def assert_refreshed_view(window, expected: list[Note]) -> None:
    ordered = sorted(
        expected, key=lambda note: (note.created_at, note.id), reverse=True
    )
    categories = Counter(note.category for note in expected)
    priorities = Counter(note.priority for note in expected)

    window.show_notes.assert_called_once_with(ordered)
    window.show_category_counts.assert_called_once_with(
        {category: categories[category] for category in NoteCategory}
    )
    window.show_priority_counts.assert_called_once_with(
        {priority: priorities[priority] for priority in NotePriority}
    )


def assert_no_refresh(window) -> None:
    window.show_notes.assert_not_called()
    window.show_category_counts.assert_not_called()
    window.show_priority_counts.assert_not_called()


# Transcription-to-extraction transition


def test_transcription_requests_extraction_after_saving_capture(pipeline):
    pending = pipeline.start_extraction()

    assert pending.project_id == pipeline.project.id
    assert pending.transcript == TRANSCRIPT
    assert pipeline.saved_captures() == [pending]
    assert pipeline.saved_notes() == []
    assert pipeline.events.requests == [pending]
    assert pipeline.events.transcripts == [TRANSCRIPT]
    assert pipeline.events.saved_snapshots == []
    assert pipeline.events.states == SUCCESS_STATES[:-1]


def test_capture_storage_failure_does_not_request_extraction(pipeline):
    with patch.object(
        pipeline.captures, "create", side_effect=CaptureStorageError("Database error")
    ):
        pipeline.start_transcription()
        pipeline.controller.on_transcription_completed(TRANSCRIPT)

    events = pipeline.events
    assert pipeline.saved_captures() == []
    assert pipeline.saved_notes() == []
    assert events.requests == []
    assert events.saved_snapshots == []
    assert events.transcripts == [TRANSCRIPT]
    assert len(events.storage_errors) == 1
    assert "Database error" in events.storage_errors[0]
    assert events.states == [AppState.RECORDING, AppState.TRANSCRIBING, AppState.READY]


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_blank_transcript_does_not_request_extraction(pipeline, transcript):
    pipeline.start_transcription()
    pipeline.controller.on_transcription_completed(transcript)

    assert pipeline.saved_captures() == []
    assert pipeline.saved_notes() == []
    assert pipeline.events.requests == []
    assert pipeline.events.saved_snapshots == []
    assert pipeline.events.errors == ["No speech was recognized."]
    assert pipeline.events.states[-1] is AppState.READY


# Successful extraction


@pytest.mark.parametrize("empty", [False, True])
def test_extraction_completion_saves_before_notifying(pipeline, extracted_notes, empty):
    capture = pipeline.start_extraction()
    drafts = [] if empty else extracted_notes

    pipeline.controller.on_extraction_completed(capture.id, drafts)

    saved = pipeline.saved_notes()
    assert_saved_drafts(saved, capture, drafts)
    assert pipeline.saved_captures() == [capture]
    assert pipeline.events.saved_snapshots == [saved]
    assert pipeline.events.saved_in_transaction == [False]
    assert pipeline.events.states == SUCCESS_STATES
    assert pipeline.events.errors == []


# State guards


@pytest.mark.parametrize(
    "state", [AppState.READY, AppState.RECORDING, AppState.TRANSCRIBING]
)
@pytest.mark.parametrize("completion", [False, True])
def test_extraction_result_ignored_outside_extracting(
    pipeline, extracted_notes, state, completion
):
    # A valid persisted capture makes an accidental write possible; the state
    # guard, not a foreign-key failure, must prevent it.
    existing_capture = pipeline.captures.create(pipeline.project.id, "Earlier thought")
    if state is AppState.RECORDING:
        pipeline.controller.start_recording()
    elif state is AppState.TRANSCRIBING:
        pipeline.start_transcription()
    prior_states = list(pipeline.events.states)

    if completion:
        pipeline.controller.on_extraction_completed(
            existing_capture.id, extracted_notes
        )
    else:
        pipeline.controller.on_extraction_failed("Unexpected failure")

    assert pipeline.events.states == prior_states
    assert pipeline.events.saved_snapshots == []
    assert pipeline.events.errors == []
    assert pipeline.saved_notes() == []
    assert pipeline.saved_captures() == [existing_capture]

    # The ignored result must not silently change the controller's state.
    # Confirm the next valid action still advances the original flow.
    if state is AppState.READY:
        pipeline.controller.start_recording()
        assert pipeline.events.states == [AppState.RECORDING]
    elif state is AppState.RECORDING:
        pipeline.controller.stop_recording()
        assert pipeline.events.states == [*prior_states, AppState.TRANSCRIBING]
    else:
        pipeline.controller.on_transcription_completed(TRANSCRIPT)
        assert pipeline.events.states == [*prior_states, AppState.EXTRACTING]
        assert len(pipeline.events.requests) == 1


def test_new_recording_ignored_during_extraction(pipeline):
    pipeline.start_extraction()

    pipeline.controller.start_recording()

    pipeline.recorder.start.assert_called_once()
    assert pipeline.events.states == SUCCESS_STATES[:-1]


def test_duplicate_extraction_completion_does_not_save_twice(pipeline, extracted_notes):
    capture = pipeline.start_extraction()

    pipeline.controller.on_extraction_completed(capture.id, extracted_notes)
    pipeline.controller.on_extraction_completed(capture.id, extracted_notes)

    saved = pipeline.saved_notes()
    assert_saved_drafts(saved, capture, extracted_notes)
    assert pipeline.events.saved_snapshots == [saved]
    assert pipeline.events.saved_in_transaction == [False]
    assert pipeline.events.states == SUCCESS_STATES


# Connected processing flow


@pytest.mark.parametrize("empty", [False, True])
def test_connected_extraction_preserves_and_refreshes_project_notes(
    connected_flow, existing_note, extracted_notes, database, empty
):
    flow = connected_flow
    pipeline = flow.pipeline

    # Another project's note must never appear in the refreshed list or counts.
    other_project = ProjectRepository(database.connection).create("Other project")
    other_capture = pipeline.captures.create(other_project.id, "Other thought")
    other_notes = pipeline.notes.create_many(
        other_capture.id,
        [NoteDraft("Another bug", NoteCategory.BUG, NotePriority.HIGH)],
    )

    drafts = [] if empty else extracted_notes
    flow.extractor.extract.return_value = drafts

    flow.record()

    flow.transcriber.transcribe.assert_called_once()
    np.testing.assert_array_equal(
        flow.transcriber.transcribe.call_args.kwargs["audio"],
        pipeline.recorder.stop.return_value,
    )
    flow.extractor.extract.assert_called_once_with(TRANSCRIPT)
    new_capture, earlier_capture = pipeline.saved_captures()
    assert earlier_capture.id == existing_note.capture_id
    assert new_capture.transcript == TRANSCRIPT

    saved = pipeline.saved_notes()
    assert existing_note in saved
    new_notes = [note for note in saved if note.capture_id == new_capture.id]
    assert_saved_drafts(new_notes, new_capture, drafts)
    assert set(saved) == {existing_note, *new_notes}
    assert pipeline.notes.list_notes(other_project.id) == other_notes

    assert_refreshed_view(flow.window, [existing_note, *new_notes])
    flow.window.show_transcript.assert_called_once_with(TRANSCRIPT)
    assert pipeline.events.saved_snapshots == [saved]
    assert pipeline.events.saved_in_transaction == [False]
    assert pipeline.events.states == SUCCESS_STATES


def test_connected_extraction_respects_selected_filters(
    connected_flow, existing_note, extracted_notes
):
    flow = connected_flow
    pipeline = flow.pipeline
    flow.note_controller.set_category(NoteCategory.BUG)
    flow.note_controller.set_priority(NotePriority.HIGH)
    flow.window.reset_mock()

    flow.record()

    saved = pipeline.saved_notes()
    new_capture = pipeline.saved_captures()[0]
    new_notes = [note for note in saved if note.capture_id == new_capture.id]
    assert_saved_drafts(new_notes, new_capture, extracted_notes)
    assert existing_note in saved
    bug = next(note for note in new_notes if note.category is NoteCategory.BUG)

    flow.window.show_notes.assert_called_once_with([bug])
    flow.window.show_category_counts.assert_called_once_with(
        {
            category: int(
                category in (NoteCategory.BUG, NoteCategory.TASK, NoteCategory.IDEA)
            )
            for category in NoteCategory
        }
    )
    flow.window.show_priority_counts.assert_called_once_with(
        {priority: int(priority is NotePriority.HIGH) for priority in NotePriority}
    )
    assert pipeline.events.states == SUCCESS_STATES


def test_connected_transcription_failure_does_not_extract_or_save(connected_flow):
    flow = connected_flow
    pipeline = flow.pipeline
    flow.transcriber.transcribe.side_effect = RuntimeError("Transcription failed")

    flow.record()

    assert pipeline.saved_captures() == []
    assert pipeline.saved_notes() == []
    flow.extractor.extract.assert_not_called()
    assert pipeline.events.requests == []
    assert pipeline.events.saved_snapshots == []
    assert pipeline.events.errors == ["Transcription failed"]
    assert pipeline.events.states == [
        AppState.RECORDING,
        AppState.TRANSCRIBING,
        AppState.READY,
    ]
    assert_no_refresh(flow.window)
    flow.window.show_error.assert_called_once_with("Transcription failed")


# Failures: the transcript stays saved, notes stay unchanged and recording can
# resume. Trigger a failure on the SECOND insertion to verify batch rollback.


@pytest.mark.parametrize("failure", ["extraction", "storage"])
def test_extraction_failure_preserves_transcript_and_recovers(
    connected_flow, existing_note, extracted_notes, database, failure
):
    flow = connected_flow
    pipeline = flow.pipeline

    if failure == "storage":
        database.connection.execute("""
            CREATE TRIGGER reject_second_note
            BEFORE INSERT ON notes
            WHEN NEW.content = 'Write regression tests.'
            BEGIN
                SELECT RAISE(ABORT, 'Simulated note storage failure');
            END
        """)
        database.connection.commit()
        expected_error = "notes could not be saved"
    else:
        flow.extractor.extract.side_effect = NoteExtractionError("API unavailable")
        expected_error = "API unavailable"

    flow.record()

    saved_captures = pipeline.saved_captures()
    assert len(saved_captures) == 2
    assert saved_captures[0].transcript == TRANSCRIPT
    assert pipeline.saved_notes() == [existing_note]
    assert not database.connection.in_transaction
    assert pipeline.events.saved_snapshots == []
    assert len(pipeline.events.errors) == 1
    assert expected_error in pipeline.events.errors[0]
    assert pipeline.events.states == SUCCESS_STATES
    assert_no_refresh(flow.window)
    flow.window.show_error.assert_called_once_with(pipeline.events.errors[0])

    # Restore the boundary and retry through the complete connected flow.
    if failure == "storage":
        database.connection.execute("DROP TRIGGER reject_second_note")
        database.connection.commit()
    else:
        flow.extractor.extract.side_effect = None

    flow.record()

    assert len(pipeline.saved_captures()) == 3
    new_capture = pipeline.saved_captures()[0]
    new_notes = [
        note for note in pipeline.saved_notes() if note.capture_id == new_capture.id
    ]
    assert_saved_drafts(new_notes, new_capture, extracted_notes)
    assert_refreshed_view(flow.window, [existing_note, *new_notes])
    assert len(pipeline.events.errors) == 1
    assert pipeline.events.states == SUCCESS_STATES * 2
    assert pipeline.events.saved_snapshots == [pipeline.saved_notes()]
    assert pipeline.events.saved_in_transaction == [False]
