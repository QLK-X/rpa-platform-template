"""Manage standalone exported task packages."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.widgets.log_panel import LogPanel


APP_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = APP_ROOT.parent
EXPORTED_TASKS_DIR = PROJECT_ROOT / "exported_tasks"


@dataclass
class ExportedTaskPackage:
    path: Path
    name: str
    task_id: str = ""
    description: str = ""
    load_error: str = ""


class ExportedTaskManagerPage(QWidget):
    """Open or delete standalone task packages generated from platform tasks."""

    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._packages: list[ExportedTaskPackage] = []
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("子任务管理")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(16)

        list_group = QGroupBox("子任务列表")
        list_layout = QVBoxLayout(list_group)
        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_select)
        list_layout.addWidget(self._list)

        list_buttons = QHBoxLayout()
        self._btn_refresh = QPushButton("刷新")
        self._btn_refresh.clicked.connect(self.load_config)
        self._btn_open = QPushButton("打开所在文件夹")
        self._btn_open.clicked.connect(self._on_open_folder)
        self._btn_delete = QPushButton("删除子任务")
        self._btn_delete.clicked.connect(self._on_delete_package)
        list_buttons.addWidget(self._btn_refresh)
        list_buttons.addWidget(self._btn_open)
        list_buttons.addWidget(self._btn_delete)
        list_layout.addLayout(list_buttons)
        body.addWidget(list_group, 2)

        detail_group = QGroupBox("子任务详情")
        detail_layout = QVBoxLayout(detail_group)
        self._detail = QTextEdit()
        self._detail.setReadOnly(True)
        detail_layout.addWidget(self._detail)
        body.addWidget(detail_group, 3)

        layout.addLayout(body, 1)

        self._log = LogPanel()
        layout.addWidget(self._log)

    def load_config(self) -> None:
        self._packages = self._scan_packages()
        self._reload_list()
        self._log.append_line(f"[OK] 已加载 {len(self._packages)} 个子任务")

    def _scan_packages(self) -> list[ExportedTaskPackage]:
        EXPORTED_TASKS_DIR.mkdir(parents=True, exist_ok=True)
        packages: list[ExportedTaskPackage] = []
        for path in sorted(EXPORTED_TASKS_DIR.iterdir(), key=lambda item: item.name.lower()):
            if not path.is_dir():
                continue
            packages.append(self._load_package(path))
        return packages

    def _load_package(self, path: Path) -> ExportedTaskPackage:
        task_path = path / "config" / "task.json"
        if not task_path.exists():
            return ExportedTaskPackage(path=path, name=path.name, load_error="缺少 config/task.json")
        try:
            raw = json.loads(task_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config/task.json 必须是 JSON 对象")
            return ExportedTaskPackage(
                path=path,
                name=str(raw.get("name") or path.name),
                task_id=str(raw.get("id") or path.name),
                description=str(raw.get("description") or ""),
            )
        except Exception as exc:
            return ExportedTaskPackage(path=path, name=path.name, load_error=str(exc))

    def _reload_list(self) -> None:
        current_path = str(self._current_package().path) if self._current_package() else ""
        self._list.clear()
        selected = 0
        for index, package in enumerate(self._packages):
            suffix = " [异常]" if package.load_error else ""
            item = QListWidgetItem(f"{package.name}{suffix}")
            item.setData(Qt.UserRole, str(package.path))
            item.setToolTip(str(package.path))
            self._list.addItem(item)
            if current_path and str(package.path) == current_path:
                selected = index
        if self._packages:
            self._list.setCurrentRow(selected)
        else:
            self._detail.setPlainText(f"未发现子任务目录。\n\n默认目录：{EXPORTED_TASKS_DIR}")
            self._set_buttons_enabled(False)

    def _on_select(self, row: int) -> None:
        package = self._current_package()
        if not package:
            self._detail.clear()
            self._set_buttons_enabled(False)
            return
        self._set_buttons_enabled(True)
        lines = [
            f"名称: {package.name}",
            f"任务 ID: {package.task_id or '未读取'}",
            f"路径: {package.path}",
            f"配置目录: {package.path / 'config'}",
            f"日志目录: {package.path / 'logs'}",
            f"输出目录: {package.path / 'outputs'}",
        ]
        if package.description:
            lines.extend(["", "说明:", package.description])
        if package.load_error:
            lines.extend(["", "加载异常:", package.load_error])
        self._detail.setPlainText("\n".join(lines))

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self._btn_open.setEnabled(enabled)
        self._btn_delete.setEnabled(enabled)

    def _on_open_folder(self) -> None:
        package = self._current_package()
        if not package:
            return
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(package.path)))
        if opened:
            self._log.append_line(f"[OK] 已打开子任务文件夹: {package.path}")
        else:
            self._log.append_line(f"[FAIL] 打开文件夹失败: {package.path}")

    def _on_delete_package(self) -> None:
        package = self._current_package()
        if not package:
            return
        result = QMessageBox.question(
            self,
            "删除子任务",
            f"确定删除子任务“{package.name}”吗？\n\n{package.path}\n\n此操作会删除整个导出目录。",
        )
        if result != QMessageBox.Yes:
            return
        try:
            resolved = package.path.resolve()
            root = EXPORTED_TASKS_DIR.resolve()
            try:
                resolved.relative_to(root)
            except ValueError as exc:
                raise RuntimeError("目标目录不在 exported_tasks 下，已拒绝删除")
            shutil.rmtree(resolved)
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", str(exc))
            self._log.append_line(f"[FAIL] 删除子任务失败: {exc}")
            return
        self._log.append_line(f"[OK] 已删除子任务: {package.name}")
        self.load_config()

    def _current_package(self) -> ExportedTaskPackage | None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._packages):
            return None
        return self._packages[row]
