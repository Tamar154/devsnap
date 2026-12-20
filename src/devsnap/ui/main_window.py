from PySide6.QtGui import QCloseEvent
from PySide6.QtCore import Signal, Slot, Qt
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QMessageBox,
    QListWidget,
    QListWidgetItem,
    QCheckBox,
    QPushButton,
    QDialog,
    QDialogButtonBox,
    QComboBox,
    QFormLayout,
    QButtonGroup,
)

from devsnap.entities import (
    Note,
    NoteDraft,
    NoteCategory,
    NotePriority,
    Project,
)
from devsnap.controllers.processing_controller import AppState
from devsnap.ui.project_sidebar import ProjectSidebar

STATUS_TEXT = {
    AppState.READY: "🟢 Ready",
    AppState.RECORDING: "🔴 Recording",
    AppState.TRANSCRIBING: "🟡 Transcribing",
    AppState.EXTRACTING: "Extracting notes ...",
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
        self._displayed_notes: list[Note] = []

        self.project_sidebar = ProjectSidebar(self)

        self._active_project_label = QLabel("No project selected")
        self._status_label = QLabel(STATUS_TEXT[AppState.READY])

        self._transcript_box = self._create_transcript_box()
        self._notes_list = self._create_notes_list()
        self._category_bar = self._create_category_bar()
        self._priority_bar = self._create_priority_bar()
        self._show_done_checkbox = self._create_show_done_checkbox()

        self._build_layout()

        self.setWindowTitle("DevSnap")
        self.resize(800, 500)

    @Slot(object)
    def show_state(self, state: AppState) -> None:
        self._capture_state = state
        self._status_label.setText(STATUS_TEXT[state])

        is_ready = state == AppState.READY
        self.project_sidebar.setEnabled(is_ready)
        self._notes_list.setEnabled(is_ready)
        self._category_bar.setEnabled(is_ready)
        self._priority_bar.setEnabled(is_ready)
        self._show_done_checkbox.setEnabled(is_ready)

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

        # Restore the last successfully loaded notes.
        self.show_notes(self._displayed_notes)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        self._active_project_label.setText(
            project.name if project is not None else "No project selected"
        )

    @Slot(str)
    def show_storage_error(self, message: str) -> None:
        QMessageBox.warning(self, "Transcript not saved", message)

    @Slot(object)
    def show_notes(self, notes: list[Note]) -> None:
        self._displayed_notes = list(notes)
        self._notes_list.clear()

        for note in notes:
            item = QListWidgetItem()
            row = self._create_note_widget(note)

            item.setSizeHint(row.sizeHint())

            self._notes_list.addItem(item)
            self._notes_list.setItemWidget(item, row)

    @Slot(object)
    def show_category_counts(self, counts: dict[NoteCategory, int]) -> None:
        self._category_buttons[None].setText(f"All ({sum(counts.values())})")

        for category in NoteCategory:
            label = category.value.replace("_", " ").title()
            count = counts[category]

            self._category_buttons[category].setText(f"{label} ({count})")

    @Slot(object)
    def show_priority_counts(self, counts: dict[NotePriority, int]) -> None:
        self._priority_buttons[None].setText(f"All priorities ({sum(counts.values())})")

        for priority in NotePriority:
            label = priority.value.title()
            count = counts[priority]

            self._priority_buttons[priority].setText(f"{label} ({count})")

    def _create_note_widget(self, note: Note) -> QWidget:
        widget = QWidget()

        checkbox = QCheckBox()
        checkbox.setToolTip("Mark note as done")
        checkbox.setChecked(note.is_done)

        category_label = QLabel(
            f"{note.category.value.replace('_', ' ').title()} · "
            f"{note.priority.value.title()}"
        )

        content_label = QLabel(note.content)
        content_label.setTextFormat(Qt.TextFormat.PlainText)
        content_label.setWordWrap(True)

        if note.is_done:
            font = content_label.font()
            font.setStrikeOut(True)
            content_label.setFont(font)

        edit_button = QPushButton("Edit")
        delete_button = QPushButton("Delete")

        checkbox.toggled.connect(
            lambda checked: self.note_completion_requested.emit(note.id, checked)
        )

        edit_button.clicked.connect(lambda: self._edit_note(note))

        delete_button.clicked.connect(lambda: self._delete_note(note))

        text_layout = QVBoxLayout()
        text_layout.addWidget(category_label)
        text_layout.addWidget(content_label)

        layout = QHBoxLayout(widget)
        layout.addWidget(checkbox)
        layout.addLayout(text_layout, 1)
        layout.addWidget(edit_button)
        layout.addWidget(delete_button)

        return widget

    def _create_show_done_checkbox(self) -> QCheckBox:
        checkbox = QCheckBox("Show done")
        checkbox.setChecked(False)

        checkbox.toggled.connect(self.show_done_changed.emit)

        return checkbox

    def _edit_note(self, note: Note) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit note")

        content_input = QPlainTextEdit(note.content)

        category_input = QComboBox()
        for category in NoteCategory:
            category_input.addItem(
                category.value.replace("_", " ").title(),
                category,
            )

        category_input.setCurrentIndex(list(NoteCategory).index(note.category))

        priority_input = QComboBox()
        for priority in NotePriority:
            priority_input.addItem(
                priority.value.title(),
                priority,
            )

        priority_input.setCurrentIndex(list(NotePriority).index(note.priority))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout = QFormLayout(dialog)
        layout.addRow("Content", content_input)
        layout.addRow("Category", category_input)
        layout.addRow("Priority", priority_input)
        layout.addRow(buttons)

        dialog.resize(450, 250)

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

    # Qt's method overridden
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

    def _create_transcript_box(self) -> QPlainTextEdit:
        transcript_box = QPlainTextEdit(
            readOnly=True,
            placeholderText="Transcript will appear here",
        )
        transcript_box.setFixedHeight(60)

        return transcript_box

    def _create_notes_list(self) -> QListWidget:
        notes_list = QListWidget()
        notes_list.setWordWrap(True)
        notes_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)

        return notes_list

    def _create_category_bar(self) -> QWidget:
        bar = QWidget()

        self._category_group = QButtonGroup(bar)
        self._category_group.setExclusive(True)

        self._category_buttons: dict[NoteCategory | None, QPushButton] = {}

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)

        for category in [None, *NoteCategory]:
            label = (
                "All" if category is None else category.value.replace("_", " ").title()
            )

            button = QPushButton(f"{label} (0)")
            button.setCheckable(True)
            button.setChecked(category is None)

            self._category_group.addButton(button)
            self._category_buttons[category] = button

            button.clicked.connect(
                lambda _, category=category: self.category_changed.emit(category)
            )

            layout.addWidget(button)

        return bar

    def _create_priority_bar(self) -> QWidget:
        bar = QWidget()

        self._priority_group = QButtonGroup(bar)
        self._priority_group.setExclusive(True)

        self._priority_buttons: dict[NotePriority | None, QPushButton] = {}

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)

        priorities = [
            None,
            NotePriority.HIGH,
            NotePriority.MEDIUM,
            NotePriority.LOW,
        ]

        for priority in priorities:
            label = "All priorities" if priority is None else priority.value.title()

            button = QPushButton(f"{label} (0)")
            button.setCheckable(True)
            button.setChecked(priority is None)

            self._priority_group.addButton(button)
            self._priority_buttons[priority] = button

            button.clicked.connect(
                lambda checked, priority=priority: self.priority_changed.emit(priority)
            )

            layout.addWidget(button)

        layout.addStretch()

        return bar

    def _build_layout(self) -> None:
        content_layout = QVBoxLayout()
        content_layout.addWidget(self._active_project_label)
        content_layout.addWidget(self._status_label)
        content_layout.addWidget(self._transcript_box)
        content_layout.addWidget(QLabel("Saved Notes"))
        content_layout.addWidget(self._category_bar)

        priority_row = QHBoxLayout()
        priority_row.addWidget(self._priority_bar, 1)
        priority_row.addWidget(self._show_done_checkbox)

        content_layout.addLayout(priority_row)
        content_layout.addWidget(self._notes_list, 1)

        root_layout = QHBoxLayout(self)
        root_layout.addWidget(self.project_sidebar, 1)
        root_layout.addLayout(content_layout, 3)
