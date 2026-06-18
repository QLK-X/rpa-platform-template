"""Reusable log panel widget."""

from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy


class LogPanel(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setObjectName("LogPanel")
        self.setMinimumHeight(80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def append_line(self, text: str) -> None:
        self.appendPlainText(str(text))
