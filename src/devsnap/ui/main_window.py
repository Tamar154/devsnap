from PySide6.QtCore import Signal, Slot, Qt
from PySide6.QtGui import QCloseEvent, QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from devsnap.controllers.processing_controller import AppState
from devsnap.entities import Note, NoteCategory, NoteDraft, NotePriority, Project
from devsnap.ui.brand import app_icon
from devsnap.ui.filter_bar import FilterBar, category_name
from devsnap.ui.note_card import NoteCard
from devsnap.ui.project_sidebar import ProjectSidebar
from devsnap.ui.theme import STYLESHEET

STATUS_TEXT = {
    AppState.READY: "Ready",
    AppState.RECORDING: "Recording",
    AppState.TRANSCRIBING: "Transcribing",
    AppState.EXTRACTING: "Extracting notes",
}


class MainWindow(QWidget):
    note_update_requested = Signal(int, object)
    note_completion_requested = Signal(int, bool)
    note_deletion_requested = Signal(int)
    category_changed = Signal(object)
    priority_changed = Signal(object)
    show_done_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()

        self._capture_state = AppState.READY
        self._active_project: Project | None = None
        self._displayed_notes: list[Note] = []

        self._cards_by_id: dict[int, NoteCard] = {}
        self._empty_container: QWidget | None = None

        self.setObjectName("devsnapWindow")
        self.setStyleSheet(STYLESHEET)
        self.setWindowTitle("DevSnap")
        icon = app_icon()
        QGuiApplication.setWindowIcon(icon)
        self.setWindowIcon(icon)

        self.project_sidebar = ProjectSidebar(self)

        self._active_project_label = QLabel("No project selected")
        self._active_project_label.setObjectName("projectTitle")
        self._active_project_label.setTextFormat(Qt.TextFormat.PlainText)
        self._active_project_label.setWordWrap(True)

        self._status_dot = QFrame()
        self._status_dot.setObjectName("statusDot")
        self._status_dot.setFixedSize(8, 8)

        self._status_label = QLabel(STATUS_TEXT[AppState.READY])
        self._status_label.setObjectName("statusLabel")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._filter_bar = FilterBar()
        self._filter_bar.category_changed.connect(self._reset_notes_scroll)
        self._filter_bar.category_changed.connect(self.category_changed.emit)
        self._filter_bar.priority_changed.connect(self._reset_notes_scroll)
        self._filter_bar.priority_changed.connect(self.priority_changed.emit)
        self._filter_bar.show_done_changed.connect(self._reset_notes_scroll)
        self._filter_bar.show_done_changed.connect(self.show_done_changed.emit)

        self._notes_list = QScrollArea()
        self._notes_list.setObjectName("noteScroll")
        self._notes_list.setWidgetResizable(True)
        self._notes_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self._notes_body = QWidget()
        self._notes_body.setObjectName("noteListBody")
        self._notes_layout = QVBoxLayout(self._notes_body)
        self._notes_layout.setContentsMargins(0, 0, 4, 0)
        self._notes_layout.setSpacing(12)
        self._notes_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._notes_list.setWidget(self._notes_body)

        self._transcript_box = QPlainTextEdit(
            readOnly=True,
            placeholderText="Your latest transcript will appear here.",
        )
        self._transcript_box.setObjectName("transcriptBox")
        self._transcript_box.setFixedHeight(50)

        self._build_layout()
        self._update_status()
        self.show_notes([])
        self._position_initial_window()

    def _position_initial_window(self) -> None:
        """Fit the initial window to the monitor and leave space for its frame."""
        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        if screen is None:
            self.resize(1220, 760)
            return

        available = screen.availableGeometry()
        self.setMinimumSize(870, 570)
        width = max(870, min(1220, available.width() - 80))
        height = max(570, min(760, available.height() - 80))
        self.resize(width, height)

        centered = available.center() - self.rect().center()
        self.move(
            max(available.left(), centered.x()),
            max(available.top() + 8, centered.y()),
        )

    def _build_layout(self) -> None:
        workspace = QWidget()
        workspace.setObjectName("workspace")
        content = QVBoxLayout(workspace)
        content.setContentsMargins(32, 26, 32, 20)
        content.setSpacing(19)

        header = QHBoxLayout()
        header.setSpacing(15)
        heading = QVBoxLayout()
        heading.setSpacing(5)
        heading.addWidget(self._active_project_label)
        header.addLayout(heading, 1)

        controls = QHBoxLayout()
        controls.setSpacing(14)
        status_layout = QHBoxLayout()
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(6)
        status_layout.addWidget(self._status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        status_layout.addWidget(self._status_label, 0, Qt.AlignmentFlag.AlignVCenter)
        controls.addLayout(status_layout)
        shortcut = QFrame()
        shortcut.setObjectName("shortcut")
        shortcut_layout = QVBoxLayout(shortcut)
        shortcut_layout.setContentsMargins(14, 9, 14, 9)
        shortcut_layout.setSpacing(2)
        instruction = QLabel("Hold to record")
        instruction.setObjectName("shortcutTitle")
        keys = QLabel("Left Ctrl + Left Alt + Space")
        keys.setObjectName("shortcutText")
        shortcut_layout.addWidget(instruction)
        shortcut_layout.addWidget(keys)
        controls.addWidget(shortcut)
        header.addLayout(controls)
        content.addLayout(header)

        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        content.addWidget(rule)
        content.addWidget(self._filter_bar)
        content.addWidget(self._notes_list, 1)

        transcript_panel = QFrame()
        transcript_panel.setObjectName("transcriptPanel")
        transcript_layout = QVBoxLayout(transcript_panel)
        transcript_layout.setSpacing(4)
        transcript_layout.setContentsMargins(12, 8, 12, 6)
        transcript_label = QLabel("LAST TRANSCRIPT")
        transcript_label.setObjectName("sectionLabel")
        transcript_layout.addWidget(transcript_label)
        transcript_layout.addWidget(self._transcript_box)
        content.addWidget(transcript_panel)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.project_sidebar)
        root.addWidget(workspace, 1)

    def _update_status(self) -> None:
        state = self._capture_state
        self._status_label.setText(STATUS_TEXT[state])
        status = (
            "idle"
            if state is AppState.READY and self._active_project is None
            else state.name.lower()
        )

        for widget in (self._status_dot, self._status_label):
            widget.setProperty("state", status)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.update()

    @Slot(object)
    def show_state(self, state: AppState) -> None:
        self._capture_state = state
        self._update_status()

        is_ready = state is AppState.READY
        self.project_sidebar.setEnabled(is_ready)
        self._notes_list.setEnabled(is_ready)
        self._filter_bar.setEnabled(is_ready)

    @Slot(str)
    def show_transcript(self, transcript: str) -> None:
        self._transcript_box.setPlainText(transcript)

    @Slot(str)
    def show_error(self, message: str) -> None:
        self._transcript_box.setPlainText(f"Error: {message}")

    @Slot(str)
    def show_project_error(self, message: str) -> None:
        QMessageBox.warning(self, "Project error", message)

    @Slot(str)
    def show_note_error(self, message: str) -> None:
        QMessageBox.warning(self, "Note error", message)
        self.show_notes(self._displayed_notes)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        previous_id = self._active_project.id if self._active_project else None
        current_id = project.id if project else None

        if previous_id != current_id:
            self._reset_notes_scroll()

        self._active_project = project
        self._active_project_label.setText(
            project.name if project is not None else "No project selected"
        )
        self._active_project_label.setToolTip(
            project.name if project is not None else ""
        )
        self._update_status()

    @Slot(str)
    def show_storage_error(self, message: str) -> None:
        QMessageBox.warning(self, "Transcript not saved", message)

    @Slot(object)
    def show_notes(self, notes: list[Note]) -> None:
        self._displayed_notes = list(notes)

        if not notes:
            # Clear all cards and show empty view
            for card in self._cards_by_id.values():
                self._notes_layout.removeWidget(card)
                card.hide()
                card.deleteLater()
            self._cards_by_id.clear()
            self._clear_layout_items()

            self._notes_layout.addStretch(1)
            self._empty_container = self._empty_view()
            self._notes_layout.addWidget(self._empty_container)
            self._notes_layout.addStretch(1)
            return

        # Remove empty view & trailing stretches if transitioning from empty -> non-empty
        if self._empty_container is not None:
            self._clear_layout_items()
            self._empty_container = None
        elif self._notes_layout.count() > 0:
            # Remove only the trailing stretch item before re-adding at the end
            last_item = self._notes_layout.takeAt(self._notes_layout.count() - 1)
            del last_item

        incoming_ids = {note.id for note in notes}

        # 1. Remove cards for deleted or filtered-out notes
        for note_id in list(self._cards_by_id.keys()):
            if note_id not in incoming_ids:
                card = self._cards_by_id.pop(note_id)
                self._notes_layout.removeWidget(card)
                card.hide()
                card.deleteLater()

        # 2. Update existing cards in place or insert new ones in order
        for index, note in enumerate(notes):
            card = self._cards_by_id.get(note.id)
            if card is not None:
                card.update_note(note)
                if self._notes_layout.indexOf(card) != index:
                    self._notes_layout.removeWidget(card)
                    self._notes_layout.insertWidget(index, card)
            else:
                card = NoteCard(note)
                card.completion_requested.connect(self.note_completion_requested.emit)
                card.edit_requested.connect(self._edit_note)
                card.deletion_requested.connect(self._delete_note)
                self._cards_by_id[note.id] = card
                self._notes_layout.insertWidget(index, card)

        self._notes_layout.addStretch(1)

    def _clear_layout_items(self) -> None:
        while self._notes_layout.count():
            item = self._notes_layout.takeAt(0)
            if item is not None and (widget := item.widget()) is not None:
                widget.hide()
                widget.deleteLater()

    def _empty_view(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(7)
        if self._active_project is None:
            title, description = (
                "Select a project",
                "Create or select a project to capture your first note.",
            )
        elif self._filter_bar.has_filters():
            title, description = (
                "No matching notes",
                "Try a different category or priority.",
            )
        else:
            title, description = (
                "No notes to show",
                "Hold Left Ctrl + Left Alt + Space to capture a thought.",
            )

        for text, object_name in [
            (title, "emptyTitle"),
            (description, "emptyDescription"),
        ]:
            label = QLabel(text)
            label.setObjectName(object_name)
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        return widget

    @Slot(object)
    def show_category_counts(self, counts: dict[NoteCategory, int]) -> None:
        self._filter_bar.show_category_counts(counts)

    @Slot(object)
    def show_priority_counts(self, counts: dict[NotePriority, int]) -> None:
        self._filter_bar.show_priority_counts(counts)

    @Slot(object)
    def _edit_note(self, note: Note) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit note")
        content_input = QPlainTextEdit(note.content)
        category_input = QComboBox()
        for category in NoteCategory:
            category_input.addItem(category_name(category), category.value)
        category_input.setCurrentIndex(list(NoteCategory).index(note.category))

        priority_input = QComboBox()
        for priority in NotePriority:
            priority_input.addItem(priority.value.title(), priority.value)
        priority_input.setCurrentIndex(list(NotePriority).index(note.priority))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout = QFormLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addRow("Content", content_input)
        layout.addRow("Category", category_input)
        layout.addRow("Priority", priority_input)
        layout.addRow(buttons)
        dialog.resize(480, 300)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if self._capture_state is not AppState.READY:
            return
        draft = NoteDraft(
            content=content_input.toPlainText(),
            category=NoteCategory(category_input.currentData()),
            priority=NotePriority(priority_input.currentData()),
        )
        self.note_update_requested.emit(note.id, draft)

    @Slot(object)
    def _delete_note(self, note: Note) -> None:
        answer = QMessageBox.question(
            self,
            "Delete note",
            "Are you sure you want to delete this note?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if (
            answer == QMessageBox.StandardButton.Yes
            and self._capture_state is AppState.READY
        ):
            self.note_deletion_requested.emit(note.id)

    @Slot()
    def _reset_notes_scroll(self) -> None:
        focused = self.focusWidget()

        if focused is not None and self._notes_body.isAncestorOf(focused):
            focused.clearFocus()

        self._notes_list.verticalScrollBar().setValue(0)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._capture_state is not AppState.READY:
            event.ignore()
            QMessageBox.information(
                self,
                "Processing in progress",
                "Please wait for the current recording and processing "
                "to complete before closing DevSnap.",
            )
            return
        super().closeEvent(event)
