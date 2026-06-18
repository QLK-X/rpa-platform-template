"""Dashboard page."""

from PySide6.QtWidgets import QGroupBox, QLabel, QVBoxLayout, QWidget

from core.app_config import active_debugging_port, load_config
from core.module_registry import discover_modules


class DashboardPage(QWidget):
    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("总控制台")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        self._status = QLabel()
        self._status.setWordWrap(True)
        self._status.setMinimumWidth(0)
        group = QGroupBox("当前状态")
        group_layout = QVBoxLayout(group)
        group_layout.addWidget(self._status)
        layout.addWidget(group)

        modules_group = QGroupBox("已注册模块")
        self._modules_layout = QVBoxLayout(modules_group)
        layout.addWidget(modules_group)
        layout.addStretch()

    def load_config(self) -> None:
        cfg = load_config()
        provider = cfg.get("browser_provider") or "未设置"
        port_line = (
            f"紫鸟 API 端口: {cfg.get('ziniao_api_port') or cfg.get('port') or '未设置'}"
            if provider == "ziniao_api"
            else f"调试端口: {active_debugging_port(cfg) or '未设置'}"
        )
        full_rows = [
            f"浏览器类型: {provider}",
            f"浏览器路径: {cfg.get('browser_executable') or '未设置'}",
            port_line,
            f"当前连接端口: {active_debugging_port(cfg) or '未设置'}",
            f"当前店铺: {cfg.get('current_store') or '未设置'}",
            f"当前站点: {cfg.get('current_site') or '未设置'}",
            f"首页 URL: {cfg.get('current_home_url') or '未设置'}",
            f"业务 URL: {cfg.get('current_business_url') or '未设置'}",
        ]
        display_rows = [
            f"浏览器类型: {provider}",
            f"浏览器路径: {self._short_display(str(cfg.get('browser_executable') or '未设置'))}",
            port_line,
            f"当前连接端口: {active_debugging_port(cfg) or '未设置'}",
            f"当前店铺: {cfg.get('current_store') or '未设置'}",
            f"当前站点: {cfg.get('current_site') or '未设置'}",
            f"首页 URL: {self._short_display(str(cfg.get('current_home_url') or '未设置'))}",
            f"业务 URL: {self._short_display(str(cfg.get('current_business_url') or '未设置'))}",
        ]
        self._status.setText("\n".join(display_rows))
        self._status.setToolTip("\n".join(full_rows))
        self._reload_modules(cfg)

    @staticmethod
    def _short_display(value: str, limit: int = 120) -> str:
        text = str(value or "")
        if len(text) <= limit:
            return text
        keep = max(12, (limit - 3) // 2)
        return text[:keep] + "..." + text[-keep:]

    def _reload_modules(self, cfg: dict) -> None:
        while self._modules_layout.count():
            item = self._modules_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for module in discover_modules(cfg):
            state = "启用" if module.enabled else "停用"
            source = "内置" if module.built_in else "扩展"
            self._modules_layout.addWidget(
                QLabel(f"{module.id}: {module.name} [{state}/{source}] - {module.description}")
            )
