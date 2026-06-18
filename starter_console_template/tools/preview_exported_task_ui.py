"""Preview the standard exported-task UI without running a real task."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


ROOT = Path(__file__).resolve().parents[1]
STYLE_PATH = ROOT / "styles" / "exported_task.qss"


def set_class(widget: QWidget, name: str) -> QWidget:
    widget.setProperty("class", name)
    return widget


class PathPicker(QWidget):
    def __init__(self, value: str, directory: bool = False, parent=None):
        super().__init__(parent)
        self.directory = directory
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.edit = QLineEdit(value)
        row.addWidget(self.edit, 1)
        button = QPushButton("选择目录..." if directory else "选择文件...")
        button.clicked.connect(self.choose)
        row.addWidget(button)

    def choose(self) -> None:
        if self.directory:
            value = QFileDialog.getExistingDirectory(self, "选择输出目录", self.edit.text())
        else:
            value, _ = QFileDialog.getOpenFileName(self, "选择文件", self.edit.text())
        if value:
            self.edit.setText(value)


class MarketplacePicker(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索站点")
        self.search.textChanged.connect(self.filter_items)
        tools.addWidget(self.search, 1)
        select_all = QPushButton("全选")
        clear = QPushButton("清空")
        select_all.clicked.connect(lambda: self.set_all(Qt.Checked))
        clear.clicked.connect(lambda: self.set_all(Qt.Unchecked))
        tools.addWidget(select_all)
        tools.addWidget(clear)
        layout.addLayout(tools)

        self.items = QListWidget()
        self.items.setMinimumHeight(150)
        options = [
            ("英国 UK", True),
            ("德国 DE", True),
            ("法国 FR", True),
            ("西班牙 ES", False),
            ("意大利 IT", False),
            ("荷兰 NL", False),
        ]
        for label, checked in options:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.items.addItem(item)
        layout.addWidget(self.items)

    def set_all(self, state: Qt.CheckState) -> None:
        for row in range(self.items.count()):
            self.items.item(row).setCheckState(state)

    def filter_items(self, value: str) -> None:
        keyword = value.strip().lower()
        for row in range(self.items.count()):
            item = self.items.item(row)
            item.setHidden(bool(keyword) and keyword not in item.text().lower())


class PreviewWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("AppShell")
        self.setWindowTitle("导出任务 UI 标准样式预览")
        self.setMinimumSize(920, 680)
        self._build()

    def _build(self) -> None:
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self._top_bar())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("BodyCanvas")
        self.body_layout = QHBoxLayout(body)
        self.body_layout.setContentsMargins(24, 20, 24, 24)
        self.body_layout.setSpacing(16)
        configuration = self._configuration_column()
        runtime = self._runtime_column()
        runtime.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.body_layout.addWidget(configuration, 5)
        self.body_layout.addWidget(runtime, 4, Qt.AlignTop)
        self.scroll.setWidget(body)
        shell.addWidget(self.scroll, 1)

    def _top_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 14, 24, 14)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("亚马逊数据自动处理")
        title.setObjectName("AppTitle")
        subtitle = QLabel("独立任务程序 · 配置、运行与结果管理")
        subtitle.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        row.addLayout(titles)
        row.addStretch()

        badge = set_class(QLabel("准备就绪"), "Badge")
        badge.setProperty("status", "ready")
        row.addWidget(badge)
        version = set_class(QLabel("v1.0.0"), "Muted")
        row.addWidget(version)
        return bar

    def _configuration_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self._browser_panel())
        layout.addWidget(self._task_panel())
        layout.addWidget(self._output_panel())
        layout.addWidget(self._component_states_panel())
        layout.addStretch()
        return column

    def _runtime_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self._status_panel())
        layout.addWidget(self._actions_panel())
        layout.addWidget(self._log_panel(), 1)
        return column

    def _panel(self, title: str, description: str = "") -> tuple[QFrame, QVBoxLayout]:
        frame = set_class(QFrame(), "Panel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)
        heading = set_class(QLabel(title), "SectionTitle")
        layout.addWidget(heading)
        if description:
            text = set_class(QLabel(description), "Muted")
            text.setWordWrap(True)
            layout.addWidget(text)
        return frame, layout

    def _browser_panel(self) -> QWidget:
        panel, layout = self._panel("浏览器与店铺", "连接紫鸟账号并选择本次任务使用的店铺。")
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        port = QSpinBox()
        port.setRange(1, 65535)
        port.setValue(16851)
        form.addRow("紫鸟 API 端口", port)
        form.addRow("公司名称", QLineEdit("武汉热气球科技"))
        form.addRow("用户名", QLineEdit("IT002"))
        password = QLineEdit("example-password")
        password.setEchoMode(QLineEdit.Password)
        form.addRow("密码", password)

        store_row = QWidget()
        store_layout = QHBoxLayout(store_row)
        store_layout.setContentsMargins(0, 0, 0, 0)
        store_layout.setSpacing(8)
        stores = QComboBox()
        stores.addItems(["Klanata-EU  FXQQ", "Klanata-US", "Xingzai-US"])
        store_layout.addWidget(stores, 1)
        store_layout.addWidget(QPushButton("刷新列表"))
        form.addRow("目标店铺", store_row)

        browser = QComboBox()
        browser.addItems(["紫鸟 API", "Google Chrome（插件桥接）", "Microsoft Edge"])
        form.addRow("浏览器类型", browser)
        layout.addLayout(form)
        return panel

    def _task_panel(self) -> QWidget:
        panel, layout = self._panel("任务参数", "常用字段由模块声明自动生成，任务运行顺序保持不变。")
        tabs = QTabWidget()

        common = QWidget()
        common_layout = QVBoxLayout(common)
        common_layout.setContentsMargins(0, 10, 0, 0)
        common_layout.setSpacing(12)
        common_layout.addWidget(set_class(QLabel("目标站点"), "FieldLabel"))
        common_layout.addWidget(MarketplacePicker())

        compact = QFormLayout()
        compact.setHorizontalSpacing(14)
        compact.setVerticalSpacing(10)
        max_items = QSpinBox()
        max_items.setRange(0, 99999)
        max_items.setValue(10)
        compact.addRow("最大处理条数", max_items)
        timeout = QDoubleSpinBox()
        timeout.setRange(1, 600)
        timeout.setSuffix(" 秒")
        timeout.setValue(150)
        compact.addRow("页面等待时间", timeout)
        submit = QComboBox()
        submit.addItems(["否，只识别不提交", "是，允许真实提交"])
        compact.addRow("允许真实提交", submit)
        common_layout.addLayout(compact)
        tabs.addTab(common, "常用配置")

        advanced = QWidget()
        advanced_form = QFormLayout(advanced)
        advanced_form.setContentsMargins(0, 10, 0, 0)
        advanced_form.addRow("重试次数", QSpinBox())
        advanced_form.addRow("关闭浏览器", QCheckBox("任务完成后关闭店铺浏览器"))
        disabled = QLineEdit("由上一步任务自动提供")
        disabled.setDisabled(True)
        advanced_form.addRow("调试端口", disabled)
        tabs.addTab(advanced, "高级配置")
        layout.addWidget(tabs)
        return panel

    def _output_panel(self) -> QWidget:
        panel, layout = self._panel("输出设置", "文件名由程序自动生成，目录留空时写入程序 outputs。")
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.addRow("提交记录目录", PathPicker("D:\\工作数据\\申诉记录", directory=True))
        form.addRow("输入数据文件", PathPicker("D:\\工作数据\\待处理.xlsx"))
        overwrite = QCheckBox("发现同名结果时创建新文件")
        overwrite.setChecked(True)
        form.addRow("", overwrite)
        layout.addLayout(form)
        return panel

    def _component_states_panel(self) -> QWidget:
        panel, layout = self._panel("组件状态", "用于确认提醒、错误、选择模式和禁用状态。")
        badges = QHBoxLayout()
        for text, status in [
            ("等待确认", "warning"),
            ("连接失败", "error"),
            ("运行正常", "ready"),
        ]:
            badge = set_class(QLabel(text), "Badge")
            badge.setProperty("status", status)
            badges.addWidget(badge)
        badges.addStretch()
        layout.addLayout(badges)

        modes = QHBoxLayout()
        auto = QRadioButton("自动处理")
        manual = QRadioButton("仅识别")
        auto.setChecked(True)
        modes.addWidget(auto)
        modes.addWidget(manual)
        modes.addStretch()
        layout.addLayout(modes)

        slider_row = QHBoxLayout()
        slider_row.addWidget(set_class(QLabel("并发强度"), "FieldLabel"))
        slider = QSlider(Qt.Horizontal)
        slider.setRange(1, 5)
        slider.setValue(2)
        slider_row.addWidget(slider, 1)
        slider_row.addWidget(set_class(QLabel("2"), "Muted"))
        layout.addLayout(slider_row)

        disabled = QPushButton("等待浏览器连接")
        disabled.setDisabled(True)
        layout.addWidget(disabled)
        return panel

    def _status_panel(self) -> QWidget:
        panel, layout = self._panel("运行概览")
        strip = set_class(QFrame(), "StatusStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(12, 10, 12, 10)
        badge = set_class(QLabel("运行中"), "Badge")
        badge.setProperty("status", "running")
        row.addWidget(badge)
        summary = QVBoxLayout()
        summary.addWidget(QLabel("正在处理法国站点"))
        summary.addWidget(set_class(QLabel("步骤 3 / 5 · 已处理 7 条记录"), "Muted"))
        row.addLayout(summary)
        row.addStretch()
        row.addWidget(set_class(QLabel("46%"), "Muted"))
        layout.addWidget(strip)

        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(46)
        progress.setTextVisible(False)
        layout.addWidget(progress)

        stats = QHBoxLayout()
        for value, label in [("7", "已处理"), ("5", "已提交"), ("2", "需人工"), ("00:03:18", "运行时间")]:
            box = QVBoxLayout()
            number = QLabel(value)
            number.setStyleSheet("font-size: 18px; font-weight: 600;")
            box.addWidget(number)
            box.addWidget(set_class(QLabel(label), "Muted"))
            stats.addLayout(box)
            stats.addStretch()
        layout.addLayout(stats)
        return panel

    def _actions_panel(self) -> QWidget:
        panel, layout = self._panel("任务操作")
        primary = QPushButton("启动任务")
        set_class(primary, "Primary")
        stop = QPushButton("停止任务")
        set_class(stop, "Danger")
        save = QPushButton("保存配置")
        open_output = QPushButton("打开输出目录")

        first = QHBoxLayout()
        first.addWidget(primary, 2)
        first.addWidget(stop, 1)
        layout.addLayout(first)
        second = QHBoxLayout()
        second.addWidget(save)
        second.addWidget(open_output)
        layout.addLayout(second)

        safety = QCheckBox("我已确认本次任务可能包含真实提交操作")
        layout.addWidget(safety)
        return panel

    def _log_panel(self) -> QWidget:
        panel, layout = self._panel("运行日志")
        toolbar = QHBoxLayout()
        toolbar.addWidget(set_class(QLabel("实时输出"), "Muted"))
        toolbar.addStretch()
        clear = set_class(QPushButton("清空"), "Quiet")
        export = set_class(QPushButton("导出日志"), "Quiet")
        toolbar.addWidget(clear)
        toolbar.addWidget(export)
        layout.addLayout(toolbar)

        log = QPlainTextEdit()
        log.setObjectName("RunLog")
        log.setReadOnly(True)
        log.setMinimumHeight(220)
        log.setPlainText(
            "[10:32:04] [INFO] 正在连接紫鸟 API，端口 16851\n"
            "[10:32:05] [PASS] 已获取 3 个可用店铺\n"
            "[10:32:07] [PASS] 店铺浏览器启动成功\n"
            "[10:32:11] [INFO] 进入法国 FR 账户状况页面\n"
            "[10:32:18] [INFO] 已处理 7 / 10 条记录\n"
            "[10:32:20] [WARN] 2 条记录需要人工确认"
        )
        layout.addWidget(log, 1)
        return panel


def load_style(app: QApplication) -> None:
    families = set(QFontDatabase.families())
    family = next(
        (name for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans SC") if name in families),
        QFontDatabase.systemFont(QFontDatabase.GeneralFont).family(),
    )
    app.setFont(QFont(family, 10))
    app.setStyleSheet(STYLE_PATH.read_text(encoding="utf-8"))


def save_preview(window: PreviewWindow, path: Path, size: tuple[int, int]) -> None:
    window.resize(*size)
    window.show()
    QApplication.processEvents()
    pixmap: QPixmap = window.grab()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(path)):
        raise RuntimeError(f"无法保存预览截图: {path}")


def save_bottom_preview(window: PreviewWindow, path: Path, size: tuple[int, int]) -> None:
    window.resize(*size)
    window.show()
    QApplication.processEvents()
    bar = window.scroll.verticalScrollBar()
    bar.setValue(bar.maximum())
    QApplication.processEvents()
    pixmap: QPixmap = window.grab()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(path)):
        raise RuntimeError(f"无法保存预览截图: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview exported-task UI components.")
    parser.add_argument("--screenshot-dir", default="", help="Render screenshots and exit.")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    load_style(app)
    window = PreviewWindow()
    if args.screenshot_dir:
        output = Path(args.screenshot_dir).resolve()
        save_preview(window, output / "exported_task_ui_1100x820.png", (1100, 820))
        save_preview(window, output / "exported_task_ui_1440x900.png", (1440, 900))
        save_bottom_preview(window, output / "exported_task_ui_components_bottom.png", (1100, 820))
        print(f"[PASS] Screenshots saved to {output}")
        return 0

    window.resize(1180, 820)
    window.show()
    QTimer.singleShot(0, window.raise_)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
