from PySide6.QtCore import QSize, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QMenu,
    QToolButton,
)

from devsnap.entities import Project
from devsnap.ui.brand import brand_pixmap
from devsnap.ui.icons import plus_icon


class ProjectSidebar(QWidget):
    project_creation_requested = Signal(str)
    project_selection_requested = Signal(int)
    project_rename_requested = Signal(int, str)
    project_deletion_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setObjectName("projectSidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(250)

        self._project_list = QListWidget()
        self._project_list.setObjectName("projectList")
        self._project_list.setSpacing(2)
        self._project_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._project_list.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )  # prevent arrow keys from changing selection
        self._add_project_button = QPushButton()
        self._add_project_button.setIcon(plus_icon())
        self._add_project_button.setIconSize(QSize(16, 16))
        self._add_project_button.setObjectName("addProject")
        self._add_project_button.setFixedSize(29, 29)
        self._add_project_button.setToolTip("Create project")
        self._add_project_button.setAccessibleName("Create project")
        self._add_project_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        brand_mark = QLabel()
        brand_mark.setFixedSize(40, 40)
        brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_mark.setAccessibleName("DevSnap logo")
        brand_mark.setPixmap(brand_pixmap(40, self.devicePixelRatioF()))

        brand = QLabel("DevSnap")
        brand.setObjectName("brandName")
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(10)
        brand_layout.addWidget(brand_mark)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(3)
        brand_text.addWidget(brand)
        tagline = QLabel("voice → dev notes")
        tagline.setObjectName("muted")
        brand_text.addWidget(tagline)
        brand_layout.addLayout(brand_text)
        brand_layout.addStretch(1)

        section = QLabel("PROJECTS")
        section.setObjectName("sectionLabel")
        header_layout = QHBoxLayout()
        header_layout.addWidget(section)
        header_layout.addStretch()
        header_layout.addWidget(self._add_project_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 25, 16, 18)
        layout.setSpacing(13)
        layout.addLayout(brand_layout)
        layout.addSpacing(10)
        divider = QFrame()
        divider.setObjectName("rule")
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        layout.addSpacing(7)
        layout.addLayout(header_layout)
        layout.addWidget(self._project_list, 1)

        self._add_project_button.clicked.connect(self._request_project_creation)
        self._project_list.itemClicked.connect(self._request_project_selection)

    @Slot()
    def _request_project_creation(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Create project",
            "Project name:",
        )

        if accepted:
            self.project_creation_requested.emit(name)

    @Slot(object)
    def _request_project_selection(self, item: QListWidgetItem) -> None:
        project_id = item.data(Qt.ItemDataRole.UserRole)

        if project_id is not None:
            self.project_selection_requested.emit(project_id)

    def _request_project_rename(self, project: Project) -> None:
        name, accepted = QInputDialog.getText(
            self, "Rename project", "Project name:", text=project.name
        )

        if accepted:
            self.project_rename_requested.emit(project.id, name)

    def _request_project_deletion(self, project: Project) -> None:
        confirmation, accepted = QInputDialog.getText(
            self,
            "Delete project",
            (
                f'Type "{project.name}" to permanently delete this project '
                "and all its saved captures and notes.\n"
                "This cannot be undone."
            ),
        )

        if not accepted:
            return

        if confirmation != project.name:
            QMessageBox.warning(
                self,
                "Project not deleted",
                "The name did not match. The project was not deleted.",
            )
            return

        self.project_deletion_requested.emit(project.id)

    @Slot(object)
    def show_projects(self, projects: list[Project]) -> None:
        self._project_list.clear()

        for project in projects:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, project.id)
            self._project_list.addItem(item)

            row = QWidget(self._project_list.viewport())
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 7, 5, 7)

            name_label = QLabel(project.name)
            name_label.setObjectName("projectName")
            name_label.setTextFormat(Qt.TextFormat.PlainText)
            name_label.setToolTip(project.name)
            name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

            menu_button = QToolButton()
            menu_button.setText("⋯")
            menu_button.setObjectName("projectMenu")
            menu_button.setAccessibleName(f"Actions for {project.name}")
            menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

            menu = QMenu(menu_button)
            rename_action = menu.addAction("Rename")
            rename_action.triggered.connect(
                lambda checked=False, selected_project=project: self._request_project_rename(
                    selected_project
                )
            )

            delete_action = menu.addAction("Delete")
            delete_action.triggered.connect(
                lambda checked=False, selected_project=project: self._request_project_deletion(
                    selected_project
                )
            )

            menu_button.setMenu(menu)

            dot = QFrame()
            dot.setObjectName("projectDot")
            dot.setFixedSize(8, 8)
            dot.setProperty("active", False)
            dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row_layout.addWidget(dot)
            row_layout.addWidget(name_label, 1)
            row_layout.addWidget(menu_button)

            # Measure after the stylesheet and real font have been applied.
            # Leave room for ascenders, descenders and taller fallback glyphs.
            row.ensurePolished()
            name_label.ensurePolished()
            metrics = name_label.fontMetrics()
            text_height = max(
                metrics.height(),
                metrics.boundingRect(project.name).height(),
                name_label.sizeHint().height(),
            )
            name_label.setMinimumHeight(text_height + 6)
            name_label.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            row_layout.invalidate()
            item.setSizeHint(row.sizeHint())
            self._project_list.setItemWidget(item, row)

    @Slot(object)
    def show_active_project(self, project: Project | None) -> None:
        self._project_list.setCurrentRow(-1)
        self._project_list.clearSelection()

        for index in range(self._project_list.count()):
            item = self._project_list.item(index)
            active = project is not None and item.data(Qt.ItemDataRole.UserRole) == project.id
            row = self._project_list.itemWidget(item)
            dot = row.findChild(QFrame, "projectDot") if row is not None else None
            if dot is not None:
                dot.setProperty("active", active)
                dot.style().unpolish(dot)
                dot.style().polish(dot)
            if active:
                self._project_list.setCurrentItem(item)
