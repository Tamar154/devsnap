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
        self.setObjectName("noteCard")
        self.setProperty("done", note.is_done)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        checkbox = NoteCheckBox()
        checkbox.setObjectName("noteCheckbox")
        checkbox.setAccessibleName(
            "Mark note as incomplete" if note.is_done else "Mark note as done"
        )
        checkbox.setToolTip(checkbox.accessibleName())
        checkbox.setChecked(note.is_done)
        checkbox.toggled.connect(
            lambda checked: self.completion_requested.emit(note.id, checked)
        )

        icon = QLabel()
        icon.setPixmap(category_icon(note.category).pixmap(QSize(18, 18)))
        icon.setToolTip(category_name(note.category))
        icon.setFixedSize(22, 22)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        content = NoteContent(note.content)
        content.setProperty("done", note.is_done)

        metadata = QHBoxLayout()
        metadata.setSpacing(7)
        category = self._badge(category_name(note.category), note.category.value)
        category.setProperty("kind", "category")
        metadata.addWidget(category)
        metadata.addWidget(
            self._badge(note.priority.value.title(), note.priority.value)
        )
        metadata.addStretch(1)
        created = QLabel(note.created_at.astimezone().strftime("%d %b %Y · %H:%M"))
        created.setObjectName("noteDate")
        metadata.addWidget(created)

        text = QVBoxLayout()
        text.setSpacing(11)
        text.addWidget(content)
        text.addLayout(metadata)

        actions = QToolButton()
        actions.setObjectName("noteMenu")
        actions.setText("⋯")
        actions.setAccessibleName("Note actions")
        actions.setToolTip("Edit or delete note")
        actions.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        menu = QMenu(actions)
        menu.addAction("Edit").triggered.connect(lambda: self.edit_requested.emit(note))
        menu.addAction("Delete").triggered.connect(
            lambda: self.deletion_requested.emit(note)
        )
        actions.setMenu(menu)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 18, 16, 18)
        layout.setSpacing(11)
        layout.addWidget(checkbox, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(text, 1)
        layout.addWidget(actions, 0, Qt.AlignmentFlag.AlignTop)

    @staticmethod
    def _badge(text: str, tone: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("noteBadge")
        label.setProperty("tone", tone)
        return label
