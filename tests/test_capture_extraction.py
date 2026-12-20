from datetime import datetime, timezone
from unittest.mock import Mock, call

import numpy as np
import pytest

from devsnap.audio.audio_recorder import AudioRecorder, SAMPLE_RATE
from devsnap.controllers.processing_controller import (
    AppState,
    ProcessingController,
)
from devsnap.controllers.note_controller import NoteController
from devsnap.entities import (
    Capture,
    Project,
    Note,
    NoteDraft,
    NoteCategory,
    NotePriority,
)
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.extraction.note_extractor import (
    NoteExtractor,
    NoteExtractionError,
)
from devsnap.repositories.capture_repository import (
    CaptureRepository,
    CaptureStorageError,
)
from devsnap.repositories.note_repository import (
    NoteRepository,
    NoteStorageError,
)
from devsnap.session_state import SessionState
from devsnap.wiring import connect_processing_flow, connect_note_flow


@pytest.fixture
def capture():
    return Capture(
        id=1,
        project_id=1,
        transcript="Fix the login validation.",
        created_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def extracted_notes():
    return [
        NoteDraft(
            content="Fix the login validation.",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        )
    ]


@pytest.fixture
def persisted_notes(capture, extracted_notes):
    return [
        Note(
            id=1,
            capture_id=capture.id,
            content=extracted_notes[0].content,
            category=extracted_notes[0].category,
            priority=extracted_notes[0].priority,
            is_done=False,
            created_at=datetime.now(timezone.utc),
        )
    ]


@pytest.fixture
def session(capture):
    return SessionState(
        active_project=Project(
            id=capture.project_id,
            name="Test project",
        )
    )


@pytest.fixture
def controller_setup(capture, session):
    recorder = Mock(spec=AudioRecorder)
    recorder.stop.return_value = np.ones(SAMPLE_RATE)

    capture_repository = Mock(spec=CaptureRepository)
    capture_repository.create.return_value = capture

    note_repository = Mock(spec=NoteRepository)
    note_repository.list_notes.return_value = []
    note_repository.get_category_counts.return_value = {
        category: 0 for category in NoteCategory
    }
    note_repository.get_priority_counts.return_value = {
        priority: 0 for priority in NotePriority
    }

    controller = ProcessingController(
        audio_recorder=recorder,
        capture_repository=capture_repository,
        note_repository=note_repository,
        session=session,
    )

    return controller, capture_repository, note_repository


@pytest.fixture
def connected_flow(controller_setup, session):
    controller, _, note_repository = controller_setup

    extractor = Mock(spec=NoteExtractor)
    extraction_worker = ExtractionWorker(extractor)

    note_controller = NoteController(note_repository, session)

    hotkey = Mock()
    transcription_worker = Mock()
    window = Mock()

    connect_processing_flow(
        hotkey=hotkey,
        processing_controller=controller,
        note_controller=note_controller,
        transcription_worker=transcription_worker,
        extraction_worker=extraction_worker,
        window=window,
    )

    connect_note_flow(
        controller=note_controller,
        window=window,
    )

    return (
        controller,
        extractor,
        note_repository,
        extraction_worker,
        note_controller,
        window,
    )


def start_transcription(controller):
    controller.start_recording()
    controller.stop_recording()


def start_extraction(controller, capture):
    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)


# ---------------------------------------------------------
# Transcription-to-extraction transition
# ---------------------------------------------------------


def test_transcription_requests_extraction(controller_setup, capture):
    controller, capture_repository, _ = controller_setup

    requested = Mock()
    saved = Mock()

    controller.extraction_requested.connect(requested)
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)

    capture_repository.create.assert_called_once_with(
        capture.project_id,
        capture.transcript,
    )

    requested.assert_called_once_with(capture)
    saved.assert_not_called()

    assert controller._state is AppState.EXTRACTING


def test_capture_storage_failure_does_not_request_extraction(controller_setup, capture):
    controller, capture_repository, note_repository = controller_setup

    capture_repository.create.side_effect = CaptureStorageError("Database error")

    requested = Mock()
    error = Mock()
    saved = Mock()

    controller.extraction_requested.connect(requested)
    controller.storage_error_occurred.connect(error)
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)

    requested.assert_not_called()
    note_repository.create_many.assert_not_called()
    saved.assert_not_called()
    error.assert_called_once()

    assert controller._state is AppState.READY


def test_blank_transcript_does_not_request_extraction(controller_setup):
    controller, capture_repository, note_repository = controller_setup

    requested = Mock()
    saved = Mock()

    controller.extraction_requested.connect(requested)
    controller.notes_saved.connect(saved)

    start_transcription(controller)
    controller.on_transcription_completed("   ")

    requested.assert_not_called()
    capture_repository.create.assert_not_called()
    note_repository.create_many.assert_not_called()
    saved.assert_not_called()

    assert controller._state is AppState.READY


# ---------------------------------------------------------
# Successful extraction
# ---------------------------------------------------------


def test_successful_extraction_saves_notes(controller_setup, capture, extracted_notes):
    controller, _, note_repository = controller_setup

    saved = Mock()
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)

    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    saved.assert_called_once_with()

    assert controller._state is AppState.READY


def test_empty_extraction_returns_to_ready(controller_setup, capture):
    controller, _, note_repository = controller_setup

    saved = Mock()
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)
    controller.on_extraction_completed(capture.id, [])

    note_repository.create_many.assert_called_once_with(
        capture.id,
        [],
    )

    saved.assert_called_once_with()

    assert controller._state is AppState.READY


def test_notes_saved_emitted_after_persistence(
    controller_setup, capture, extracted_notes, persisted_notes
):
    controller, _, note_repository = controller_setup

    order = []

    def save_notes(capture_id, notes):
        order.append("save")
        return persisted_notes

    note_repository.create_many.side_effect = save_notes

    controller.notes_saved.connect(lambda: order.append("notes_saved"))

    start_extraction(controller, capture)

    controller.on_extraction_completed(capture.id, extracted_notes)

    assert order == ["save", "notes_saved"]


# ---------------------------------------------------------
# Error handling
# ---------------------------------------------------------


def test_extraction_failure_returns_to_ready(controller_setup, capture):
    controller, _, note_repository = controller_setup

    error = Mock()
    saved = Mock()

    controller.error_occurred.connect(error)
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)
    controller.on_extraction_failed("API unavailable")

    note_repository.create_many.assert_not_called()
    saved.assert_not_called()
    error.assert_called_once()

    assert "API unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY


def test_note_storage_failure_returns_to_ready(
    controller_setup, capture, extracted_notes
):
    controller, _, note_repository = controller_setup

    note_repository.create_many.side_effect = NoteStorageError("Failed to save notes")

    error = Mock()
    saved = Mock()

    controller.error_occurred.connect(error)
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)

    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    saved.assert_not_called()
    error.assert_called_once()

    assert "Failed to save notes" in error.call_args.args[0]
    assert controller._state is AppState.READY


# ---------------------------------------------------------
# State guards
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "state",
    [
        AppState.READY,
        AppState.RECORDING,
        AppState.TRANSCRIBING,
    ],
)
def test_extraction_completion_ignored_outside_extracting(
    controller_setup, capture, extracted_notes, state
):
    controller, _, note_repository = controller_setup

    saved = Mock()
    controller.notes_saved.connect(saved)

    if state is AppState.RECORDING:
        controller.start_recording()
    elif state is AppState.TRANSCRIBING:
        start_transcription(controller)

    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_not_called()
    saved.assert_not_called()

    assert controller._state is state


@pytest.mark.parametrize(
    "state",
    [
        AppState.READY,
        AppState.RECORDING,
        AppState.TRANSCRIBING,
    ],
)
def test_extraction_failure_ignored_outside_extracting(controller_setup, state):
    controller, _, _ = controller_setup

    if state is AppState.RECORDING:
        controller.start_recording()
    elif state is AppState.TRANSCRIBING:
        start_transcription(controller)

    error = Mock()
    saved = Mock()

    controller.error_occurred.connect(error)
    controller.notes_saved.connect(saved)

    controller.on_extraction_failed("Unexpected failure")

    error.assert_not_called()
    saved.assert_not_called()

    assert controller._state is state


def test_new_recording_ignored_during_extraction(controller_setup, capture):
    controller, _, _ = controller_setup

    start_extraction(controller, capture)

    controller._recorder.start.reset_mock()

    controller.start_recording()

    controller._recorder.start.assert_not_called()

    assert controller._state is AppState.EXTRACTING


def test_duplicate_extraction_completion_does_not_save_twice(
    controller_setup, capture, extracted_notes
):
    controller, _, note_repository = controller_setup

    saved = Mock()
    controller.notes_saved.connect(saved)

    start_extraction(controller, capture)

    controller.on_extraction_completed(capture.id, extracted_notes)

    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    saved.assert_called_once_with()

    assert controller._state is AppState.READY


def test_successful_processing_state_sequence(
    controller_setup, capture, extracted_notes
):
    controller, _, _ = controller_setup

    states = []
    controller.state_changed.connect(states.append)

    start_extraction(controller, capture)

    controller.on_extraction_completed(capture.id, extracted_notes)

    assert states == [
        AppState.RECORDING,
        AppState.TRANSCRIBING,
        AppState.EXTRACTING,
        AppState.READY,
    ]


# ---------------------------------------------------------
# Signal wiring integration
# ---------------------------------------------------------


def test_connected_extraction_flow(
    connected_flow, capture, extracted_notes, persisted_notes
):
    (
        controller,
        extractor,
        note_repository,
        worker,
        note_controller,
        window,
    ) = connected_flow

    extractor.extract.return_value = extracted_notes
    note_repository.create_many.return_value = persisted_notes

    note_repository.list_notes.return_value = persisted_notes

    states = []
    controller.state_changed.connect(states.append)

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    extractor.extract.assert_called_once_with(capture.transcript)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    note_repository.list_notes.assert_called_once_with(
        capture.project_id,
        category=None,
        priority=None,
        show_done=False,
    )

    window.show_notes.assert_called_once_with(persisted_notes)

    assert states == [
        AppState.RECORDING,
        AppState.TRANSCRIBING,
        AppState.EXTRACTING,
        AppState.READY,
    ]

    assert controller._state is AppState.READY


def test_connected_extraction_failure(connected_flow, capture):
    (
        controller,
        extractor,
        note_repository,
        worker,
        note_controller,
        window,
    ) = connected_flow

    extractor.extract.side_effect = NoteExtractionError("API unavailable")

    error = Mock()
    controller.error_occurred.connect(error)

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    extractor.extract.assert_called_once_with(capture.transcript)

    note_repository.create_many.assert_not_called()
    note_repository.list_notes.assert_not_called()

    window.show_notes.assert_not_called()
    error.assert_called_once()

    assert "API unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY


def test_connected_note_storage_failure(connected_flow, capture, extracted_notes):
    (
        controller,
        extractor,
        note_repository,
        worker,
        note_controller,
        window,
    ) = connected_flow

    extractor.extract.return_value = extracted_notes

    note_repository.create_many.side_effect = NoteStorageError("Database unavailable")

    error = Mock()
    controller.error_occurred.connect(error)

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    note_repository.list_notes.assert_not_called()

    window.show_notes.assert_not_called()
    error.assert_called_once()

    assert "Database unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY


# ---------------------------------------------------------
# Note display refresh
# ---------------------------------------------------------


def test_successful_extraction_refreshes_all_project_notes(
    connected_flow, capture, extracted_notes, persisted_notes
):
    (
        controller,
        extractor,
        note_repository,
        worker,
        note_controller,
        window,
    ) = connected_flow

    existing_note = Note(
        id=2,
        capture_id=2,
        content="Add dark mode",
        category=NoteCategory.IDEA,
        priority=NotePriority.LOW,
        is_done=False,
        created_at=datetime.now(timezone.utc),
    )

    all_notes = [
        *persisted_notes,
        existing_note,
    ]

    extractor.extract.return_value = extracted_notes

    note_repository.create_many.return_value = persisted_notes
    note_repository.list_notes.return_value = all_notes

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    assert note_repository.method_calls == [
        call.create_many(capture.id, extracted_notes),
        call.list_notes(
            capture.project_id,
            category=None,
            priority=None,
            show_done=False,
        ),
        call.get_category_counts(capture.project_id, show_done=False),
        call.get_priority_counts(capture.project_id, category=None, show_done=False),
    ]

    window.show_notes.assert_called_once_with(all_notes)

    assert controller._state is AppState.READY


def test_empty_extraction_preserves_existing_displayed_notes(connected_flow, capture):
    (
        controller,
        extractor,
        note_repository,
        worker,
        note_controller,
        window,
    ) = connected_flow

    existing_notes = [
        Note(
            id=1,
            capture_id=2,
            content="Previously saved note",
            category=NoteCategory.IDEA,
            priority=NotePriority.LOW,
            is_done=False,
            created_at=datetime.now(timezone.utc),
        )
    ]

    extractor.extract.return_value = []

    note_repository.create_many.return_value = []
    note_repository.list_notes.return_value = existing_notes

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    note_repository.create_many.assert_called_once_with(capture.id, [])

    note_repository.list_notes.assert_called_once_with(
        capture.project_id,
        category=None,
        priority=None,
        show_done=False,
    )

    window.show_notes.assert_called_once_with(existing_notes)

    assert controller._state is AppState.READY
