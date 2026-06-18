"""Module verification page."""

from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.app_config import active_debugging_port, load_config
from core.browser_session import BrowserSession
from ui.widgets.log_panel import LogPanel


class ModuleTestPage(QWidget):
    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("模块测试")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        group = QGroupBox("浏览器状态验收")
        row = QHBoxLayout(group)
        self._input_expected = QLineEdit()
        self._input_expected.setPlaceholderText("期望 URL 包含，例如 /messaging/inbox")
        row.addWidget(QLabel("成功条件"))
        row.addWidget(self._input_expected)
        btn = QPushButton("读取并验收")
        btn.clicked.connect(self._on_verify)
        row.addWidget(btn)
        layout.addWidget(group)

        self._log = LogPanel()
        layout.addWidget(self._log)

    def _on_verify(self) -> None:
        cfg = load_config()
        port = active_debugging_port(cfg)
        expected = self._input_expected.text().strip()
        if not port.isdigit():
            self._log.append_line("[FAIL] 请先配置调试端口")
            return
        if not expected:
            self._log.append_line("[FAIL] 请填写期望 URL 片段")
            return
        try:
            state = BrowserSession(int(port)).state()
            self._log.append_line(f"[OK] 当前 URL: {state['url']}")
            self._log.append_line(f"[OK] 当前标题: {state['title']}")
            if expected in (state["url"] or ""):
                self._log.append_line("[PASS] 浏览器状态符合预期")
            else:
                self._log.append_line("[FAIL] 浏览器状态不符合预期")
        except Exception as e:
            self._log.append_line(f"[FAIL] 验收失败: {e}")
