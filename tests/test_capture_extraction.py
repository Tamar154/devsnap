from datetime import datetime, timezone
from unittest.mock import Mock

import numpy as np
import pytest

from devsnap.audio.audio_recorder import AudioRecorder, SAMPLE_RATE
from devsnap.controllers.processing_controller import AppState, ProcessingController
from devsnap.controllers.note_controller import NoteController
from devsnap.entities import Capture, Project, NoteCategory, NotePriority
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.extraction.note_extractor import (
    ExtractedNote,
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
from devsnap.wiring import connect_capture_flow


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
        ExtractedNote(
            content="Fix the login validation.",
            category=NoteCategory.BUG,
            priority=NotePriority.HIGH,
        )
    ]


@pytest.fixture
def controller_setup(capture):
    recorder = Mock(spec=AudioRecorder)
    recorder.stop.return_value = np.ones(SAMPLE_RATE)

    capture_repository = Mock(spec=CaptureRepository)
    capture_repository.create.return_value = capture
    capture_repository.list_by_project.return_value = [capture]

    note_repository = Mock(spec=NoteRepository)

    session = SessionState()
    session.active_project = Project(id=1, name="Test project")

    controller = ProcessingController(
        audio_recorder=recorder,
        capture_repository=capture_repository,
        note_repository=note_repository,
        session=session,
    )

    return controller, capture_repository, note_repository


@pytest.fixture
def connected_flow(controller_setup):
    controller, capture_repository, note_repository = controller_setup

    extractor = Mock(spec=NoteExtractor)
    extraction_worker = ExtractionWorker(extractor)

    hotkey = Mock()
    transcription_worker = Mock()
    window = Mock()
    note_controller = Mock(spec=NoteController)

    connect_capture_flow(
        hotkey=hotkey,
        processing_controller=controller,
        note_controller=note_controller,
        transcription_worker=transcription_worker,
        extraction_worker=extraction_worker,
        window=window,
    )

    return controller, extractor, note_repository, extraction_worker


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
    controller.extraction_requested.connect(requested)

    start_extraction(controller, capture)

    capture_repository.create.assert_called_once_with(
        capture.project_id,
        capture.transcript,
    )
    requested.assert_called_once_with(capture)

    assert controller._state is AppState.EXTRACTING


def test_capture_storage_failure_does_not_request_extraction(controller_setup, capture):
    controller, capture_repository, note_repository = controller_setup

    capture_repository.create.side_effect = CaptureStorageError("Database error")

    requested = Mock()
    error = Mock()

    controller.extraction_requested.connect(requested)
    controller.storage_error_occurred.connect(error)

    start_extraction(controller, capture)

    requested.assert_not_called()
    note_repository.create_many.assert_not_called()
    error.assert_called_once()

    assert controller._state is AppState.READY


def test_blank_transcript_does_not_request_extraction(controller_setup):
    controller, capture_repository, note_repository = controller_setup

    requested = Mock()
    controller.extraction_requested.connect(requested)

    start_transcription(controller)
    controller.on_transcription_completed("   ")

    requested.assert_not_called()
    capture_repository.create.assert_not_called()
    note_repository.create_many.assert_not_called()

    assert controller._state is AppState.READY


# ---------------------------------------------------------
# Successful extraction
# ---------------------------------------------------------


def test_successful_extraction_saves_notes(controller_setup, capture, extracted_notes):
    controller, _, note_repository = controller_setup

    start_extraction(controller, capture)
    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    assert controller._state is AppState.READY


def test_empty_extraction_returns_to_ready(controller_setup, capture):
    controller, _, note_repository = controller_setup

    start_extraction(controller, capture)
    controller.on_extraction_completed(capture.id, [])

    note_repository.create_many.assert_called_once_with(
        capture.id,
        [],
    )

    assert controller._state is AppState.READY


# ---------------------------------------------------------
# Error handling
# ---------------------------------------------------------


def test_extraction_failure_returns_to_ready(controller_setup, capture):
    controller, _, note_repository = controller_setup

    error = Mock()
    controller.error_occurred.connect(error)

    start_extraction(controller, capture)
    controller.on_extraction_failed("API unavailable")

    note_repository.create_many.assert_not_called()
    error.assert_called_once()

    assert "API unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY


def test_note_storage_failure_returns_to_ready(
    controller_setup, capture, extracted_notes
):
    controller, _, note_repository = controller_setup

    note_repository.create_many.side_effect = NoteStorageError("Failed to save notes")

    error = Mock()
    controller.error_occurred.connect(error)

    start_extraction(controller, capture)
    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )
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

    if state is AppState.RECORDING:
        controller.start_recording()
    elif state is AppState.TRANSCRIBING:
        start_transcription(controller)

    controller.on_extraction_completed(capture.id, extracted_notes)

    note_repository.create_many.assert_not_called()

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
    controller.error_occurred.connect(error)

    controller.on_extraction_failed("Unexpected failure")

    error.assert_not_called()

    assert controller._state is state


def test_new_recording_ignored_during_extraction(controller_setup, capture):
    controller, _, _ = controller_setup

    start_extraction(controller, capture)

    controller._recorder.start.reset_mock()

    controller.start_recording()

    controller._recorder.start.assert_not_called()

    assert controller._state is AppState.EXTRACTING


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


def test_connected_extraction_flow(connected_flow, capture, extracted_notes):
    controller, extractor, note_repository, worker = connected_flow

    extractor.extract.return_value = extracted_notes

    states = []
    controller.state_changed.connect(states.append)

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    extractor.extract.assert_called_once_with(capture.transcript)

    note_repository.create_many.assert_called_once_with(
        capture.id,
        extracted_notes,
    )

    assert states == [
        AppState.RECORDING,
        AppState.TRANSCRIBING,
        AppState.EXTRACTING,
        AppState.READY,
    ]
    assert controller._state is AppState.READY


def test_connected_extraction_failure(connected_flow, capture):
    controller, extractor, note_repository, worker = connected_flow

    extractor.extract.side_effect = NoteExtractionError("API unavailable")

    error = Mock()
    controller.error_occurred.connect(error)

    start_transcription(controller)
    controller.on_transcription_completed(capture.transcript)

    extractor.extract.assert_called_once_with(capture.transcript)
    note_repository.create_many.assert_not_called()

    error.assert_called_once()

    assert "API unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY


def test_connected_note_storage_failure(connected_flow, capture, extracted_notes):
    controller, extractor, note_repository, worker = connected_flow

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

    error.assert_called_once()

    assert "Database unavailable" in error.call_args.args[0]
    assert controller._state is AppState.READY
