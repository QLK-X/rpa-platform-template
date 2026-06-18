"""Module manager page."""

import json
import os
import shutil
import sys
import threading
from functools import cmp_to_key
from pathlib import Path

from PySide6.QtCore import QCollator, QLocale, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.app_config import active_debugging_port, active_debugging_port_update, load_config, save_config
from core.browser_provider import get_provider
from core.browser_close import close_current_ziniao_store
from core.devtools_http import open_launcher_page
from core.module_executor import (
    ExecutionOptions,
    ModuleExecutor,
    StandardReporter,
)
from core.module_registry import ModuleInfo, config_fields_for_module, discover_modules
from ui.widgets.log_panel import LogPanel


PLATFORM_ROOT = Path(__file__).resolve().parents[2]
MODULE_NAME_COLLATOR = QCollator(QLocale(QLocale.Chinese, QLocale.China))
MODULE_NAME_COLLATOR.setCaseSensitivity(Qt.CaseInsensitive)
MODULE_NAME_COLLATOR.setNumericMode(True)


class ModuleRunWorker(QThread):
    """Run an external module in a background thread."""

    appended = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)
    stopped = Signal()

    def __init__(
        self,
        module: "ModuleInfo",
        config: dict,
        context: dict,
        execution: ExecutionOptions | None = None,
    ):
        super().__init__()
        self._module = module
        self._config = config
        self._context = context
        self._execution = execution or ExecutionOptions(source="module_ui")
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            reporter = StandardReporter(self.appended.emit)
            execution = ModuleExecutor(
                modules=[self._module],
                runtime_root=PLATFORM_ROOT,
            ).execute(
                module_id=self._module.id,
                config=self._config,
                context=self._context,
                execution=self._execution,
                stop_event=self._stop_event,
                reporter=reporter,
            )
            if execution.exit_code == 130:
                self.stopped.emit()
                return
            if not execution.ok:
                self.failed.emit(str((execution.error or {}).get("message") or execution.status))
                return
            result = execution.result
            save_config({k: str(v) for k, v in result.items() if isinstance(v, (str, int, float))})
            lines = reporter.lines + [f"{key}={value}" for key, value in result.items()]
            self.finished_ok.emit("\n".join(lines) if lines else "PASS")
        except BaseException as exc:
            if self._stop_event.is_set():
                self.stopped.emit()
            else:
                self.failed.emit(str(exc))


CATEGORY_OPTIONS = (
    ("all", "全部模块"),
    ("business", "业务模块"),
    ("built_in", "内置模块"),
    ("platform", "平台模块"),
    ("development", "开发工具"),
    ("template", "模板模块"),
    ("failure_handler", "故障处理"),
    ("error", "加载异常"),
)

CATEGORY_LABELS = {
    "business": "业务模块",
    "platform": "平台模块",
    "development": "开发工具",
    "template": "模板模块",
    "failure_handler": "故障处理",
}

CATEGORY_EDIT_OPTIONS = tuple(CATEGORY_LABELS.items())


def _split_multi_value(value: str) -> set[str]:
    return {item.strip() for item in str(value or "").split(",") if item.strip()}


class MultiSelectWidget(QWidget):
    """Searchable check-list used by module config fields."""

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
        self.setMinimumHeight(168)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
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

    def set_value(self, value: str) -> None:
        selected = _split_multi_value(value)
        for row in range(self._list.count()):
            item = self._list.item(row)
            item.setCheckState(Qt.Checked if str(item.data(Qt.UserRole) or "") in selected else Qt.Unchecked)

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
    """Line edit with a save-file picker for module output paths."""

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

    def set_value(self, value: str) -> None:
        self._edit.setText(str(value or ""))

    def _select_file(self) -> None:
        current = self.value()
        initial = current or str(Path.cwd() / "提交记录.xlsx")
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
            self.set_value(str(path))


class DirectoryPathWidget(QWidget):
    """Line edit with a directory picker for generated output files."""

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

    def set_value(self, value: str) -> None:
        self._edit.setText(str(value or ""))

    def _select_directory(self) -> None:
        initial = self.value() or str(Path.cwd() / "outputs")
        selected = QFileDialog.getExistingDirectory(self, "选择输出目录", initial)
        if selected:
            self.set_value(selected)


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
            provider = get_provider(provider_key)
            executable, details = provider.detect_executable()
        except Exception as exc:
            QMessageBox.warning(self, "自动检测失败", str(exc))
            return
        if executable:
            self.set_value(executable)
            QMessageBox.information(self, "自动检测完成", f"已检测到：\n{executable}")
            return
        message = "\n".join(details[-5:]) if details else "未检测到可用的浏览器启动文件。"
        QMessageBox.warning(self, "自动检测失败", message)


class ModuleManagerPage(QWidget):
    """Manage modules and run standalone module checks."""

    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._modules: list[ModuleInfo] = []
        self._filtered_modules: list[ModuleInfo] = []
        self._run_inputs: dict[str, QWidget] = {}
        self._run_extra_config: dict = {}
        self._loading = False
        self._run_worker: ModuleRunWorker | None = None
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("模块管理")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        top = QHBoxLayout()
        top.addWidget(QLabel("模块分类"))
        self._category = QComboBox()
        for value, label in CATEGORY_OPTIONS:
            self._category.addItem(label, value)
        self._category.currentIndexChanged.connect(self._refresh_list)
        top.addWidget(self._category)
        self._btn_refresh = QPushButton("刷新模块")
        self._btn_refresh.clicked.connect(self.load_config)
        top.addWidget(self._btn_refresh)
        top.addStretch()
        layout.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(16)

        left_group = QGroupBox("模块列表")
        left_layout = QVBoxLayout(left_group)
        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_select)
        left_layout.addWidget(self._list)
        body.addWidget(left_group, 2)

        right_layout = QVBoxLayout()
        meta_group = QGroupBox("模块设置")
        meta_layout = QVBoxLayout(meta_group)
        meta_layout.addWidget(QLabel("显示名称"))
        name_row = QHBoxLayout()
        self._display_name = QLineEdit()
        self._display_name.setPlaceholderText("留空则使用模块默认名称")
        self._btn_save_name = QPushButton("保存名称")
        self._btn_save_name.clicked.connect(self._on_save_display_name)
        name_row.addWidget(self._display_name)
        name_row.addWidget(self._btn_save_name)
        meta_layout.addLayout(name_row)

        self._enabled = QCheckBox("启用此模块")
        self._enabled.stateChanged.connect(self._on_enabled_changed)
        meta_layout.addWidget(self._enabled)

        category_row = QHBoxLayout()
        category_row.addWidget(QLabel("模块分类"))
        self._category_edit = QComboBox()
        for value, label in CATEGORY_EDIT_OPTIONS:
            self._category_edit.addItem(label, value)
        self._category_edit.setToolTip("修改模块在筛选列表中的分类。")
        self._category_edit.currentIndexChanged.connect(self._on_category_edit_changed)
        category_row.addWidget(self._category_edit)
        meta_layout.addLayout(category_row)

        self._btn_delete = QPushButton("删除模块")
        self._btn_delete.setToolTip("内置模块不可删除；外部模块将永久删除其目录。")
        self._btn_delete.clicked.connect(self._on_delete_module)
        meta_layout.addWidget(self._btn_delete)

        self._detail = QTextEdit()
        self._detail.setReadOnly(True)
        self._detail.setFixedHeight(110)
        meta_layout.addWidget(self._detail)
        right_layout.addWidget(meta_group, 1)

        run_group = QGroupBox("模块运行")
        run_layout = QVBoxLayout(run_group)
        self._run_hint = QLabel("选择一个模块后可在这里填写参数并运行。")
        self._run_hint.setWordWrap(True)
        run_layout.addWidget(self._run_hint)

        self._run_tabs = QTabWidget()
        self._run_tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        form_page = QWidget()
        form_page_layout = QVBoxLayout(form_page)
        form_page_layout.setContentsMargins(8, 8, 8, 8)
        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QFrame.NoFrame)
        form_scroll_content = QWidget()
        self._run_form_content = form_scroll_content
        form_scroll_content_layout = QVBoxLayout(form_scroll_content)
        form_scroll_content_layout.setContentsMargins(0, 0, 0, 0)
        self._run_form = QFormLayout()
        self._run_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self._run_form.setVerticalSpacing(10)
        form_scroll_content_layout.addLayout(self._run_form)
        form_scroll_content_layout.addStretch()
        form_scroll.setWidget(form_scroll_content)
        form_page_layout.addWidget(form_scroll)
        self._run_tabs.addTab(form_page, "表单配置")

        json_page = QWidget()
        json_layout = QVBoxLayout(json_page)
        json_layout.setContentsMargins(8, 8, 8, 8)
        json_hint = QLabel("可粘贴 AI 生成的测试参数。顶层必须是 JSON 对象，未声明字段将作为高级参数保留。")
        json_hint.setWordWrap(True)
        json_layout.addWidget(json_hint)
        self._run_json = QTextEdit()
        self._run_json.setPlaceholderText('例如：\n{\n  "target_marketplaces": "UK,DE,FR",\n  "timeout": 60\n}')
        self._run_json.setMinimumHeight(180)
        json_layout.addWidget(self._run_json)
        json_actions = QHBoxLayout()
        self._btn_form_to_json = QPushButton("从表单生成 JSON")
        self._btn_form_to_json.clicked.connect(self._sync_form_to_json)
        self._btn_json_to_form = QPushButton("应用 JSON 到表单")
        self._btn_json_to_form.clicked.connect(self._sync_json_to_form)
        json_actions.addWidget(self._btn_form_to_json)
        json_actions.addWidget(self._btn_json_to_form)
        json_actions.addStretch()
        json_layout.addLayout(json_actions)
        self._run_tabs.addTab(json_page, "JSON 配置")
        run_layout.addWidget(self._run_tabs)

        run_actions = QHBoxLayout()
        self._btn_run = QPushButton("运行当前模块")
        self._btn_run.clicked.connect(self._on_run_module)
        self._btn_stop_run = QPushButton("停止运行")
        self._btn_stop_run.setEnabled(False)
        self._btn_stop_run.clicked.connect(self._on_stop_module)
        run_actions.addWidget(self._btn_run)
        run_actions.addWidget(self._btn_stop_run)
        run_layout.addLayout(run_actions)
        self._run_output = QTextEdit()
        self._run_output.setReadOnly(True)
        self._run_output.setFixedHeight(100)
        run_layout.addWidget(self._run_output)
        right_layout.addWidget(run_group, 2)

        body.addLayout(right_layout, 3)
        layout.addLayout(body, 1)

        self._log = LogPanel()
        layout.addWidget(self._log)

    def load_config(self) -> None:
        self._loading = True
        cfg = load_config()
        self._modules = discover_modules(cfg)
        self._refresh_list()
        self._loading = False
        self._log.append_line(f"[OK] 已加载 {len(self._modules)} 个模块")

    def _refresh_list(self) -> None:
        current_id = self._current_module().id if self._current_module() else ""
        self._filtered_modules = self._filter_modules()
        self._list.clear()
        selected_row = 0
        for index, module in enumerate(self._filtered_modules):
            item = QListWidgetItem(self._format_list_label(module))
            item.setData(Qt.UserRole, module.id)
            if module.load_error:
                item.setToolTip(module.load_error)
            self._list.addItem(item)
            if current_id and module.id == current_id:
                selected_row = index
        if self._filtered_modules:
            self._list.setCurrentRow(selected_row)
        else:
            self._detail.setPlainText("未发现模块。")
            self._clear_run_form()

    def _filter_modules(self) -> list[ModuleInfo]:
        category = self._category.currentData() if hasattr(self, "_category") else "all"
        if category == "all":
            modules = list(self._modules)
        elif category == "built_in":
            modules = [module for module in self._modules if module.built_in]
        elif category == "error":
            modules = [module for module in self._modules if module.load_error]
        else:
            modules = [module for module in self._modules if module.category == category]
        return self._sort_modules_by_name(modules)

    @staticmethod
    def _sort_modules_by_name(modules: list[ModuleInfo]) -> list[ModuleInfo]:
        def compare(left: ModuleInfo, right: ModuleInfo) -> int:
            left_name = str(left.visible_name or left.name or left.id)
            right_name = str(right.visible_name or right.name or right.id)
            result = MODULE_NAME_COLLATOR.compare(left_name, right_name)
            if result:
                return result
            return (left.id.casefold() > right.id.casefold()) - (
                left.id.casefold() < right.id.casefold()
            )

        return sorted(modules, key=cmp_to_key(compare))

    def _on_select(self, row: int) -> None:
        if row < 0 or row >= len(self._filtered_modules):
            self._enabled.setEnabled(False)
            self._category_edit.setEnabled(False)
            self._display_name.setEnabled(False)
            self._btn_save_name.setEnabled(False)
            self._btn_delete.setEnabled(False)
            self._detail.clear()
            self._clear_run_form()
            return

        module = self._filtered_modules[row]
        self._loading = True
        ok = not bool(module.load_error)
        self._enabled.setEnabled(ok)
        self._enabled.setChecked(module.enabled)
        self._display_name.setEnabled(ok)
        self._btn_save_name.setEnabled(ok)
        self._display_name.setText(module.display_name)
        self._category_edit.setEnabled(ok)
        index = self._category_edit.findData(module.category)
        self._category_edit.setCurrentIndex(index if index >= 0 else 0)
        self._btn_delete.setEnabled(not module.built_in)
        self._loading = False
        self._detail.setPlainText(self._format_detail(module))
        self._build_run_form(module)

    def _build_run_form(self, module: ModuleInfo) -> None:
        self._clear_run_form()
        cfg = load_config()
        fields = config_fields_for_module(module)
        form_height = 48
        for field in fields:
            form_height += 188 if field.field_type == "multi_select" else 44
        if not fields:
            form_height += 44
        self._run_form_content.setMinimumHeight(form_height)
        self._run_tabs.setMinimumHeight(min(440, max(280, form_height + 28)))
        self._run_hint.setText(
            "此模块可直接运行，填写下面参数后点击运行。"
            if module.can_run_independently
            else "此模块通常由任务流程调用，不能单独运行。"
        )
        self._btn_run.setEnabled(module.can_run_independently and module.enabled and not bool(module.load_error))

        for field_def in fields:
            current_value = str(cfg.get(field_def.key) or field_def.default or "")
            if field_def.key == "browser_provider":
                current_value = str(cfg.get("browser_provider") or current_value)
            if field_def.key == "store_keyword":
                current_value = str(cfg.get("current_store") or current_value)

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
                    self._selected_run_provider,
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
            self._run_inputs[field_def.key] = widget
            self._run_form.addRow(field_def.label, widget)

        if not fields:
            self._run_form.addRow(QLabel("此模块不需要运行参数。"))
        self._sync_form_to_json()

    def _clear_run_form(self) -> None:
        while self._run_form.rowCount():
            self._run_form.removeRow(0)
        self._run_inputs.clear()
        self._run_extra_config = {}
        if hasattr(self, "_run_json"):
            self._run_json.setPlainText("{}")
        if hasattr(self, "_btn_run"):
            self._btn_run.setEnabled(False)
        if hasattr(self, "_btn_stop_run"):
            self._btn_stop_run.setEnabled(False)

    def _read_form_config(self) -> dict:
        out = dict(self._run_extra_config)
        for key, widget in self._run_inputs.items():
            if isinstance(widget, MultiSelectWidget):
                out[key] = widget.value()
            elif isinstance(widget, (SaveFilePathWidget, DirectoryPathWidget, ExecutablePathWidget)):
                out[key] = widget.value()
            elif isinstance(widget, QComboBox):
                out[key] = str(widget.currentData() or "")
            elif isinstance(widget, QLineEdit):
                out[key] = widget.text().strip()
        return out

    def _sync_form_to_json(self) -> None:
        if not hasattr(self, "_run_json"):
            return
        self._run_json.setPlainText(json.dumps(self._read_form_config(), ensure_ascii=False, indent=2))

    def _read_json_config(self, show_error: bool = True) -> dict | None:
        raw = self._run_json.toPlainText().strip() or "{}"
        try:
            config = json.loads(raw)
        except json.JSONDecodeError as exc:
            if show_error:
                QMessageBox.warning(
                    self,
                    "JSON 格式错误",
                    f"第 {exc.lineno} 行、第 {exc.colno} 列：{exc.msg}",
                )
            return None
        if not isinstance(config, dict):
            if show_error:
                QMessageBox.warning(self, "JSON 格式错误", "测试参数的顶层必须是 JSON 对象。")
            return None
        return config

    def _sync_json_to_form(self) -> None:
        config = self._read_json_config()
        if config is None:
            return

        declared_keys = set(self._run_inputs)
        self._run_extra_config = {key: value for key, value in config.items() if key not in declared_keys}
        for key, widget in self._run_inputs.items():
            if key not in config:
                continue
            value = config[key]
            if isinstance(widget, MultiSelectWidget):
                if isinstance(value, list):
                    value = ",".join(str(item) for item in value)
                widget.set_value(str(value or ""))
            elif isinstance(widget, (SaveFilePathWidget, DirectoryPathWidget, ExecutablePathWidget)):
                widget.set_value(str(value or ""))
            elif isinstance(widget, QComboBox):
                index = widget.findData(str(value))
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif isinstance(widget, QLineEdit):
                if isinstance(value, (dict, list)):
                    widget.setText(json.dumps(value, ensure_ascii=False))
                else:
                    widget.setText(str(value if value is not None else ""))

        if self._run_extra_config:
            names = "、".join(sorted(self._run_extra_config))
            self._log.append_line(f"[INFO] 已保留 JSON 高级参数: {names}")
        self._log.append_line("[OK] JSON 参数已应用到表单")

    def _on_run_module(self) -> None:
        module = self._current_module()
        if not module:
            return
        if self._run_tabs.currentIndex() == 1:
            config = self._read_json_config()
            if config is None:
                return
        else:
            config = self._read_form_config()
        module_fields = {field.key: field for field in config_fields_for_module(module)}
        for key, value in config.items():
            field = module_fields.get(key)
            if field and field.field_type == "multi_select" and field.options and not value:
                QMessageBox.warning(self, "必填项缺失", f"请至少勾选一个「{field.label}」")
                return
        try:
            if module.id == "browser_launch":
                self._run_browser_launch(config)
            elif module.id == "browser_close":
                self._run_browser_close()
            else:
                self._run_external_module(module, config)
                return  # worker handles output asynchronously
        except Exception as exc:
            self._run_output.setPlainText(f"运行失败: {exc}")
            self._log.append_line(f"[FAIL] 模块运行失败: {exc}")

    def _run_external_module(self, module: ModuleInfo, config: dict) -> None:
        cfg = load_config()
        context = dict(cfg)
        context.update({
            "runtime_root": str(PLATFORM_ROOT),
            "debugging_port": active_debugging_port(cfg),
            "browser_provider": str(cfg.get("browser_provider") or ""),
            "chrome_bridge_port": str(cfg.get("chrome_bridge_port") or ""),
            "chrome_bridge_last_client_id": str(cfg.get("chrome_bridge_last_client_id") or ""),
            "ziniao_api_port": str(cfg.get("ziniao_api_port") or ""),
            "current_store": str(cfg.get("current_store") or ""),
            "current_store_oauth": str(cfg.get("current_store_oauth") or ""),
            "current_site": str(cfg.get("current_site") or ""),
            "current_home_url": str(cfg.get("current_home_url") or ""),
            "current_business_url": str(cfg.get("current_business_url") or ""),
            "current_language": str(cfg.get("current_language") or ""),
            "current_locale": str(cfg.get("current_locale") or ""),
        })
        self._run_output.setPlainText("运行中，请稍候...")
        self._set_module_running(True)
        execution = ExecutionOptions(source="module_ui")
        if self._risk_enabled(module, config):
            actions = "、".join(module.risk_actions) or module.visible_name
            answer = QMessageBox.question(
                self,
                "确认高风险动作",
                f"本次运行可能执行：{actions}\n\n是否确认仅对本次运行授权？",
            )
            if answer != QMessageBox.Yes:
                self._set_module_running(False)
                self._run_output.setPlainText("已取消高风险模块运行")
                return
            execution.allow_risky_action = True
            execution.risk_confirmation = "用户在模块管理界面确认本次高风险运行"
        self._run_worker = ModuleRunWorker(module, config, context, execution)
        self._run_worker.appended.connect(self._append_run_message)
        self._run_worker.finished_ok.connect(self._on_external_run_ok)
        self._run_worker.failed.connect(self._on_external_run_failed)
        self._run_worker.stopped.connect(self._on_external_run_stopped)
        self._run_worker.finished.connect(self._on_external_worker_finished)
        self._run_worker.start()

    @staticmethod
    def _risk_enabled(module: ModuleInfo, config: dict) -> bool:
        if module.risk_level != "high":
            return False
        if module.risk_config_key:
            return str(config.get(module.risk_config_key) or "").strip().lower() in {
                "1", "true", "yes", "y", "on"
            }
        return True

    def _set_module_running(self, running: bool) -> None:
        module = self._current_module()
        can_run = bool(
            module
            and module.can_run_independently
            and module.enabled
            and not module.load_error
        )
        self._btn_run.setEnabled(not running and can_run)
        self._btn_stop_run.setEnabled(running)
        self._run_tabs.setEnabled(not running)
        self._list.setEnabled(not running)
        self._category.setEnabled(not running)
        self._btn_refresh.setEnabled(not running)

    def _on_stop_module(self) -> None:
        if not self._run_worker or not self._run_worker.isRunning():
            self._btn_stop_run.setEnabled(False)
            return
        self._run_worker.request_stop()
        self._btn_stop_run.setEnabled(False)
        self._btn_stop_run.setText("停止中...")
        self._append_run_message("[WARN] 已发送停止请求，等待模块安全退出...")

    def _append_run_message(self, msg: str) -> None:
        self._log.append_line(msg)
        current = self._run_output.toPlainText()
        if current == "运行中，请稍候...":
            self._run_output.setPlainText(msg)
        else:
            self._run_output.append(msg)

    def _on_external_run_ok(self, output: str) -> None:
        self._run_output.setPlainText(output)
        self._log.append_line(f"[PASS] 模块运行完成")

    def _on_external_run_failed(self, message: str) -> None:
        self._run_output.setPlainText(f"运行失败: {message}")
        self._log.append_line(f"[FAIL] 模块运行失败: {message}")

    def _on_external_run_stopped(self) -> None:
        self._run_output.append("[WARN] 模块已停止")
        self._log.append_line("[WARN] 模块已停止")

    def _on_external_worker_finished(self) -> None:
        self._run_worker = None
        self._btn_stop_run.setText("停止运行")
        self._set_module_running(False)

    def _run_browser_launch(self, config: dict) -> None:
        cfg = load_config()
        provider_key = str(config.get("browser_provider") or cfg.get("browser_provider") or "chrome")
        cfg.update(config)
        cfg["browser_provider"] = provider_key
        provider = get_provider(provider_key)
        executable = str(cfg.get("browser_executable") or "").strip()
        if not executable and provider_key != "chrome_extension_bridge":
            executable, details = provider.detect_executable()
            for detail in details:
                self._log.append_line(f"[INFO] {detail}")
            if executable:
                cfg["browser_executable"] = executable
                config["browser_executable"] = executable
        result = provider.launch(cfg)
        lines = [result.message]
        for detail in result.details or []:
            lines.append(detail)
        if result.debugging_port:
            save_config(active_debugging_port_update({"browser_provider": provider_key}, str(result.debugging_port)))
            lines.append(f"debugging_port={result.debugging_port}")
        if cfg.get("browser_executable"):
            save_config(
                {
                    "browser_provider": provider_key,
                    "browser_executable": str(cfg["browser_executable"]),
                    "client_path": str(cfg["browser_executable"]),
                    "browser_workdir": str(Path(str(cfg["browser_executable"])).parent),
                }
            )
        if result.ok:
            lines.append("浏览器启动成功")
        self._run_output.setPlainText("\n".join(lines))
        self._log.append_line("[PASS] 已运行模块: 浏览器启动" if result.ok else "[FAIL] 浏览器启动失败")

    def _selected_run_provider(self) -> str:
        widget = self._run_inputs.get("browser_provider")
        if isinstance(widget, QComboBox):
            return str(widget.currentData() or "")
        return str(load_config().get("browser_provider") or "ziniao_api")

    def _run_browser_close(self) -> None:
        lines = close_current_ziniao_store()
        self._run_output.setPlainText("\n".join(lines))
        self._log.append_line("[PASS] 已运行模块: 浏览器关闭")

    def _on_enabled_changed(self) -> None:
        if self._loading:
            return
        module = self._current_module()
        if not module:
            return

        module.enabled = self._enabled.isChecked()
        cfg = load_config()
        enabled_map = cfg.get("module_enabled") or {}
        if not isinstance(enabled_map, dict):
            enabled_map = {}
        enabled_map[module.id] = module.enabled
        save_config({"module_enabled": enabled_map})
        self._list.currentItem().setText(self._format_list_label(module))
        self._detail.setPlainText(self._format_detail(module))
        self._build_run_form(module)
        state = "启用" if module.enabled else "停用"
        self._log.append_line(f"[OK] 已{state}模块: {module.visible_name}")

    def _on_category_edit_changed(self) -> None:
        if self._loading:
            return
        module = self._current_module()
        if not module:
            return

        new_category = str(self._category_edit.currentData() or "business")
        if new_category == module.category:
            return

        module.category = new_category
        cfg = load_config()
        category_map = cfg.get("module_category_override") or {}
        if not isinstance(category_map, dict):
            category_map = {}
        category_map[module.id] = new_category
        save_config({"module_category_override": category_map})
        self._list.currentItem().setText(self._format_list_label(module))
        self._detail.setPlainText(self._format_detail(module))
        label = CATEGORY_LABELS.get(new_category, new_category)
        self._log.append_line(f"[OK] 已将模块「{module.visible_name}」分类改为: {label}")

    def _on_delete_module(self) -> None:
        module = self._current_module()
        if not module or module.built_in:
            return

        if self._run_worker and self._run_worker.isRunning():
            QMessageBox.warning(self, "无法删除", "当前模块正在运行，请等待运行结束后再删除。")
            return

        path = module.path.strip()
        modules_root = os.path.abspath("modules")
        abs_path = os.path.abspath(path)
        if not path or not abs_path.startswith(modules_root + os.sep):
            QMessageBox.warning(self, "无法删除", "模块路径不在 modules 目录下，拒绝删除。")
            return

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确认删除模块「{module.visible_name}」？\n\n路径：{abs_path}\n\n此操作不可恢复，将删除整个模块目录。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            shutil.rmtree(abs_path)
            self._log.append_line(f"[OK] 已删除模块: {module.visible_name}（{abs_path}）")
        except Exception as exc:
            QMessageBox.critical(self, "删除失败", str(exc))
            self._log.append_line(f"[FAIL] 删除模块失败: {exc}")
            return

        self.load_config()

    def _on_save_display_name(self) -> None:
        module = self._current_module()
        if not module:
            return
        name = self._display_name.text().strip()
        cfg = load_config()
        name_map = cfg.get("module_display_names") or {}
        if not isinstance(name_map, dict):
            name_map = {}
        if name:
            name_map[module.id] = name
        else:
            name_map.pop(module.id, None)
        save_config({"module_display_names": name_map})
        module.display_name = name
        self._list.currentItem().setText(self._format_list_label(module))
        self._detail.setPlainText(self._format_detail(module))
        self._log.append_line(f"[OK] 已保存模块显示名称: {module.visible_name}")

    def _current_module(self) -> ModuleInfo | None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._filtered_modules):
            return None
        return self._filtered_modules[row]

    @staticmethod
    def _format_list_label(module: ModuleInfo) -> str:
        state = "启用" if module.enabled else "停用"
        kind = "内置" if module.built_in else "扩展"
        if module.load_error:
            state = "错误"
        return f"{module.visible_name}  [{state} / {kind}]"

    @staticmethod
    def _format_detail(module: ModuleInfo) -> str:
        fields = config_fields_for_module(module)
        if fields:
            config_rows = []
            for field in fields:
                option_text = ""
                if field.options:
                    option_text = "；选项：" + "、".join(label for _, label in field.options)
                help_text = f"；说明：{field.help_text}" if field.help_text else ""
                type_text = f"；类型：{field.field_type}" if field.field_type else ""
                default_text = f"；默认：{field.default}" if field.default else ""
                config_rows.append(f"- {field.label} ({field.key}){type_text}{default_text}{option_text}{help_text}")
            config_text = "\n".join(config_rows)
        else:
            config_text = "无"

        rows = [
            f"模块 ID: {module.id}",
            f"显示名称: {module.visible_name}",
            f"默认名称: {module.name}",
            f"版本: {module.version or '未声明'}",
            f"类别: {CATEGORY_LABELS.get(module.category, module.category)}",
            f"风险等级: {module.risk_level or 'none'}",
            f"高风险动作: {', '.join(module.risk_actions) or '无'}",
            f"来源: {'内置模块' if module.built_in else module.path}",
            f"入口: {module.entry or '未声明'}",
            f"可单独运行: {'是' if module.can_run_independently else '否'}",
            f"状态: {'启用' if module.enabled else '停用'}",
            "",
            "说明:",
            module.description or "未填写",
            "",
            "需要上下文:",
            ", ".join(module.requires_context) or "无",
            "",
            "输出上下文:",
            ", ".join(module.provides_context) or "无",
            "",
            "模块参数:",
            config_text,
        ]
        if module.load_error:
            rows.extend(["", "加载错误:", module.load_error])
        return "\n".join(rows)
