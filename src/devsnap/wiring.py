"""
Responsible for connecting components
"""

from devsnap.controllers.note_controller import NoteController
from devsnap.controllers.processing_controller import ProcessingController
from devsnap.controllers.project_controller import ProjectController
from devsnap.input.hotkey import HotKeyListener
from devsnap.transcription.transcription_worker import TranscriptionWorker
from devsnap.extraction.extraction_worker import ExtractionWorker
from devsnap.ui.main_window import MainWindow
from devsnap.ui.project_sidebar import ProjectSidebar


def connect_processing_flow(
    hotkey: HotKeyListener,
    processing_controller: ProcessingController,
    note_controller: NoteController,
    transcription_worker: TranscriptionWorker,
    extraction_worker: ExtractionWorker,
    window: MainWindow,
) -> None:
    """Connect recording, transcription and capture feedback"""

    # User input: start and stop recording
    hotkey.pressed.connect(processing_controller.start_recording)
    hotkey.released.connect(processing_controller.stop_recording)

    # Background processing: send audio to the worker
    processing_controller.transcription_requested.connect(
        transcription_worker.transcribe
    )

    # Background processing: receive transcription results
    transcription_worker.completed.connect(
        processing_controller.on_transcription_completed
    )
    transcription_worker.failed.connect(processing_controller.on_transcription_failed)

    # Background processing: send transcript to the note extraction woker
    processing_controller.extraction_requested.connect(extraction_worker.extract)

    # Background processing: receive note extraction results
    extraction_worker.completed.connect(processing_controller.on_extraction_completed)
    extraction_worker.failed.connect(processing_controller.on_extraction_failed)

    # UI feedback: display capture state and results
    processing_controller.state_changed.connect(window.show_state)
    processing_controller.transcript_ready.connect(window.show_transcript)

    # UI feedback: display capture and storage errors
    processing_controller.error_occurred.connect(window.show_error)
    processing_controller.storage_error_occurred.connect(window.show_storage_error)

    # UI feedback: show saved notes
    processing_controller.notes_saved.connect(note_controller.load_notes)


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


def connect_note_flow(controller: NoteController, window: MainWindow) -> None:
    """Connect note management requests and UI updates"""
    # User requests: update, set done, delete
    window.note_update_requested.connect(controller.update_note)
    window.note_completion_requested.connect(controller.set_note_done)
    window.note_deletion_requested.connect(controller.delete_note)

    # User request to show by category and priority
    window.category_changed.connect(controller.set_category)
    window.priority_changed.connect(controller.set_priority)
    window.show_done_changed.connect(controller.set_show_done)

    # UI feedback
    controller.notes_changed.connect(window.show_notes)
    controller.category_counts_changed.connect(window.show_category_counts)
    controller.priority_counts_changed.connect(window.show_priority_counts)
    controller.error_occurred.connect(window.show_note_error)


def connect_project_note_flow(
    projects: ProjectController, note_controller: NoteController
) -> None:
    projects.active_project_changed.connect(note_controller.load_notes)
