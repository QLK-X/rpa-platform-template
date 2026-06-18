"""ZiNiao store launch page."""

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.app_config import active_debugging_port_update, load_config, save_config
from core.devtools_http import open_url_via_devtools, wait_debug_port
from core.ziniao_client import ZiniaoClient, build_user_info, store_label, store_oauth
from ui.widgets.log_panel import LogPanel


class StoreLaunchWorker(QThread):
    log = Signal(str)
    failed = Signal(str)
    stores_loaded = Signal(list)
    store_opened = Signal(dict)

    def __init__(self, action: str, cfg: dict, store: dict | None = None):
        super().__init__()
        self._action = action
        self._cfg = cfg
        self._store = store

    def run(self) -> None:
        try:
            port = int(str(self._cfg.get("ziniao_api_port") or self._cfg.get("port") or "16851"))
            client = ZiniaoClient(port, build_user_info(self._cfg), timeout=120)
            if self._action == "list":
                self.log.emit(f"连接紫鸟 API，端口: {port}")
                stores = client.get_browser_list()
                self.log.emit(f"获取店铺列表成功，共 {len(stores)} 个")
                self.stores_loaded.emit(stores)
                return

            if self._action == "open":
                if not self._store:
                    raise RuntimeError("请先选择店铺")
                oauth = store_oauth(self._store)
                if not oauth:
                    raise RuntimeError("店铺缺少 browserOauth，无法打开")
                label = store_label(self._store)
                self.log.emit(f"正在打开店铺: {label}")
                result = client.open_store(oauth)
                result["_store_label"] = label
                result["_store_oauth"] = oauth
                self.store_opened.emit(result)
                return

            raise RuntimeError(f"未知操作: {self._action}")
        except Exception as e:
            self.failed.emit(str(e))


class StoreLaunchPage(QWidget):
    """Fetch ZiNiao stores and open one store browser."""

    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._stores: list[dict] = []
        self._worker: StoreLaunchWorker | None = None
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("店铺启动")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        status_group = QGroupBox("当前配置")
        status_layout = QVBoxLayout(status_group)
        self._status = QLabel()
        status_layout.addWidget(self._status)
        layout.addWidget(status_group)

        target_group = QGroupBox("目标店铺")
        target_layout = QVBoxLayout(target_group)
        self._input_store = QLineEdit()
        self._input_store.setPlaceholderText("输入店铺名称关键字，例如 Xingzai-US")
        self._combo_stores = QComboBox()
        target_layout.addWidget(QLabel("店铺关键字"))
        target_layout.addWidget(self._input_store)
        target_layout.addWidget(QLabel("店铺列表"))
        target_layout.addWidget(self._combo_stores)
        layout.addWidget(target_group)

        actions = QHBoxLayout()
        self._btn_load = QPushButton("获取店铺列表")
        self._btn_load.clicked.connect(self._on_load_stores)
        self._btn_open = QPushButton("打开选中店铺")
        self._btn_open.clicked.connect(self._on_open_store)
        actions.addWidget(self._btn_load)
        actions.addWidget(self._btn_open)
        layout.addLayout(actions)

        self._log = LogPanel()
        layout.addWidget(self._log)

    def load_config(self) -> None:
        cfg = load_config()
        self._input_store.setText(str(cfg.get("current_store") or ""))
        self._status.setText(
            "\n".join(
                [
                    f"紫鸟 API 端口: {cfg.get('ziniao_api_port') or cfg.get('port') or '未设置'}",
                    f"公司名称: {'已填写' if cfg.get('company') else '未填写'}",
                    f"用户名: {'已填写' if cfg.get('username') else '未填写'}",
                    f"密码: {'已填写' if cfg.get('password') else '未填写'}",
                    f"当前紫鸟店铺端口: {cfg.get('ziniao_debugging_port') or cfg.get('debugging_port') or '未设置'}",
                ]
            )
        )

    def _validate_config(self) -> dict | None:
        cfg = load_config()
        if str(cfg.get("browser_provider") or "") != "ziniao_api":
            QMessageBox.warning(
                self,
                "浏览器类型不正确",
                "「店铺启动」是紫鸟浏览器专属功能。\n"
                "请先在「浏览器启动」中选择并启动「ZiNiao API」。",
            )
            return None
        required = (
            ("ziniao_api_port", "紫鸟 API 端口"),
            ("company", "公司名称"),
            ("username", "用户名"),
            ("password", "密码"),
        )
        for key, label in required:
            if not str(cfg.get(key) or "").strip():
                QMessageBox.warning(self, "配置缺失", f"请先在【浏览器启动】页填写【{label}】")
                return None
        return cfg

    def _set_running(self, running: bool) -> None:
        self._btn_load.setEnabled(not running)
        self._btn_open.setEnabled(not running)

    def _on_load_stores(self) -> None:
        cfg = self._validate_config()
        if not cfg:
            return
        self._start_worker(StoreLaunchWorker("list", cfg))

    def _on_open_store(self) -> None:
        cfg = self._validate_config()
        if not cfg:
            return
        store = self._selected_store()
        if not store:
            QMessageBox.warning(self, "未选择店铺", "请先获取并选择一个店铺")
            return
        self._start_worker(StoreLaunchWorker("open", cfg, store))

    def _start_worker(self, worker: StoreLaunchWorker) -> None:
        self._set_running(True)
        self._worker = worker
        worker.log.connect(self._append_log)
        worker.failed.connect(self._on_failed)
        worker.stores_loaded.connect(self._on_stores_loaded)
        worker.store_opened.connect(self._on_store_opened)
        worker.finished.connect(lambda: self._set_running(False))
        worker.start()

    def _selected_store(self) -> dict | None:
        index = self._combo_stores.currentIndex()
        if 0 <= index < len(self._stores):
            return self._stores[index]
        keyword = self._input_store.text().strip().lower()
        if not keyword:
            return None
        for store in self._stores:
            if keyword in store_label(store).lower():
                return store
        return None

    def _on_stores_loaded(self, stores: list) -> None:
        self._stores = stores
        self._combo_stores.clear()
        keyword = self._input_store.text().strip().lower()
        selected_index = 0
        for index, store in enumerate(stores):
            label = store_label(store)
            self._combo_stores.addItem(label)
            if keyword and keyword in label.lower():
                selected_index = index
        if stores:
            self._combo_stores.setCurrentIndex(selected_index)
        self._append_log("店铺列表已刷新")

    def _on_store_opened(self, result: dict) -> None:
        debugging_port = str(result.get("debuggingPort") or "").strip()
        launcher_page = str(result.get("launcherPage") or "").strip()
        ip_page = str(result.get("ipDetectionPage") or "").strip()
        store_name = str(result.get("_store_label") or self._combo_stores.currentText()).strip()
        store_oauth_value = str(result.get("_store_oauth") or result.get("browserOauth") or "").strip()
        updates = {
            "current_store": store_name,
            "current_store_oauth": store_oauth_value,
            "launcher_page": launcher_page,
            "current_home_url": launcher_page,
            "ip_detection_page": ip_page,
        }
        updates.update(active_debugging_port_update({"browser_provider": "ziniao_api"}, debugging_port))
        save_config(updates)
        self._append_log(f"店铺已打开: {store_name}")
        self._append_log(f"调试端口: {debugging_port or '未返回'}")
        if launcher_page:
            self._append_log(f"平台首页 URL: {launcher_page}")
        self._open_launcher_page(debugging_port, launcher_page)
        self.load_config()

    def _open_launcher_page(self, debugging_port: str, launcher_page: str) -> None:
        if not debugging_port:
            self._append_log("[WARN] 未返回调试端口，无法自动打开平台首页")
            return
        if not launcher_page:
            self._append_log("[WARN] 未返回平台首页 URL，跳过自动打开")
            return
        try:
            self._append_log("等待店铺浏览器调试端口就绪")
            wait_debug_port(debugging_port, timeout=25)
            self._append_log("通过 DevTools HTTP 打开平台首页")
            open_url_via_devtools(debugging_port, launcher_page)
            self._append_log("平台首页已通过 DevTools HTTP 打开")
        except Exception as e:
            self._append_log(f"[FAIL] 打开平台首页失败: {e}")

    def _on_failed(self, message: str) -> None:
        self._append_log(f"[FAIL] {message}")

    def _append_log(self, text: str) -> None:
        self._log.append_line(text)
