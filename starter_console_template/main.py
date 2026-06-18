"""Starter console entry for modular RPA projects."""

import logging
import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow

BASE_DIR = Path(__file__).resolve().parent


def _setup_dirs() -> None:
    for name in ("config_data", "logs", "html_samples/interactive_runs"):
        os.makedirs(name, exist_ok=True)


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler("logs/app.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def _load_stylesheet(app: QApplication) -> None:
    qss_path = BASE_DIR / "styles" / "global.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))


def main() -> None:
    os.chdir(BASE_DIR)
    _setup_dirs()
    _setup_logging()

    app = QApplication(sys.argv)
    app.setApplicationName("Modular RPA Console")
    _load_stylesheet(app)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
