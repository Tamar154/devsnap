import sys

from PySide6.QtWidgets import QApplication, QWidget, QLabel, QPlainTextEdit, QVBoxLayout


def main() -> None:
    app = QApplication(sys.argv)

    window = QWidget()
    window.setWindowTitle("DevSnap")

    status_label = QLabel("🟢 Ready")

    transcript_box = QPlainTextEdit()
    transcript_box.setReadOnly(True)
    transcript_box.setPlaceholderText("Transcript will appear here")

    layout = QVBoxLayout(window)
    layout.addWidget(status_label)
    layout.addWidget(transcript_box)

    window.resize(500, 300)
    window.show()
    sys.exit(app.exec())
