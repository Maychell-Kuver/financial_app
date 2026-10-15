"""The single master-detail main window (PySide6).

Minimal shell for the bootstrap milestone: a titled QMainWindow that proves the
db→app integration launches. The month selector, expense table, and action bar
described in docs/arquitetura.md §9 land in the UI milestone.
"""

from PySide6.QtWidgets import QLabel, QMainWindow

_WINDOW_TITLE = "Finanças"


class MainWindow(QMainWindow):
    """Application main window. Content is filled in by the UI milestone."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(_WINDOW_TITLE)
        self.resize(900, 600)
        self.setCentralWidget(QLabel("Finanças — em construção"))
