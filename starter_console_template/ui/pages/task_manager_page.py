"""Task workflow manager page."""

import json
import threading
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QFrame,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.app_config import load_config, save_config
from core.browser_provider import get_provider
from core.module_registry import (
    FAILURE_STRATEGY_OPTIONS,
    ModuleInfo,
    config_fields_for_module,
    discover_modules,
    failure_strategy_label,
    option_label,
    option_labels,
)
from core.task_store import (
    TaskDefinition,
    TaskStep,
    delete_task,
    list_tasks,
    new_failure_handler,
    new_step,
    new_task,
    save_task,
)
from core.workflow_engine import WorkflowEngine, WorkflowRunOptions
from ui.widgets.log_panel import LogPanel


PLATFORM_ROOT = Path(__file__).resolve().parents[2]


def _split_multi_value(value: str) -> set[str]:
    return {item.strip() for item in str(value or "").split(",") if item.strip()}


class MultiSelectWidget(QWidget):
    """Searchable check-list used by task step module config."""

    def __init__(self, options: tuple[tuple[str, str], ...], current_value: str, parent=None):
        super().__init__(parent)
        selected = _split_multi_value(current_value)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        self._search = QLineEdit()
        self._search.setPlaceholderText("搜索选项")
        self._search.textChanged.connect(self._apply_filter)
        top.addWidget(self._search)

        self._btn_select_all = QPushButton("全选")
        self._btn_select_all.clicked.connect(lambda: self._set_all(Qt.Checked))
        top.addWidget(self._btn_select_all)

        self._btn_clear = QPushButton("清空")
        self._btn_clear.clicked.connect(lambda: self._set_all(Qt.Unchecked))
        top.addWidget(self._btn_clear)
        layout.addLayout(top)

        self._list = QListWidget()
        self._list.setMinimumHeight(120)
        self._list.setMaximumHeight(180)
        for value, label in options:
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, value)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if value in selected else Qt.Unchecked)
            self._list.addItem(item)
        layout.addWidget(self._list)

    def value(self) -> str:
        values: list[str] = []
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.checkState() == Qt.Checked:
                values.append(str(item.data(Qt.UserRole) or ""))
        return ",".join(value for value in values if value)

    def _set_all(self, state: Qt.CheckState) -> None:
        for row in range(self._list.count()):
            self._list.item(row).setCheckState(state)

    def _apply_filter(self, text: str) -> None:
        keyword = text.strip().lower()
        for row in range(self._list.count()):
            item = self._list.item(row)
            value = str(item.data(Qt.UserRole) or "")
            haystack = f"{item.text()} {value}".lower()
            item.setHidden(bool(keyword) and keyword not in haystack)


class SaveFilePathWidget(QWidget):
    """Line edit with an .xlsx save-file picker for task step config."""

    def __init__(self, current_value: str, placeholder: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._edit = QLineEdit(current_value)
        self._edit.setPlaceholderText(placeholder)
        layout.addWidget(self._edit, 1)

        self._browse = QPushButton("选择...")
        self._browse.clicked.connect(self._select_file)
        layout.addWidget(self._browse)

    def value(self) -> str:
        return self._edit.text().strip()

    def _select_file(self) -> None:
        initial = self.value() or str(Path.cwd() / "outputs" / "提交记录.xlsx")
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "选择提交记录 Excel 文件",
            initial,
            "Excel 工作簿 (*.xlsx)",
        )
        if selected:
            path = Path(selected)
            if path.suffix.lower() != ".xlsx":
                path = path.with_suffix(".xlsx")
            self._edit.setText(str(path))


class DirectoryPathWidget(QWidget):
    """Line edit with a directory picker for task step output directories."""

    def __init__(self, current_value: str, placeholder: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._edit = QLineEdit(current_value)
        self._edit.setPlaceholderText(placeholder)
        layout.addWidget(self._edit, 1)

        self._browse = QPushButton("选择目录...")
        self._browse.clicked.connect(self._select_directory)
        layout.addWidget(self._browse)

    def value(self) -> str:
        return self._edit.text().strip()

    def _select_directory(self) -> None:
        initial = self.value() or str(Path.cwd() / "outputs")
        selected = QFileDialog.getExistingDirectory(self, "选择输出目录", initial)
        if selected:
            self._edit.setText(selected)


class ExecutablePathWidget(QWidget):
    """Editable executable path with browse and provider detection actions."""

    def __init__(self, current_value: str, placeholder: str, provider_key_getter, parent=None):
        super().__init__(parent)
        self._provider_key_getter = provider_key_getter

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._edit = QLineEdit(current_value)
        self._edit.setPlaceholderText(placeholder)
        layout.addWidget(self._edit, 1)

        self._browse = QPushButton("选择...")
        self._browse.clicked.connect(self._select_file)
        layout.addWidget(self._browse)

        self._detect = QPushButton("自动检测")
        self._detect.clicked.connect(self._detect_executable)
        layout.addWidget(self._detect)

    def value(self) -> str:
        return self._edit.text().strip()

    def set_value(self, value: str) -> None:
        self._edit.setText(str(value or ""))

    def _select_file(self) -> None:
        current = self.value()
        initial = str(Path(current).parent) if current else str(Path.cwd())
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "选择浏览器启动文件",
            initial,
            "可执行文件 (*.exe);;所有文件 (*)",
        )
        if selected:
            self.set_value(selected)

    def _detect_executable(self) -> None:
        provider_key = str(self._provider_key_getter() or "").strip()
        try:
            executable, details = get_provider(provider_key).detect_executable()
        except Exception as exc:
            QMessageBox.warning(self, "自动检测失败", str(exc))
            return
        if executable:
            self.set_value(executable)
            QMessageBox.information(self, "自动检测完成", f"已检测到：\n{executable}")
            return
        message = "\n".join(details[-5:]) if details else "未检测到可用的浏览器启动文件。"
        QMessageBox.warning(self, "自动检测失败", message)


class ExportRequiredReviewDialog(QDialog):
    """Customize exported task fields before generating a standalone task."""

    def __init__(self, rows: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("导出参数定制")
        self.resize(1000, 560)
        self._rows = rows
        self._current_index = -1
        self._required_items: list[QTableWidgetItem] = []
        self._default_input: QWidget | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(16)

        title = QLabel("导出参数定制")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)

        description = QLabel(
            "请确认独立子任务启动前的必填状态、默认值、占位提示和帮助说明。"
            "字段名称仍由模块定义，不在这里定制。"
        )
        description.setWordWrap(True)
        description.setStyleSheet("color: #6B6B6B;")
        layout.addWidget(description)

        body = QHBoxLayout()
        body.setSpacing(16)
        layout.addLayout(body, 1)

        self._table = QTableWidget(len(self._rows), 4)
        self._table.setHorizontalHeaderLabels(["字段名称", "来源", "必填", "默认值"])
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setAlternatingRowColors(False)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._table.setColumnWidth(2, 64)
        self._table.itemChanged.connect(self._on_table_item_changed)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)

        for row_index, row in enumerate(self._rows):
            label_item = QTableWidgetItem(str(row.get("label") or row.get("key") or ""))
            source_item = QTableWidgetItem(str(row.get("_source") or "任务参数"))
            required_item = QTableWidgetItem()
            required_item.setFlags(
                Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable
                if not row.get("_fixed_required")
                else Qt.ItemIsUserCheckable
            )
            required_item.setCheckState(
                Qt.Checked if row.get("required") else Qt.Unchecked
            )
            if row.get("_fixed_required"):
                required_item.setToolTip("固定必填参数，不允许取消。")
            default_item = QTableWidgetItem(self._default_summary(row))

            self._table.setItem(row_index, 0, label_item)
            self._table.setItem(row_index, 1, source_item)
            self._table.setItem(row_index, 2, required_item)
            self._table.setItem(row_index, 3, default_item)
            self._table.setRowHeight(row_index, 36)
            self._required_items.append(required_item)

        body.addWidget(self._table, 3)

        editor = QGroupBox("字段定制")
        editor_layout = QFormLayout(editor)
        editor_layout.setLabelAlignment(Qt.AlignLeft)
        self._field_name = QLabel("")
        self._field_key = QLabel("")
        self._field_key.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._default_host = QWidget()
        self._default_layout = QVBoxLayout(self._default_host)
        self._default_layout.setContentsMargins(0, 0, 0, 0)
        self._default_layout.setSpacing(0)
        self._placeholder = QLineEdit()
        self._placeholder.textChanged.connect(self._update_current_row_from_editor)
        self._help_text = QTextEdit()
        self._help_text.setMinimumHeight(130)
        self._help_text.textChanged.connect(self._update_current_row_from_editor)
        editor_layout.addRow("字段名称", self._field_name)
        editor_layout.addRow("参数 key", self._field_key)
        editor_layout.addRow("默认值", self._default_host)
        editor_layout.addRow("占位提示", self._placeholder)
        editor_layout.addRow("帮助说明", self._help_text)
        body.addWidget(editor, 2)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("确认并导出")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self._rows:
            self._table.selectRow(0)

    def _on_selection_changed(self) -> None:
        items = self._table.selectedItems()
        if not items:
            return
        self._load_editor(items[0].row())

    def _load_editor(self, row_index: int) -> None:
        self._current_index = row_index
        row = self._rows[row_index]
        self._field_name.setText(str(row.get("label") or ""))
        self._field_key.setText(str(row.get("key") or ""))
        self._set_default_input(row)
        self._placeholder.blockSignals(True)
        self._placeholder.setText(str(row.get("placeholder") or ""))
        self._placeholder.blockSignals(False)
        self._help_text.blockSignals(True)
        self._help_text.setPlainText(str(row.get("help_text") or ""))
        self._help_text.blockSignals(False)

    def _set_default_input(self, row: dict) -> None:
        while self._default_layout.count():
            item = self._default_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        current = str(row.get("default") or "")
        if not row.get("_default_editable", True):
            widget = QLineEdit("")
            widget.setPlaceholderText("密码字段不开放默认值")
            widget.setEnabled(False)
        elif row.get("widget") == "combo":
            combo = QComboBox()
            combo.addItem("留空", "")
            for option in row.get("options") or []:
                combo.addItem(str(option.get("label") or option.get("value") or ""), str(option.get("value") or ""))
            index = combo.findData(current)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.currentIndexChanged.connect(self._update_current_row_from_editor)
            widget = combo
        else:
            widget = QLineEdit(current)
            if row.get("widget") == "multi_select":
                widget.setPlaceholderText("多个值用英文逗号分隔，例如 UK,DE,FR")
            widget.textChanged.connect(self._update_current_row_from_editor)
        self._default_input = widget
        self._default_layout.addWidget(widget)

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 2:
            return
        row = self._rows[item.row()]
        if row.get("_fixed_required"):
            item.setCheckState(Qt.Checked)
            return
        row["required"] = item.checkState() == Qt.Checked

    def _update_current_row_from_editor(self) -> None:
        if self._current_index < 0:
            return
        row = self._rows[self._current_index]
        if self._default_input and row.get("_default_editable", True):
            if isinstance(self._default_input, QComboBox):
                row["default"] = str(self._default_input.currentData() or "")
            elif isinstance(self._default_input, QLineEdit):
                row["default"] = self._default_input.text().strip()
        row["placeholder"] = self._placeholder.text()
        row["help_text"] = self._help_text.toPlainText()
        summary_item = self._table.item(self._current_index, 3)
        if summary_item:
            summary_item.setText(self._default_summary(row))

    def _default_summary(self, row: dict) -> str:
        value = str(row.get("default") or "").strip()
        if not row.get("_default_editable", True):
            return "不开放"
        if not value:
            return "留空"
        return value if len(value) <= 32 else value[:29] + "..."

    def validate_customization(self) -> bool:
        for index, row in enumerate(self._rows):
            default = str(row.get("default") or "").strip()
            if not default:
                continue
            options = [str(option.get("value") or "") for option in row.get("options") or []]
            if row.get("widget") == "combo" and default not in options:
                QMessageBox.warning(
                    self,
                    "默认值无效",
                    f"「{row.get('label') or row.get('key')}」的默认值必须从选项中选择，或留空。",
                )
                self._table.selectRow(index)
                return False
            if row.get("widget") == "multi_select":
                invalid = [
                    item
                    for item in (part.strip() for part in default.split(","))
                    if item and item not in options
                ]
                if invalid:
                    QMessageBox.warning(
                        self,
                        "默认值无效",
                        f"「{row.get('label') or row.get('key')}」包含无效选项：{', '.join(invalid)}",
                    )
                    self._table.selectRow(index)
                    return False
        return True

    def accept(self) -> None:
        self._update_current_row_from_editor()
        if not self.validate_customization():
            return
        super().accept()

    def overrides(self) -> dict[str, dict]:
        overrides: dict[str, dict] = {}
        for row, item in zip(self._rows, self._required_items):
            key = str(row["key"])
            item_override: dict = {}
            if not row.get("_fixed_required"):
                required = item.checkState() == Qt.Checked
                inferred_required = bool(row.get("_inferred_required"))
                if required != inferred_required:
                    item_override["required"] = required
            for attr, base_key in (
                ("default", "_base_default"),
                ("placeholder", "_base_placeholder"),
                ("help_text", "_base_help_text"),
            ):
                if attr == "default" and not row.get("_default_editable", True):
                    continue
                value = str(row.get(attr) or "")
                base = str(row.get(base_key) or "")
                if value != base:
                    item_override[attr] = value
            if item_override:
                overrides[key] = item_override
        return overrides


class StepConfigDialog(QDialog):
    """Edit task step metadata and module config."""

    def __init__(self, step: TaskStep, module: ModuleInfo | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("配置任务步骤")
        self._step = step
        self._module = module
        self._config_inputs: dict[str, QWidget] = {}
        self._advanced_visible = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._name = QLineEdit(self._step.display_name)
        form.addRow("步骤名称", self._name)

        self._enabled = QCheckBox("启用此步骤")
        self._enabled.setChecked(self._step.enabled)
        form.addRow("", self._enabled)

        self._failure = QComboBox()
        for value, label in FAILURE_STRATEGY_OPTIONS:
            self._failure.addItem(label, value)
        index = self._failure.findData(self._step.on_failure)
        self._failure.setCurrentIndex(index if index >= 0 else 0)
        form.addRow("失败策略", self._failure)
        layout.addLayout(form)

        config_group = QGroupBox("模块参数")
        config_layout = QFormLayout(config_group)
        fields = config_fields_for_module(self._module)
        for field_def in fields:
            current_value = str(self._step.config.get(field_def.key, field_def.default))
            if field_def.field_type == "multi_select":
                widget = MultiSelectWidget(field_def.options, current_value)
            elif field_def.field_type == "save_file":
                widget = SaveFilePathWidget(current_value, field_def.placeholder)
            elif field_def.field_type == "select_directory":
                widget = DirectoryPathWidget(current_value, field_def.placeholder)
            elif field_def.field_type == "select_executable":
                widget = ExecutablePathWidget(
                    current_value,
                    field_def.placeholder,
                    self._selected_browser_provider,
                )
            elif field_def.options:
                widget = QComboBox()
                for value, label in field_def.options:
                    widget.addItem(label, value)
                index = widget.findData(current_value)
                widget.setCurrentIndex(index if index >= 0 else 0)
            else:
                widget = QLineEdit(current_value)
                widget.setPlaceholderText(field_def.placeholder)
            if field_def.help_text:
                widget.setToolTip(field_def.help_text)
            self._config_inputs[field_def.key] = widget
            config_layout.addRow(field_def.label, widget)
        if not fields:
            config_layout.addRow(QLabel("此模块不需要额外参数。"))
        layout.addWidget(config_group)

        self._btn_advanced = QPushButton("显示高级配置")
        self._btn_advanced.clicked.connect(self._toggle_advanced)
        layout.addWidget(self._btn_advanced)

        self._extra_group = QGroupBox("高级配置")
        extra_layout = QVBoxLayout(self._extra_group)
        known_keys = set(self._config_inputs)
        extra_config = {key: value for key, value in self._step.config.items() if key not in known_keys}
        self._extra = QTextEdit()
        self._extra.setPlaceholderText('开发者可选：例如 {"timeout": 30}')
        self._extra.setPlainText(json.dumps(extra_config, ensure_ascii=False, indent=2) if extra_config else "{}")
        extra_layout.addWidget(QLabel("仅开发者需要填写。普通使用者保持默认即可。"))
        extra_layout.addWidget(self._extra)
        self._extra_group.setVisible(False)
        layout.addWidget(self._extra_group)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _toggle_advanced(self) -> None:
        self._advanced_visible = not self._advanced_visible
        self._extra_group.setVisible(self._advanced_visible)
        self._btn_advanced.setText("隐藏高级配置" if self._advanced_visible else "显示高级配置")

    def _on_accept(self) -> None:
        name = self._name.text().strip()
        if not name:
            QMessageBox.warning(self, "必填项缺失", "请填写步骤名称")
            return

        try:
            extra = json.loads(self._extra.toPlainText().strip() or "{}")
        except json.JSONDecodeError as exc:
            QMessageBox.warning(self, "高级配置格式错误", str(exc))
            return
        if not isinstance(extra, dict):
            QMessageBox.warning(self, "高级配置格式错误", "高级配置必须是 JSON 对象")
            return

        config = dict(extra)
        fields_by_key = {field.key: field for field in config_fields_for_module(self._module)}
        for key, widget in self._config_inputs.items():
            if isinstance(widget, MultiSelectWidget):
                config[key] = widget.value()
            elif isinstance(widget, (SaveFilePathWidget, DirectoryPathWidget, ExecutablePathWidget)):
                config[key] = widget.value()
            elif isinstance(widget, QComboBox):
                config[key] = str(widget.currentData() or "")
            elif isinstance(widget, QLineEdit):
                config[key] = widget.text().strip()
            field = fields_by_key.get(key)
            if field and field.field_type == "multi_select" and field.options and not config.get(key):
                QMessageBox.warning(self, "必填项缺失", f"请至少勾选一个「{field.label}」")
                return

        self._step.display_name = name
        self._step.enabled = self._enabled.isChecked()
        self._step.on_failure = str(self._failure.currentData() or "stop")
        self._step.config = config
        self.accept()

    def _selected_browser_provider(self) -> str:
        widget = self._config_inputs.get("browser_provider")
        if isinstance(widget, QComboBox):
            return str(widget.currentData() or "")
        return str(self._step.config.get("browser_provider") or "ziniao_api")


class FailureHandlerDialog(QDialog):
    """Select a failure-handler module and set its retry count."""

    def __init__(self, handler_modules: list[ModuleInfo], parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加故障处理器")
        self._build_ui(handler_modules)

    def _build_ui(self, handler_modules: list[ModuleInfo]) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._module_combo = QComboBox()
        for m in handler_modules:
            self._module_combo.addItem(m.visible_name, m.id)
        form.addRow("故障处理模块", self._module_combo)

        self._retries = QSpinBox()
        self._retries.setRange(1, 10)
        self._retries.setValue(1)
        self._retries.setSuffix(" 次")
        form.addRow("恢复后最多重试", self._retries)

        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def result_handler(self) -> tuple[str, int]:
        return str(self._module_combo.currentData() or ""), self._retries.value()


class TaskRunnerWorker(QThread):
    """Thin QThread wrapper around the shared workflow engine."""

    log = Signal(str)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(
        self,
        task: TaskDefinition,
        allow_risky_action: bool = False,
        risk_confirmation: str = "",
    ):
        super().__init__()
        self._task = task
        self._stop_event = threading.Event()
        self._allow_risky_action = allow_risky_action
        self._risk_confirmation = risk_confirmation
        self._engine: WorkflowEngine | None = None

    def request_stop(self) -> None:
        self._stop_event.set()
        if self._engine:
            self._engine.request_stop()

    def run(self) -> None:
        try:
            self._engine = WorkflowEngine(
                self._task,
                runtime_root=PLATFORM_ROOT,
                stop_event=self._stop_event,
                log=self.log.emit,
                options=WorkflowRunOptions(
                    source="task",
                    allow_risky_action=self._allow_risky_action,
                    risk_confirmation=self._risk_confirmation,
                ),
            )
            self._engine.run()
            self.finished_ok.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self._engine = None


class TaskManagerPage(QWidget):
    """Create, arrange, and run task steps from registered modules."""

    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._tasks: list[TaskDefinition] = []
        self._modules: list[ModuleInfo] = []
        self._handler_modules: list[ModuleInfo] = []
        self._filtered_modules: list[ModuleInfo] = []
        self._module_selection_order: list[str] = []
        self._reloading_module_list = False
        self._worker: TaskRunnerWorker | None = None
        self._loading = False
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("任务管理")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(16)

        left = QGroupBox("任务列表")
        left_layout = QVBoxLayout(left)
        self._task_list = QListWidget()
        self._task_list.currentRowChanged.connect(self._on_task_selected)
        left_layout.addWidget(self._task_list)
        left_buttons = QHBoxLayout()
        self._btn_new = QPushButton("新建")
        self._btn_new.clicked.connect(self._on_new_task)
        self._btn_delete = QPushButton("删除")
        self._btn_delete.clicked.connect(self._on_delete_task)
        left_buttons.addWidget(self._btn_new)
        left_buttons.addWidget(self._btn_delete)
        left_layout.addLayout(left_buttons)
        body.addWidget(left, 2)

        right = QGroupBox("任务详情")
        right_outer_layout = QVBoxLayout(right)
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_content = QWidget()
        right_layout = QVBoxLayout(right_content)
        right_layout.setSpacing(10)
        right_scroll.setWidget(right_content)
        right_outer_layout.addWidget(right_scroll)

        right_layout.addWidget(QLabel("任务名称"))
        self._task_name = QLineEdit()
        right_layout.addWidget(self._task_name)

        self._task_enabled = QCheckBox("启用此任务")
        right_layout.addWidget(self._task_enabled)

        right_layout.addWidget(QLabel("任务说明"))
        self._task_description = QTextEdit()
        self._task_description.setFixedHeight(80)
        right_layout.addWidget(self._task_description)

        module_group = QGroupBox("添加模块步骤")
        module_layout = QVBoxLayout(module_group)
        module_layout.addWidget(QLabel("搜索模块"))
        self._module_search = QLineEdit()
        self._module_search.setPlaceholderText("输入模块名称、ID 或描述")
        self._module_search.textChanged.connect(self._reload_module_combo)
        module_layout.addWidget(self._module_search)

        module_layout.addWidget(QLabel("选择模块（可多选，按点选顺序添加）"))
        self._module_select_list = QListWidget()
        self._module_select_list.setMinimumHeight(140)
        self._module_select_list.setMaximumHeight(180)
        self._module_select_list.setSelectionMode(QListWidget.MultiSelection)
        self._module_select_list.itemSelectionChanged.connect(self._on_module_selection_changed)
        module_layout.addWidget(self._module_select_list)

        module_row = QHBoxLayout()
        self._btn_add_step = QPushButton("添加选中模块步骤")
        self._btn_add_step.clicked.connect(self._on_add_step)
        module_row.addStretch()
        module_row.addWidget(self._btn_add_step)
        module_layout.addLayout(module_row)
        right_layout.addWidget(module_group)

        step_group = QGroupBox("任务步骤队列（按顺序执行）")
        step_layout = QVBoxLayout(step_group)
        self._step_list = QListWidget()
        self._step_list.setMinimumHeight(260)
        self._step_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._step_list.currentRowChanged.connect(self._on_step_selected)
        self._step_list.itemDoubleClicked.connect(self._on_edit_step)
        step_layout.addWidget(self._step_list)

        step_buttons = QHBoxLayout()
        self._btn_up = QPushButton("上移")
        self._btn_down = QPushButton("下移")
        self._btn_remove_step = QPushButton("移除步骤")
        self._btn_up.clicked.connect(self._on_step_up)
        self._btn_down.clicked.connect(self._on_step_down)
        self._btn_remove_step.clicked.connect(self._on_remove_step)
        step_buttons.addWidget(self._btn_up)
        step_buttons.addWidget(self._btn_down)
        step_buttons.addWidget(self._btn_remove_step)
        step_layout.addLayout(step_buttons)
        right_layout.addWidget(step_group)

        detail_group = QGroupBox("步骤详情")
        detail_layout = QVBoxLayout(detail_group)
        self._step_detail = QTextEdit()
        self._step_detail.setReadOnly(True)
        self._step_detail.setMinimumHeight(110)
        self._step_detail.setMaximumHeight(150)
        detail_layout.addWidget(self._step_detail)
        right_layout.addWidget(detail_group)

        handlers_group = QGroupBox("故障处理器")
        handlers_layout = QVBoxLayout(handlers_group)
        self._handler_list = QListWidget()
        self._handler_list.setMinimumHeight(70)
        self._handler_list.setMaximumHeight(110)
        self._handler_list.setToolTip("步骤失败时按顺序尝试这些处理器；处理器恢复成功后将重试失败的步骤。")
        handlers_layout.addWidget(self._handler_list)
        handler_btn_row = QHBoxLayout()
        self._btn_add_handler = QPushButton("添加处理器")
        self._btn_add_handler.clicked.connect(self._on_add_handler)
        self._btn_remove_handler = QPushButton("移除处理器")
        self._btn_remove_handler.clicked.connect(self._on_remove_handler)
        handler_btn_row.addWidget(self._btn_add_handler)
        handler_btn_row.addWidget(self._btn_remove_handler)
        handler_btn_row.addStretch()
        handlers_layout.addLayout(handler_btn_row)
        right_layout.addWidget(handlers_group)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self._btn_save = QPushButton("保存任务")
        self._btn_save.clicked.connect(self._on_save_task)
        self._btn_export = QPushButton("导出子任务")
        self._btn_export.clicked.connect(self._on_export_task)
        self._btn_start = QPushButton("启动任务")
        self._btn_start.clicked.connect(self._on_start_task)
        self._btn_stop = QPushButton("停止任务")
        self._btn_stop.clicked.connect(self._on_stop_task)
        self._btn_stop.setEnabled(False)
        action_row.addWidget(self._btn_save)
        action_row.addWidget(self._btn_export)
        action_row.addWidget(self._btn_start)
        action_row.addWidget(self._btn_stop)
        right_layout.addLayout(action_row)

        body.addWidget(right, 4)
        layout.addLayout(body, 1)

        self._log = LogPanel()
        layout.addWidget(self._log)

    def load_config(self) -> None:
        self._loading = True
        cfg = load_config()
        all_modules = [m for m in discover_modules(cfg) if not m.load_error and m.enabled]
        self._modules = [m for m in all_modules if m.category != "failure_handler"]
        self._handler_modules = [m for m in all_modules if m.category == "failure_handler"]
        self._tasks = list_tasks()
        self._reload_task_list()
        self._reload_module_combo()
        self._loading = False
        self._log.append_line(f"[OK] 已加载 {len(self._tasks)} 个任务")

    def _reload_task_list(self) -> None:
        current_id = self._current_task().id if self._current_task() else ""
        self._task_list.clear()
        selected = 0
        for index, task in enumerate(self._tasks):
            state = "启用" if task.enabled else "停用"
            item = QListWidgetItem(f"{task.name} [{state}]")
            item.setData(Qt.UserRole, task.id)
            if task.load_error:
                item.setToolTip(task.load_error)
            self._task_list.addItem(item)
            if current_id and task.id == current_id:
                selected = index
        if self._tasks:
            self._task_list.setCurrentRow(selected)
        else:
            self._clear_task_detail()

    def _reload_module_combo(self) -> None:
        keyword = self._module_search.text().strip().lower() if hasattr(self, "_module_search") else ""
        self._filtered_modules = [module for module in self._modules if self._module_matches(module, keyword)]
        if not hasattr(self, "_module_select_list"):
            return
        selected_ids = set(self._module_selection_order)
        visible_ids = {module.id for module in self._filtered_modules}
        self._module_selection_order = [module_id for module_id in self._module_selection_order if module_id in visible_ids]
        self._reloading_module_list = True
        self._module_select_list.clear()
        for module in self._filtered_modules:
            item = QListWidgetItem(f"{module.visible_name}  ({module.id})")
            item.setData(Qt.UserRole, module.id)
            item.setToolTip(module.description or module.id)
            self._module_select_list.addItem(item)
            item.setSelected(module.id in selected_ids)
        self._reloading_module_list = False

    def _on_module_selection_changed(self) -> None:
        if self._reloading_module_list:
            return
        selected_ids = set(self._selected_module_ids())
        for module_id in self._selected_module_ids_in_visual_order():
            if module_id not in self._module_selection_order:
                self._module_selection_order.append(module_id)
        self._module_selection_order = [
            module_id for module_id in self._module_selection_order if module_id in selected_ids
        ]

    def _selected_module_ids(self) -> list[str]:
        return [
            str(item.data(Qt.UserRole) or "")
            for item in self._module_select_list.selectedItems()
            if str(item.data(Qt.UserRole) or "")
        ]

    def _selected_module_ids_in_visual_order(self) -> list[str]:
        selected_ids = set(self._selected_module_ids())
        result: list[str] = []
        for row in range(self._module_select_list.count()):
            module_id = str(self._module_select_list.item(row).data(Qt.UserRole) or "")
            if module_id in selected_ids:
                result.append(module_id)
        return result

    def _selected_modules_in_order(self) -> list[ModuleInfo]:
        module_map = {module.id: module for module in self._filtered_modules}
        return [
            module_map[module_id]
            for module_id in self._module_selection_order
            if module_id in module_map
        ]

    @staticmethod
    def _module_matches(module: ModuleInfo, keyword: str) -> bool:
        if not keyword:
            return True
        haystack = " ".join(
            [module.id, module.name, module.visible_name, module.description, module.category]
        ).lower()
        return keyword in haystack

    def _on_task_selected(self, row: int) -> None:
        task = self._current_task()
        if not task:
            self._clear_task_detail()
            return
        self._loading = True
        self._task_name.setText(task.name)
        self._task_enabled.setChecked(task.enabled)
        self._task_description.setPlainText(task.description)
        self._reload_step_list(task)
        self._reload_handler_list(task)
        self._loading = False

    def _reload_step_list(self, task: TaskDefinition) -> None:
        self._step_list.clear()
        for step in task.steps:
            state = "启用" if step.enabled else "停用"
            self._step_list.addItem(f"{step.display_name or step.module_id} [{state}]")
        if task.steps:
            self._step_list.setCurrentRow(0)
        else:
            self._step_detail.setPlainText("当前任务暂无步骤。")

    def _on_step_selected(self, row: int) -> None:
        task = self._current_task()
        if not task or row < 0 or row >= len(task.steps):
            self._step_detail.clear()
            return
        step = task.steps[row]
        module = next((item for item in self._modules if item.id == step.module_id), None)
        self._step_detail.setPlainText(
            "\n".join(
                [
                    f"步骤 ID: {step.id}",
                    f"模块 ID: {step.module_id}",
                    f"步骤名称: {step.display_name}",
                    f"启用: {'是' if step.enabled else '否'}",
                    f"失败策略: {failure_strategy_label(step.on_failure)}",
                    "配置:",
                    self._format_step_config(module, step.config),
                ]
            )
        )

    @staticmethod
    def _format_step_config(module: ModuleInfo | None, config: dict) -> str:
        fields = config_fields_for_module(module)
        if not config and not fields:
            return "无"
        rows = []
        used_keys = set()
        for field_def in fields:
            value = str(config.get(field_def.key, field_def.default))
            if field_def.field_type == "multi_select":
                value = option_labels(field_def.options, value)
            elif field_def.options:
                value = option_label(field_def.options, value)
            rows.append(f"- {field_def.label}: {value or '未填写'}")
            used_keys.add(field_def.key)
        extra_keys = [key for key in config if key not in used_keys]
        if extra_keys:
            rows.append(f"- 高级配置: {len(extra_keys)} 项")
        return "\n".join(rows) if rows else "无"

    def _on_new_task(self) -> None:
        task = new_task("新任务")
        save_task(task)
        self._tasks = list_tasks()
        self._reload_task_list()
        self._select_task(task.id)
        self._log.append_line(f"[OK] 已创建任务: {task.name}")

    def _on_delete_task(self) -> None:
        task = self._current_task()
        if not task:
            return
        result = QMessageBox.question(self, "删除任务", f"确定删除任务「{task.name}」吗？")
        if result != QMessageBox.Yes:
            return
        delete_task(task.id)
        self._tasks = list_tasks()
        self._reload_task_list()
        self._log.append_line(f"[OK] 已删除任务: {task.name}")

    def _on_save_task(self) -> None:
        self._save_current_task(show_success=True)

    def _on_export_task(self) -> None:
        task = self._current_task()
        if not task:
            QMessageBox.warning(self, "未选择任务", "请先选择一个任务")
            return
        if not self._save_current_task(show_success=False):
            return
        try:
            from tools.export_task_package import (
                DEFAULT_EXPORT_ROOT,
                build_required_review_rows,
                export_task,
            )
            from core.task_store import safe_id

            module_map = {module.id: module for module in self._modules}
            review_rows = build_required_review_rows(task, module_map)
            review_dialog = ExportRequiredReviewDialog(review_rows, self)
            if review_dialog.exec() != QDialog.Accepted:
                self._log.append_line("[INFO] 已取消导出参数审核")
                return
            task.export_field_overrides = review_dialog.overrides()
            save_task(task)
            self._reload_task_list()
            self._select_task(task.id)

            export_name = safe_id(task.id or task.name) or "exported_task"
            target_dir = Path(DEFAULT_EXPORT_ROOT).resolve() / export_name
            force = False
            if target_dir.exists():
                result = QMessageBox.question(
                    self,
                    "覆盖子任务",
                    f"子任务目录已存在：\n{target_dir}\n\n是否覆盖重新导出？",
                )
                if result != QMessageBox.Yes:
                    self._log.append_line("[INFO] 已取消导出子任务")
                    return
                force = True
            export_task(task, target_dir, force=force)
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            self._log.append_line(f"[FAIL] 导出子任务失败: {exc}")
            return
        self._log.append_line(f"[PASS] 子任务已导出: {target_dir}")
        QMessageBox.information(self, "导出完成", f"子任务已导出到：\n{target_dir}")
        if self._main_window:
            try:
                self._main_window.refresh_navigation()
            except Exception:
                pass

    def _save_current_task(self, show_success: bool = False) -> bool:
        task = self._current_task()
        if not task:
            return False
        name = self._task_name.text().strip()
        if not name:
            QMessageBox.warning(self, "必填项缺失", "请填写任务名称")
            return False
        validation_error = self._validate_task_steps(task)
        if validation_error:
            QMessageBox.warning(self, "任务步骤配置错误", validation_error)
            return False
        task.name = name
        task.enabled = self._task_enabled.isChecked()
        task.description = self._task_description.toPlainText().strip()
        path = save_task(task)
        self._reload_task_list()
        self._select_task(task.id)
        if show_success:
            self._log.append_line(f"[PASS] 已保存任务: {path}")
        return True

    def _on_start_task(self) -> None:
        task = self._current_task()
        if not task:
            QMessageBox.warning(self, "未选择任务", "请先选择一个任务")
            return
        if not self._save_current_task(show_success=False):
            return
        if not task.enabled:
            QMessageBox.warning(self, "任务未启用", "请先勾选「启用此任务」")
            return
        risk_actions = self._task_risk_actions(task)
        allow_risky_action = False
        risk_confirmation = ""
        if risk_actions:
            answer = QMessageBox.question(
                self,
                "确认高风险动作",
                "本次任务可能执行以下高风险动作：\n"
                + "\n".join(f"- {action}" for action in risk_actions)
                + "\n\n是否确认仅对本次任务运行授权？",
            )
            if answer != QMessageBox.Yes:
                self._log.append_line("[INFO] 用户取消了高风险任务运行")
                return
            allow_risky_action = True
            risk_confirmation = "用户在任务管理界面确认本次高风险任务运行"
        self._worker = TaskRunnerWorker(
            task,
            allow_risky_action=allow_risky_action,
            risk_confirmation=risk_confirmation,
        )
        self._worker.log.connect(self._log.append_line)
        self._worker.finished_ok.connect(self._on_task_finished_ok)
        self._worker.failed.connect(self._on_task_failed)
        self._worker.finished.connect(lambda: self._set_running(False))
        self._set_running(True)
        self._worker.start()

    def _task_risk_actions(self, task: TaskDefinition) -> list[str]:
        modules = {module.id: module for module in self._modules}
        actions: list[str] = []
        for step in task.steps:
            if not step.enabled:
                continue
            module = modules.get(step.module_id)
            if not module or module.risk_level != "high":
                continue
            config = {
                field.key: field.default
                for field in config_fields_for_module(module)
            }
            config.update(step.config or {})
            if module.risk_config_key and not self._as_bool(
                config.get(module.risk_config_key)
            ):
                continue
            labels = module.risk_actions or [step.display_name or module.visible_name]
            for label in labels:
                if label and label not in actions:
                    actions.append(label)
        return actions

    @staticmethod
    def _as_bool(value) -> bool:
        if isinstance(value, bool):
            return value
        return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}

    def _on_stop_task(self) -> None:
        if self._worker:
            self._worker.request_stop()
            self._log.append_line("[INFO] 已请求停止任务，当前步骤结束后生效")

    def _on_task_finished_ok(self) -> None:
        self._log.append_line("[PASS] 任务运行结束")

    def _on_task_failed(self, message: str) -> None:
        self._log.append_line(f"[FAIL] 任务运行失败: {message}")

    def _set_running(self, running: bool) -> None:
        self._btn_start.setEnabled(not running)
        self._btn_stop.setEnabled(running)
        self._btn_export.setEnabled(not running)
        self._btn_new.setEnabled(not running)
        self._btn_delete.setEnabled(not running)
        self._btn_add_step.setEnabled(not running)
        self._module_search.setEnabled(not running)
        self._module_select_list.setEnabled(not running)
        self._btn_add_handler.setEnabled(not running)
        self._btn_remove_handler.setEnabled(not running)

    def _on_add_step(self) -> None:
        task = self._current_task()
        if not task:
            QMessageBox.warning(self, "未选择任务", "请先新建或选择一个任务")
            return
        selected_modules = self._selected_modules_in_order()
        if not selected_modules:
            QMessageBox.warning(self, "未选择模块", "请在模块列表中选择一个或多个可用模块")
            return

        planned_steps: list[TaskStep] = []
        for module in selected_modules:
            if module.id == "store_launch" and not self._can_append_store_launch_steps(task.steps + planned_steps):
                QMessageBox.warning(
                    self,
                    "模块顺序不正确",
                    "「店铺启动」是紫鸟浏览器专属模块。\n"
                    "它的上一步必须是「浏览器启动」，并且浏览器类型必须选择「紫鸟 API」。",
                )
                return
            planned_steps.append(new_step(module.id, module.visible_name))

        start_index = len(task.steps)
        task.steps.extend(planned_steps)
        self._reload_step_list(task)
        self._step_list.setCurrentRow(start_index)
        self._log.append_line(f"[OK] 已添加 {len(planned_steps)} 个模块步骤")

        configurable_rows = [
            start_index + index
            for index, module in enumerate(selected_modules)
            if config_fields_for_module(module)
        ]
        for row in configurable_rows:
            self._edit_step(task, row)
        self._clear_module_selection()

    def _clear_module_selection(self) -> None:
        self._module_selection_order = []
        if not hasattr(self, "_module_select_list"):
            return
        self._module_select_list.clearSelection()

    def _on_remove_step(self) -> None:
        task = self._current_task()
        row = self._step_list.currentRow()
        if not task or row < 0 or row >= len(task.steps):
            return
        removed = task.steps.pop(row)
        self._reload_step_list(task)
        self._log.append_line(f"[OK] 已移除步骤: {removed.display_name}")

    def _on_edit_step(self, _item=None) -> None:
        task = self._current_task()
        row = self._step_list.currentRow()
        if task:
            self._edit_step(task, row)

    def _edit_step(self, task: TaskDefinition, row: int) -> None:
        if row < 0 or row >= len(task.steps):
            return
        step = task.steps[row]
        module = next((item for item in self._modules if item.id == step.module_id), None)
        dialog = StepConfigDialog(step, module, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self._reload_step_list(task)
        self._step_list.setCurrentRow(row)
        self._log.append_line(f"[OK] 已更新步骤配置: {step.display_name}")

    def _on_step_up(self) -> None:
        self._move_step(-1)

    def _on_step_down(self) -> None:
        self._move_step(1)

    def _move_step(self, offset: int) -> None:
        task = self._current_task()
        row = self._step_list.currentRow()
        if not task or row < 0:
            return
        new_row = row + offset
        if new_row < 0 or new_row >= len(task.steps):
            return
        task.steps[row], task.steps[new_row] = task.steps[new_row], task.steps[row]
        self._reload_step_list(task)
        self._step_list.setCurrentRow(new_row)

    @staticmethod
    def _can_append_store_launch(task: TaskDefinition) -> bool:
        return TaskManagerPage._can_append_store_launch_steps(task.steps)

    @staticmethod
    def _can_append_store_launch_steps(steps: list[TaskStep]) -> bool:
        if not steps:
            return False
        return TaskManagerPage._is_ziniao_browser_launch_step(steps[-1])

    @staticmethod
    def _is_ziniao_browser_launch_step(step) -> bool:
        return (
            step.module_id == "browser_launch"
            and str(step.config.get("browser_provider") or "").strip() == "ziniao_api"
        )

    @staticmethod
    def _validate_task_steps(task: TaskDefinition) -> str:
        for index, step in enumerate(task.steps):
            if step.module_id != "store_launch":
                continue
            if index == 0:
                return "「店铺启动」不能作为第一个步骤。它的上一步必须是「浏览器启动 - 紫鸟 API」。"
            previous = task.steps[index - 1]
            if not TaskManagerPage._is_ziniao_browser_launch_step(previous):
                return (
                    f"第 {index + 1} 步「{step.display_name or '店铺启动'}」只能跟在"
                    "「浏览器启动」后面，并且浏览器类型必须是「紫鸟 API」。"
                )
        return ""

    def _current_task(self) -> TaskDefinition | None:
        row = self._task_list.currentRow()
        if row < 0 or row >= len(self._tasks):
            return None
        return self._tasks[row]

    def _select_task(self, task_id: str) -> None:
        for index, task in enumerate(self._tasks):
            if task.id == task_id:
                self._task_list.setCurrentRow(index)
                return

    def _reload_handler_list(self, task: TaskDefinition) -> None:
        self._handler_list.clear()
        for handler in task.failure_handlers:
            module = next((m for m in self._handler_modules if m.id == handler.module_id), None)
            name = module.visible_name if module else handler.module_id
            item = QListWidgetItem(f"{name}  [最多重试 {handler.max_retries} 次]")
            item.setData(Qt.UserRole, handler.id)
            self._handler_list.addItem(item)

    def _on_add_handler(self) -> None:
        task = self._current_task()
        if not task:
            return
        if not self._handler_modules:
            QMessageBox.information(
                self, "暂无故障处理模块",
                "请先在模块管理中创建分类为「故障处理」的模块。",
            )
            return
        dialog = FailureHandlerDialog(self._handler_modules, self)
        if dialog.exec() != QDialog.Accepted:
            return
        module_id, max_retries = dialog.result_handler()
        if not module_id:
            return
        handler = new_failure_handler(module_id)
        handler.max_retries = max_retries
        task.failure_handlers.append(handler)
        self._reload_handler_list(task)
        module = next((m for m in self._handler_modules if m.id == module_id), None)
        self._log.append_line(f"[OK] 已添加故障处理器: {module.visible_name if module else module_id}")

    def _on_remove_handler(self) -> None:
        task = self._current_task()
        if not task:
            return
        row = self._handler_list.currentRow()
        if row < 0 or row >= len(task.failure_handlers):
            return
        removed = task.failure_handlers.pop(row)
        self._reload_handler_list(task)
        self._log.append_line(f"[OK] 已移除故障处理器: {removed.module_id}")

    def _clear_task_detail(self) -> None:
        self._task_name.clear()
        self._task_enabled.setChecked(False)
        self._task_description.clear()
        self._step_list.clear()
        self._step_detail.clear()
        self._handler_list.clear()
