from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from devsnap.entities import Capture, NoteCategory, NotePriority
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.extraction.note_extractor import (
    NoteExtractor,
    NoteExtractionError,
    ExtractedNote,
)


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
def worker_setup():
    extractor = Mock(spec=NoteExtractor)
    worker = ExtractionWorker(extractor)

    return worker, extractor


def test_worker_emits_completed(worker_setup, capture, extracted_notes):
    worker, extractor = worker_setup

    extractor.extract.return_value = extracted_notes

    completed = Mock()
    failed = Mock()

    worker.completed.connect(completed)
    worker.failed.connect(failed)

    worker.extract(capture)

    extractor.extract.assert_called_once_with(capture.transcript)
    completed.assert_called_once_with(capture.id, extracted_notes)
    failed.assert_not_called()


def test_worker_emits_empty_notes(worker_setup, capture):
    worker, extractor = worker_setup

    extractor.extract.return_value = []

    completed = Mock()
    failed = Mock()

    worker.completed.connect(completed)
    worker.failed.connect(failed)

    worker.extract(capture)

    extractor.extract.assert_called_once_with(capture.transcript)
    completed.assert_called_once_with(capture.id, [])
    failed.assert_not_called()


def test_worker_emits_failed(worker_setup, capture):
    worker, extractor = worker_setup

    extractor.extract.side_effect = NoteExtractionError("API unavailable")

    completed = Mock()
    failed = Mock()

    worker.completed.connect(completed)
    worker.failed.connect(failed)

    worker.extract(capture)

    extractor.extract.assert_called_once_with(capture.transcript)
    failed.assert_called_once_with("API unavailable")
    completed.assert_not_called()


def test_worker_handles_unexpected_exception(worker_setup, capture):
    worker, extractor = worker_setup

    extractor.extract.side_effect = RuntimeError("Unexpected error")

    completed = Mock()
    failed = Mock()

    worker.completed.connect(completed)
    worker.failed.connect(failed)

    worker.extract(capture)

    extractor.extract.assert_called_once_with(capture.transcript)
    failed.assert_called_once_with("Unexpected error")
    completed.assert_not_called()
