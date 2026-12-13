"""
Responsible for connecting components
"""

from devsnap.controllers.processing_controller import ProcessingController
from devsnap.controllers.project_controller import ProjectController
from devsnap.input.hotkey import HotKeyListener
from devsnap.transcription.transcription_worker import TranscriptionWorker
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.ui.main_window import MainWindow
from devsnap.ui.project_sidebar import ProjectSidebar


def connect_capture_flow(
    hotkey: HotKeyListener,
    controller: ProcessingController,
    transcription_worker: TranscriptionWorker,
    extraction_worker: ExtractionWorker,
    window: MainWindow,
) -> None:
    """Connect recording, transcription and capture feedback"""

    # User input: start and stop recording
    hotkey.pressed.connect(controller.start_recording)
    hotkey.released.connect(controller.stop_recording)

    # Background processing: send audio to the worker
    controller.transcription_requested.connect(transcription_worker.transcribe)

    # Background processing: receive transcription results
    transcription_worker.completed.connect(controller.on_transcription_completed)
    transcription_worker.failed.connect(controller.on_transcription_failed)

    # Background processing: send transcript to the note extraction woker
    controller.extraction_requested.connect(extraction_worker.extract)

    # Background processing: receive note extraction results
    extraction_worker.completed.connect(controller.on_extraction_completed)
    extraction_worker.failed.connect(controller.on_extraction_failed)

    # UI feedback: display capture state and results
    controller.state_changed.connect(window.show_state)
    controller.transcript_ready.connect(window.show_transcript)

    # UI feedback: display capture and storage errors
    controller.error_occurred.connect(window.show_error)
    controller.storage_error_occurred.connect(window.show_storage_error)

    # UI feedback: show saved transcripts
    controller.captures_changed.connect(window.show_captures)


def connect_project_flow(
    controller: ProjectController, sidebar: ProjectSidebar, window: MainWindow
) -> None:
    """Connect project management requests and UI updates"""

    # User requests: create, select, rename and delete
    sidebar.project_creation_requested.connect(controller.create_project)
    sidebar.project_selection_requested.connect(controller.select_project)
    sidebar.project_rename_requested.connect(controller.rename_project)
    sidebar.project_deletion_requested.connect(controller.delete_project)

    # UI feedback: refresh the project list
    controller.projects_changed.connect(sidebar.show_projects)

    # UI feedback: reflect the active project
    controller.active_project_changed.connect(sidebar.show_active_project)
    controller.active_project_changed.connect(window.show_active_project)

    # UI feedback: display project management errors
    controller.error_occurred.connect(window.show_project_error)


def connect_project_capture_flow(
    projects: ProjectController, captures: ProcessingController
) -> None:
    projects.active_project_changed.connect(captures.load_captures)
