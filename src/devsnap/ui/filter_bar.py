"""Category and priority selectors; filtering itself belongs to NoteController."""

from PySide6.QtCore import QSize, Signal, Slot
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from devsnap.entities import NoteCategory, NotePriority
from devsnap.ui.icons import NoteCheckBox, category_icon, priority_icon


def category_name(category: NoteCategory) -> str:
    return category.value.replace("_", " ").title()


class FilterBar(QWidget):
    category_changed = Signal(object)
    priority_changed = Signal(object)
    show_done_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._category_group = QButtonGroup(self)
        self._priority_group = QButtonGroup(self)
        self._category_buttons: dict[NoteCategory | None, QPushButton] = {}
        self._priority_buttons: dict[NotePriority | None, QPushButton] = {}

        categories = QHBoxLayout()
        categories.setSpacing(7)
        for category in [None, *NoteCategory]:
            label = "All" if category is None else category_name(category)
            button = self._create_button(label, category is None)
            if category is not None:
                button.setIcon(category_icon(category))
                button.setIconSize(QSize(15, 15))
            self._category_group.addButton(button)
            self._category_buttons[category] = button
            button.clicked.connect(
                lambda checked, category=category: self.category_changed.emit(category)
            )
            categories.addWidget(button)
        categories.addStretch(1)

        priorities = QHBoxLayout()
        priorities.setSpacing(7)
        for priority in [None, NotePriority.HIGH, NotePriority.MEDIUM, NotePriority.LOW]:
            label = "All priorities" if priority is None else priority.value.title()
            button = self._create_button(label, priority is None)
            if priority is not None:
                button.setIcon(priority_icon(priority))
                button.setIconSize(QSize(15, 15))
            self._priority_group.addButton(button)
            self._priority_buttons[priority] = button
            button.clicked.connect(
                lambda checked, priority=priority: self.priority_changed.emit(priority)
            )
            priorities.addWidget(button)
        priorities.addStretch(1)

        self._show_done = NoteCheckBox("Show done")
        self._show_done.setObjectName("showDone")
        self._show_done.toggled.connect(self.show_done_changed.emit)
        priorities.addWidget(self._show_done)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)
        layout.addLayout(categories)
        layout.addLayout(priorities)

    @staticmethod
    def _create_button(label: str, selected: bool) -> QPushButton:
        button = QPushButton(f"{label}  0")
        button.setObjectName("filterButton")
        button.setCheckable(True)
        button.setChecked(selected)
        return button

    @Slot(object)
    def show_category_counts(self, counts: dict[NoteCategory, int]) -> None:
        self._category_buttons[None].setText(f"All  {sum(counts.values())}")
        for category, button in self._category_buttons.items():
            if category is not None:
                button.setText(f"{category_name(category)}  {counts[category]}")

    @Slot(object)
    def show_priority_counts(self, counts: dict[NotePriority, int]) -> None:
        self._priority_buttons[None].setText(f"All priorities  {sum(counts.values())}")
        for priority, button in self._priority_buttons.items():
            if priority is not None:
                button.setText(f"{priority.value.title()}  {counts[priority]}")

    def has_filters(self) -> bool:
        return not (
            self._category_buttons[None].isChecked()
            and self._priority_buttons[None].isChecked()
        )
