"""Presentation of one persisted note; actions emit requests instead of saving."""

from math import ceil
from PySide6.QtCore import QSizeF
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import QTextEdit
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
)

from devsnap.entities import Note
from devsnap.ui.filter_bar import category_name
from devsnap.ui.icons import NoteCheckBox, category_icon


class NoteContent(QTextEdit):
    """Read-only note text that grows to fit its wrapped content."""

    def __init__(self, text: str) -> None:
        super().__init__()

        self.setObjectName("noteContent")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

        self.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Fixed,
        )

        self.document().setDocumentMargin(0)

        self.document().documentLayout().documentSizeChanged.connect(self._fit_height)

        self.setPlainText(text)
        self._fit_height(self.document().size())

    def _fit_height(self, size: QSizeF) -> None:
        self.setFixedHeight(max(1, ceil(size.height())))


class NoteCard(QFrame):
    completion_requested = Signal(int, bool)
    edit_requested = Signal(object)
    deletion_requested = Signal(object)

    def __init__(self, note: Note) -> None:
        super().__init__()
        self._note = note
        self.setObjectName("noteCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self._checkbox = NoteCheckBox()
        self._checkbox.setObjectName("noteCheckbox")
        self._checkbox.toggled.connect(
            lambda checked: self.completion_requested.emit(self._note.id, checked)
        )

        self._icon = QLabel()
        self._icon.setFixedSize(22, 22)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._content = NoteContent("")

        metadata = QHBoxLayout()
        metadata.setSpacing(7)
        self._category_badge = self._badge("", "")
        self._category_badge.setProperty("kind", "category")
        metadata.addWidget(self._category_badge)

        self._priority_badge = self._badge("", "")
        metadata.addWidget(self._priority_badge)

        metadata.addStretch(1)
        self._created_label = QLabel()
        self._created_label.setObjectName("noteDate")
        metadata.addWidget(self._created_label)

        text = QVBoxLayout()
        text.setSpacing(11)
        text.addWidget(self._content)
        text.addLayout(metadata)

        actions = QToolButton()
        actions.setObjectName("noteMenu")
        actions.setText("⋯")
        actions.setAccessibleName("Note actions")
        actions.setToolTip("Edit or delete note")
        actions.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        menu = QMenu(actions)
        menu.addAction("Edit").triggered.connect(
            lambda: self.edit_requested.emit(self._note)
        )
        menu.addAction("Delete").triggered.connect(
            lambda: self.deletion_requested.emit(self._note)
        )
        actions.setMenu(menu)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 18, 16, 18)
        layout.setSpacing(11)
        layout.addWidget(self._checkbox, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(text, 1)
        layout.addWidget(actions, 0, Qt.AlignmentFlag.AlignTop)

        self.update_note(note)

    def update_note(self, note: Note) -> None:
        self._note = note

        # Update checkbox without re-emitting completion_requested
        self._checkbox.blockSignals(True)
        self._checkbox.setChecked(note.is_done)
        self._checkbox.blockSignals(False)

        action_label = (
            "Mark note as incomplete" if note.is_done else "Mark note as done"
        )
        self._checkbox.setAccessibleName(action_label)
        self._checkbox.setToolTip(action_label)

        # Update icon and text
        self._icon.setPixmap(category_icon(note.category).pixmap(QSize(18, 18)))
        self._icon.setToolTip(category_name(note.category))

        if self._content.toPlainText() != note.content:
            self._content.setPlainText(note.content)

        # Update badges & date
        self._category_badge.setText(category_name(note.category))
        self._category_badge.setProperty("tone", note.category.value)

        self._priority_badge.setText(note.priority.value.title())
        self._priority_badge.setProperty("tone", note.priority.value)

        self._created_label.setText(
            note.created_at.astimezone().strftime("%d %b %Y · %H:%M")
        )

        # Refresh QSS dynamic properties
        self._refresh_style(self, "done", note.is_done)
        self._refresh_style(self._content, "done", note.is_done)
        self._refresh_style(self._category_badge, "tone", note.category.value)
        self._refresh_style(self._priority_badge, "tone", note.priority.value)

    @staticmethod
    def _refresh_style(
        widget: QFrame | QLabel | NoteContent, prop: str, value: object
    ) -> None:
        widget.setProperty(prop, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    @staticmethod
    def _badge(text: str, tone: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("noteBadge")
        label.setProperty("tone", tone)
        return label
