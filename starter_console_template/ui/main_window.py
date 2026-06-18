"""Main window for the starter RPA console."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.pages.browser_launch_page import BrowserLaunchPage
from ui.pages.dashboard_page import DashboardPage
from ui.pages.exported_task_manager_page import ExportedTaskManagerPage
from ui.pages.module_manager_page import ModuleManagerPage
from ui.pages.store_launch_page import StoreLaunchPage
from ui.pages.task_manager_page import TaskManagerPage


class MainWindow(QMainWindow):
    """Lightweight console for launching, connecting, capturing, and verifying."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Modular RPA Console")
        self.resize(1200, 760)
        self._nav_buttons = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_stack(), 1)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(8, 0, 8, 16)
        layout.setSpacing(2)

        title = QLabel("RPA Console")
        title.setObjectName("AppTitle")
        layout.addWidget(title)

        section = QLabel("模块")
        section.setProperty("class", "SectionLabel")
        layout.addWidget(section)

        nav_items = (
            ("总控制台", False),
            ("浏览器启动", False),
            ("  店铺启动", True),
            ("模块管理", False),
            ("任务管理", False),
            ("子任务管理", False),
        )
        for index, item in enumerate(nav_items):
            text, ziniao_only = item
            btn = QPushButton(text)
            btn.setProperty("class", "NavItem")
            btn.setProperty("ziniao_only", ziniao_only)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, i=index: self._switch_page(i))
            self._nav_buttons.append(btn)
            layout.addWidget(btn)

        layout.addStretch()
        return sidebar

    def _build_stack(self) -> QStackedWidget:
        self._stack = QStackedWidget()
        self._stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._stack.addWidget(DashboardPage(self))
        self._stack.addWidget(BrowserLaunchPage(self))
        self._stack.addWidget(StoreLaunchPage(self))
        self._stack.addWidget(ModuleManagerPage(self))
        self._stack.addWidget(TaskManagerPage(self))
        self._stack.addWidget(ExportedTaskManagerPage(self))
        self._nav_buttons[0].setProperty("active", "true")
        self.refresh_navigation()
        return self._stack

    def _switch_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        page = self._stack.widget(index)
        if hasattr(page, "load_config"):
            page.load_config()
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", str(i == index).lower())
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def refresh_navigation(self) -> None:
        from core.app_config import load_config

        is_ziniao = load_config().get("browser_provider") == "ziniao_api"
        for index, btn in enumerate(self._nav_buttons):
            if btn.property("ziniao_only"):
                btn.setVisible(is_ziniao)
                if not is_ziniao and self._stack.currentIndex() == index:
                    self._switch_page(1)
