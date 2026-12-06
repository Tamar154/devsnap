"""
Responsible for connecting components
"""

from devsnap.controllers.capture_controller import CaptureController
from devsnap.controllers.project_controller import ProjectController
from devsnap.input.hotkey import HotKeyListener
from devsnap.transcription.transcription_worker import TranscriptionWorker
from devsnap.ui.main_window import MainWindow
from devsnap.ui.project_sidebar import ProjectSidebar


def connect_capture_flow(
    hotkey: HotKeyListener,
    controller: CaptureController,
    worker: TranscriptionWorker,
    window: MainWindow,
) -> None:
    """Connect recording, transcription and capture feedback"""

    # User input: start and stop recording
    hotkey.pressed.connect(controller.handle_hotkey_pressed)
    hotkey.released.connect(controller.handle_hotkey_released)

    # Background processing: send audio to the worker
    controller.transcription_requested.connect(worker.transcribe)

    # Background processing: receive transcription results
    worker.completed.connect(controller.handle_transcription_completed)
    worker.failed.connect(controller.handle_transcription_failed)

    # UI feedback: display capture state and results
    controller.state_changed.connect(window.show_state)
    controller.transcript_ready.connect(window.show_transcript)

    # UI feedback: display capture and storage errors
    controller.error_occurred.connect(window.show_error)
    controller.storage_error_occurred.connect(window.show_storage_error)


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


def connect_project_capture_sync(
    projects: ProjectController, captures: CaptureController
) -> None:
    """Ensure captures are saved under the active project"""
    projects.active_project_changed.connect(captures.set_active_project)
