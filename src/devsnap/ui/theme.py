"""Visual tokens and application-wide Qt styling."""

from devsnap.entities import NoteCategory, NotePriority

# Exact RGB values from the supplied palette.
CATEGORY_COLORS = {
    NoteCategory.BUG: "#7061FF",
    NoteCategory.EDGE_CASE: "#FFA35F",
    NoteCategory.IDEA: "#66FFAF",
    NoteCategory.TASK: "#45CFFF",
    NoteCategory.QUESTION: "#FFEC5F",
}

# Darker icon variants for selected (light-background) filter buttons.
CATEGORY_SELECTED_COLORS = {
    NoteCategory.BUG: "#4834BE",
    NoteCategory.EDGE_CASE: "#87420E",
    NoteCategory.IDEA: "#07613C",
    NoteCategory.TASK: "#006075",
    NoteCategory.QUESTION: "#796400",
}

# Priority badges and priority filter icons share the same colors.
PRIORITY_COLORS = {
    NotePriority.HIGH: "#F2A0B0",
    NotePriority.MEDIUM: "#E9C17C",
    NotePriority.LOW: "#A2BECA",
}
PRIORITY_BACKGROUNDS = {
    NotePriority.HIGH: "#3d2430",
    NotePriority.MEDIUM: "#3b3020",
    NotePriority.LOW: "#263038",
}
PRIORITY_SELECTED_COLORS = {
    NotePriority.HIGH: "#9D304C",
    NotePriority.MEDIUM: "#79500C",
    NotePriority.LOW: "#3A6273",
}

STYLESHEET = """
QWidget {
    color: #e6e9ef;
    font-family: "Segoe UI", "Arial";
    font-size: 10pt;
}
QWidget#devsnapWindow { background: #12141a; }
QWidget#workspace { background: #12141a; }
QWidget#projectSidebar { background: #101116; border-right: 1px solid #262831; }
QWidget#brandMark { background: #211d45; border-radius: 10px; }
QLabel#brandInitial { color: #A49AFF; font-size: 15pt; font-weight: 700; }
QLabel#brandName { font-size: 14pt; font-weight: 700; color: #eeeeF5; }
QLabel#sectionLabel { font-size: 8pt; font-weight: 600; color: #8690a1; }
QLabel#projectTitle { font-size: 19pt; font-weight: 700; color: #f2f1f8; }
QLabel#muted, QLabel#noteDate { color: #858a9b; font-size: 9pt; }
QLabel#emptyTitle { color: #e4e8ee; font-size: 13pt; font-weight: 600; }
QLabel#emptyDescription { color: #929daf; font-size: 10pt; }
QFrame#statusDot { background: #66FFAF; border-radius: 4px; }
QFrame#statusDot[state="recording"] { background: #f0a0aa; }
QFrame#statusDot[state="transcribing"], QFrame#statusDot[state="extracting"] { background: #FFA35F; }
QFrame#statusDot[state="idle"] { background: #9296a8; }
QLabel#statusLabel {
    color: #66FFAF; background: transparent;
    padding: 0; font-weight: 500; font-size: 10pt;
}
QLabel#statusLabel[state="recording"] {
    color: #f0a0aa; background: transparent;
}
QLabel#statusLabel[state="transcribing"], QLabel#statusLabel[state="extracting"] {
    color: #FFA35F; background: transparent;
}
QLabel#statusLabel[state="idle"] {
    color: #9296a8; background: transparent;
}
QFrame#shortcut { background: #211d40; border: 1px solid #443b78; border-radius: 10px; }
QLabel#shortcutTitle { color: #c8baff; font-size: 10pt; font-weight: 600; }
QLabel#shortcutText { color: #b8b0d3; font-size: 9pt; }
QFrame#rule { background: #292b34; }
QPushButton, QToolButton {
    color: #dce2eb; background: #20222d; border: 1px solid #343542;
    border-radius: 7px; padding: 6px 11px;
}
QPushButton:hover, QToolButton:hover { background: #2f2c45; border-color: #68618a; }
QPushButton:pressed, QToolButton:pressed { background: #252337; }
QPushButton:disabled, QToolButton:disabled { color: #697383; background: #171b23; border-color: #292e37; }
QPushButton:focus, QToolButton:focus { border-color: #7061FF; }
QPushButton#addProject { color: #d1c7f7; font-size: 14pt; padding: 0px; background: transparent; border: 1px solid #353440; }
QPushButton#addProject:hover { background: #2b2742; border-color: #7061FF; }
QPushButton#filterButton {
    color: #a0a5b5; background: #15171e; border: 1px solid #2b2e39;
    border-radius: 14px; padding: 6px 8px; min-height: 16px; font-size: 9pt;
}
QPushButton#filterButton:hover { color: #eaf1f5; background: #222431; border-color: #615b7a; }
QPushButton#filterButton:checked {
    color: #181923; background: #e8e8ef; border: 1px solid #e8e8ef; font-weight: 600;
}
QPushButton#filterButton:disabled { color: #687182; border-color: #292b34; }
QPushButton#filterButton:checked:disabled { background: #32313e; color: #a2a0af; }
QListWidget#projectList { background: transparent; border: none; outline: 0; }
QListWidget#projectList::item { border: 1px solid transparent; border-radius: 8px; margin: 2px 0px; }
QListWidget#projectList::item:hover { background: #1a1b24; }
QListWidget#projectList::item:selected { background: #20222c; border: 1px solid #2b2d39; }
QFrame#projectDot { background: #3c3d4b; border-radius: 4px; }
QFrame#projectDot[active="true"] { background: #66FFAF; }
QLabel#projectName { font-size: 10pt; font-weight: 600; }
QToolButton#projectMenu { border: none; background: transparent; color: #95a1b2; padding: 2px 8px; font-size: 14pt; }
QToolButton#projectMenu:hover { background: #333043; color: #e6e9ef; }
QToolButton#projectMenu::menu-indicator { image: none; }
QMenu { background: #1b1d27; border: 1px solid #3c4656; border-radius: 6px; padding: 4px; }
QMenu::item { padding: 7px 24px 7px 12px; border-radius: 4px; }
QMenu::item:selected { background: #2c3947; }
QFrame#noteCard { background: #191b24; border: 1px solid #2b2d38; border-radius: 13px; }
QFrame#noteCard[done="true"] { background: #161820; border-color: #272934; }
QTextEdit#noteContent {
    font-size: 12pt;
    color: #eeedf5;
    background: transparent;
    border: none;
    padding: 0;
}

QTextEdit#noteContent[done="true"] {
    color: #8e9aab;
    text-decoration: line-through;
}
QLabel#noteBadge { font-size: 9pt; font-weight: 600; border-radius: 8px; padding: 4px 8px; }
QLabel#noteBadge[kind="category"] { background: transparent; padding-left: 0; }
QToolButton#noteMenu {
    color: #9698aa; background: transparent; border: 1px solid transparent;
    padding: 1px 6px; font-size: 15pt; border-radius: 6px;
}
QToolButton#noteMenu:hover { background: #302c44; color: #e8e2fb; }
QToolButton#noteMenu::menu-indicator { image: none; }
QPushButton#noteAction {
    background: transparent; border: 1px solid transparent; color: #99a5b6;
    font-size: 9pt; padding: 4px 8px;
}
QPushButton#noteAction:hover { border-color: #3a4656; background: #222431; color: #eeedf5; }
QPushButton#deleteAction {
    background: transparent; border: 1px solid transparent; color: #99a5b6;
    font-size: 9pt; padding: 4px 8px;
}
QPushButton#deleteAction:hover { border-color: #70424b; background: #39252d; color: #f2a0b0; }
QCheckBox { color: #aeb8c7; spacing: 7px; font-size: 9pt; }
QCheckBox:disabled { color: #6c7684; }
QScrollArea#noteScroll { border: none; background: transparent; }
QWidget#noteListBody { background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #3b3d4d; border-radius: 4px; min-height: 25px; }
QScrollBar::handle:vertical:hover { background: #5c5778; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QFrame#transcriptPanel { background: #161820; border: 1px solid #2a2d36; border-radius: 10px; }
QPlainTextEdit#transcriptBox { background: transparent; border: none; color: #aeb9c8; font-size: 9pt; padding: 0; selection-background-color: #514679; }
QDialog, QMessageBox, QInputDialog { background: #1b1d27; color: #e6e9ef; }
QLineEdit, QPlainTextEdit, QComboBox {
    background: #14161e; color: #e6e9ef; border: 1px solid #383b49;
    border-radius: 7px; padding: 8px; selection-background-color: #4d4377;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #7061FF; }
QComboBox QAbstractItemView { background: #202733; color: #e6e9ef; selection-background-color: #50457b; }
QToolTip { background: #292b38; color: #e6e9ef; border: 1px solid #454857; padding: 5px; }
"""

# Category names share the same palette as the drawn category icons.
for category, color in CATEGORY_COLORS.items():
    STYLESHEET += (
        f'QLabel#noteBadge[kind="category"][tone="{category.value}"] '
        f"{{ color: {color}; background: transparent; }}\n"
    )

for priority, color in PRIORITY_COLORS.items():
    STYLESHEET += (
        f'QLabel#noteBadge[tone="{priority.value}"] '
        f"{{ color: {color}; background: {PRIORITY_BACKGROUNDS[priority]}; }}\n"
    )
