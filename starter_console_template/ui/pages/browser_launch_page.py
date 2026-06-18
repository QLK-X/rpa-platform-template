"""Browser launch page."""

import os

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.app_config import active_debugging_port, active_debugging_port_update, load_config, save_config
from core.chrome_bridge import ChromeBridgeClient, DEFAULT_BRIDGE_PORT, ensure_bridge_server
from core.browser_provider import PROVIDERS, get_provider
from core.browser_session import BrowserSession


class BrowserLaunchWorker(QThread):
    log = Signal(str)
    launch_finished = Signal(object)  # LaunchResult

    def __init__(self, provider, cfg: dict):
        super().__init__()
        self._provider = provider
        self._cfg = cfg

    def run(self):
        try:
            result = self._provider.launch(self._cfg)
        except Exception as exc:
            from core.browser_provider import LaunchResult
            result = LaunchResult(False, str(exc))
        self.launch_finished.emit(result)
from ui.widgets.log_panel import LogPanel


PROVIDER_LABELS = {
    "chrome": "Google Chrome",
    "chrome_attach": "Google Chrome（已有配置文件）",
    "chrome_extension_bridge": "Google Chrome（插件桥接）",
    "edge": "Microsoft Edge",
    "custom_chromium": "自定义 Chromium",
    "ziniao_api": "ZiNiao API",
}


class BrowserLaunchPage(QWidget):
    """Launch Chrome, Edge, custom Chromium, or ZiNiao API client."""

    _ADVANCED_ROWS = (
        "browser_workdir",
        "browser_user_data_dir",
        "browser_start_url",
        "browser_extra_args",
    )

    def __init__(self, main_window=None):
        super().__init__()
        self._main_window = main_window
        self._loading_config = False
        self._advanced_visible = False
        self._rows: dict[str, tuple[QLabel, QWidget]] = {}
        self._launch_worker: BrowserLaunchWorker | None = None
        self._build_ui()
        self.load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        title = QLabel("浏览器启动")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        group = QGroupBox("启动配置")
        form = QFormLayout(group)

        self._combo_provider = QComboBox()
        for key, provider in PROVIDERS.items():
            self._combo_provider.addItem(PROVIDER_LABELS.get(key, provider.name), key)
        self._add_form_row(form, "浏览器类型", self._combo_provider, "browser_provider")

        self._input_executable = QLineEdit()
        self._input_executable.setPlaceholderText("浏览器或紫鸟可执行文件路径")
        self._add_form_row(form, "可执行文件", self._input_executable, "browser_executable")

        self._input_debug_port = QLineEdit()
        self._input_debug_port.setPlaceholderText("例如 9222 / 19954")
        self._add_form_row(form, "调试端口", self._input_debug_port, "debugging_port")

        self._input_api_port = QLineEdit()
        self._input_api_port.setPlaceholderText("紫鸟 API 端口，例如 16851")
        self._add_form_row(form, "紫鸟 API 端口", self._input_api_port, "ziniao_api_port")

        self._input_bridge_port = QLineEdit()
        self._input_bridge_port.setPlaceholderText("Chrome 插件桥服务端口，例如 16880")
        self._input_bridge_port.setReadOnly(True)
        self._input_bridge_port.setToolTip("当前扩展固定连接 16880；如需改端口，需要同步修改扩展配置。")
        self._add_form_row(form, "插件桥端口", self._input_bridge_port, "chrome_bridge_port")

        self._input_company = QLineEdit()
        self._input_company.setPlaceholderText("用于调用紫鸟账号 API")
        self._add_form_row(form, "公司名称", self._input_company, "company")

        self._input_username = QLineEdit()
        self._input_username.setPlaceholderText("用于调用紫鸟账号 API")
        self._add_form_row(form, "用户名", self._input_username, "username")

        self._input_password = QLineEdit()
        self._input_password.setPlaceholderText("用于调用紫鸟账号 API")
        self._input_password.setEchoMode(QLineEdit.Password)
        self._add_form_row(form, "密码", self._input_password, "password")

        self._input_workdir = QLineEdit()
        self._input_workdir.setPlaceholderText("可选，部分 Electron 程序需要工作目录")
        self._add_form_row(form, "工作目录", self._input_workdir, "browser_workdir")

        self._input_profile = QLineEdit()
        self._input_profile.setPlaceholderText(".browser-profile")
        self._add_form_row(form, "用户数据目录", self._input_profile, "browser_user_data_dir")

        self._input_url = QLineEdit()
        self._input_url.setPlaceholderText("about:blank 或目标网址")
        self._add_form_row(form, "启动 URL", self._input_url, "browser_start_url")

        self._input_extra = QLineEdit()
        self._input_extra.setPlaceholderText("可选，例如 --disable-popup-blocking")
        self._add_form_row(form, "额外参数", self._input_extra, "browser_extra_args")

        for field in (
            self._input_executable,
            self._input_workdir,
            self._input_debug_port,
            self._input_api_port,
            self._input_bridge_port,
            self._input_company,
            self._input_username,
            self._input_password,
            self._input_profile,
            self._input_url,
            self._input_extra,
        ):
            field.textChanged.connect(self._save_current_config)

        self._combo_provider.currentIndexChanged.connect(self._on_provider_changed)
        layout.addWidget(group)

        self._btn_advanced = QPushButton("显示高级配置")
        self._btn_advanced.clicked.connect(self._toggle_advanced)
        layout.addWidget(self._btn_advanced)

        self._btn_detect = QPushButton("自动检测浏览器路径")
        self._btn_detect.clicked.connect(self._on_detect_browser_path)
        layout.addWidget(self._btn_detect)

        self._btn_launch = QPushButton("启动浏览器")
        self._btn_launch.clicked.connect(self._on_launch)
        layout.addWidget(self._btn_launch)

        status_group = QGroupBox("当前浏览器状态")
        status_layout = QVBoxLayout(status_group)
        self._state = QLabel("未连接")
        self._state.setWordWrap(True)
        self._state.setMinimumWidth(0)
        status_layout.addWidget(self._state)

        status_actions = QHBoxLayout()
        self._btn_read_state = QPushButton("连接并读取状态")
        self._btn_read_state.clicked.connect(self._on_read_state)
        status_actions.addStretch()
        status_actions.addWidget(self._btn_read_state)
        status_layout.addLayout(status_actions)
        layout.addWidget(status_group)

        self._log = LogPanel()
        layout.addWidget(self._log, 1)

    def _add_form_row(self, form: QFormLayout, label_text: str, widget: QWidget, key: str) -> None:
        label = QLabel(label_text)
        form.addRow(label, widget)
        self._rows[key] = (label, widget)

    def load_config(self) -> None:
        self._loading_config = True
        cfg = load_config()
        provider_key = cfg.get("browser_provider") or "chrome"
        index = self._combo_provider.findData(provider_key)
        if index >= 0:
            self._combo_provider.setCurrentIndex(index)
        self._input_executable.setText(str(cfg.get("browser_executable") or cfg.get("client_path") or ""))
        self._input_workdir.setText(str(cfg.get("browser_workdir") or ""))
        self._input_debug_port.setText(active_debugging_port(cfg) or "9222")
        self._input_api_port.setText(str(cfg.get("ziniao_api_port") or cfg.get("port") or "16851"))
        self._input_bridge_port.setText(str(cfg.get("chrome_bridge_port") or DEFAULT_BRIDGE_PORT))
        self._input_company.setText(str(cfg.get("company") or ""))
        self._input_username.setText(str(cfg.get("username") or ""))
        self._input_password.setText(str(cfg.get("password") or ""))
        self._input_profile.setText(str(cfg.get("browser_user_data_dir") or ".browser-profile"))
        self._input_url.setText(str(cfg.get("browser_start_url") or "about:blank"))
        self._input_extra.setText(str(cfg.get("browser_extra_args") or ""))
        self._loading_config = False
        self._update_field_visibility()
        self._refresh_state_summary()
        if self._main_window and hasattr(self._main_window, "refresh_navigation"):
            self._main_window.refresh_navigation()

    def _collect_config(self) -> dict:
        executable = self._input_executable.text().strip()
        api_port = self._input_api_port.text().strip()
        provider_key = str(self._combo_provider.currentData())
        updates = {
            "browser_provider": provider_key,
            "browser_executable": executable,
            "browser_workdir": self._input_workdir.text().strip(),
            "debugging_port": self._input_debug_port.text().strip(),
            "ziniao_api_port": api_port,
            "chrome_bridge_port": self._input_bridge_port.text().strip() or str(DEFAULT_BRIDGE_PORT),
            "company": self._input_company.text().strip(),
            "username": self._input_username.text().strip(),
            "password": self._input_password.text(),
            "client_path": executable,
            "port": api_port,
            "browser_user_data_dir": self._input_profile.text().strip(),
            "browser_start_url": self._input_url.text().strip(),
            "browser_extra_args": self._input_extra.text().strip(),
        }
        if provider_key not in {"ziniao_api", "chrome_extension_bridge"}:
            updates.update(active_debugging_port_update(updates, self._input_debug_port.text().strip()))
        return updates

    def _on_provider_changed(self) -> None:
        provider_key = str(self._combo_provider.currentData())
        provider = get_provider(provider_key)
        if not self._loading_config:
            defaults = provider.default_config()
            self._apply_provider_defaults(defaults)
            updates = {"browser_provider": provider_key, **defaults}
            if provider_key not in {"ziniao_api", "chrome_extension_bridge"} and defaults.get("debugging_port"):
                updates.update(active_debugging_port_update(updates, str(defaults.get("debugging_port"))))
            save_config(updates)
            if hasattr(self, "_log"):
                self._log.append_line(f"[OK] 已应用 {PROVIDER_LABELS.get(provider_key, provider.name)} 默认启动配置")
        self._update_field_visibility()
        self._refresh_state_summary()
        if self._main_window and hasattr(self._main_window, "refresh_navigation"):
            self._main_window.refresh_navigation()

    def _toggle_advanced(self) -> None:
        self._advanced_visible = not self._advanced_visible
        self._btn_advanced.setText("隐藏高级配置" if self._advanced_visible else "显示高级配置")
        self._update_field_visibility()

    def _update_field_visibility(self) -> None:
        provider_key = str(self._combo_provider.currentData())
        is_ziniao = provider_key == "ziniao_api"
        is_bridge = provider_key == "chrome_extension_bridge"

        self._set_row_visible("browser_executable", not is_bridge)
        self._set_row_visible("debugging_port", not is_ziniao and not is_bridge)
        self._set_row_visible("ziniao_api_port", is_ziniao)
        self._set_row_visible("chrome_bridge_port", is_bridge)
        self._set_row_visible("company", is_ziniao)
        self._set_row_visible("username", is_ziniao)
        self._set_row_visible("password", is_ziniao)

        for key in self._ADVANCED_ROWS:
            visible = self._advanced_visible
            if key in {"browser_user_data_dir", "browser_start_url", "browser_extra_args"}:
                visible = visible and not is_ziniao and not is_bridge
            if key == "browser_workdir":
                visible = visible and not is_bridge
            self._set_row_visible(key, visible)

    def _set_row_visible(self, key: str, visible: bool) -> None:
        row = self._rows.get(key)
        if not row:
            return
        label, widget = row
        label.setVisible(visible)
        widget.setVisible(visible)

    def _apply_provider_defaults(self, defaults: dict) -> None:
        mapping = {
            "browser_executable": self._input_executable,
            "browser_workdir": self._input_workdir,
            "debugging_port": self._input_debug_port,
            "ziniao_api_port": self._input_api_port,
            "chrome_bridge_port": self._input_bridge_port,
            "company": self._input_company,
            "username": self._input_username,
            "password": self._input_password,
            "browser_user_data_dir": self._input_profile,
            "browser_start_url": self._input_url,
            "browser_extra_args": self._input_extra,
        }
        for key, widget in mapping.items():
            if key in defaults:
                widget.setText(str(defaults.get(key) or ""))

    def _save_current_config(self) -> None:
        if self._loading_config:
            return
        save_config(self._collect_config())

    def _on_launch(self) -> None:
        if self._launch_worker and self._launch_worker.isRunning():
            self._log.append_line("[WARN] 启动中，请稍候…")
            return

        cfg = load_config()
        updates = self._collect_config()
        if not self._validate_launch_config(updates):
            return
        cfg.update(updates)
        save_config(updates)

        provider = get_provider(str(updates["browser_provider"]))
        self._log.append_line(f"[INFO] 准备启动: {PROVIDER_LABELS.get(provider.key, provider.name)}")
        self._btn_launch.setEnabled(False)
        self._btn_launch.setText("启动中…")

        self._launch_worker = BrowserLaunchWorker(provider, cfg)
        self._launch_worker.launch_finished.connect(lambda result: self._on_launch_finished(result, cfg))
        self._launch_worker.start()
        QTimer.singleShot(60000, self._on_launch_timeout)

    def _on_launch_finished(self, result, cfg: dict) -> None:
        if not self._launch_worker:
            return
        self._btn_launch.setEnabled(True)
        self._btn_launch.setText("启动浏览器")

        if not result.ok:
            self._log.append_line(f"[FAIL] {result.message}")
            self._append_launch_details(result)
            return

        if result.debugging_port:
            save_config(active_debugging_port_update(cfg, str(result.debugging_port)))
        self._log.append_line(f"[PASS] {result.message}")
        self._append_launch_details(result)
        if result.debugging_port:
            self._log.append_line(f"[OK] debugging_port={result.debugging_port}")
        if result.command:
            self._log.append_line("[OK] command=" + " ".join(result.command))
        self._log.append_line("[PASS] 浏览器启动成功")
        self._refresh_state_summary()
        self._launch_worker = None

    def _on_launch_timeout(self) -> None:
        if not self._launch_worker or not self._launch_worker.isRunning():
            return
        self._launch_worker.terminate()
        self._launch_worker.wait(3000)
        self._launch_worker = None
        self._btn_launch.setEnabled(True)
        self._btn_launch.setText("启动浏览器")
        self._log.append_line("[FAIL] 启动浏览器超时，未收到启动结果")
        self._log.append_line("[INFO] 如果使用「Google Chrome（已有配置文件）」，请先完全退出所有 Chrome 后再启动")

    def _on_detect_browser_path(self) -> None:
        provider_key = str(self._combo_provider.currentData())
        provider = get_provider(provider_key)
        self._log.append_line(f"[INFO] 开始自动检测: {PROVIDER_LABELS.get(provider_key, provider.name)}")

        path, details = provider.detect_executable()
        for detail in details:
            self._log.append_line(f"[INFO] {detail}")

        if not path:
            self._log.append_line("[FAIL] 未检测到可用路径，请手动填写")
            return

        self._input_executable.setText(path)
        self._input_workdir.setText(os.path.dirname(path))
        self._save_current_config()
        self._log.append_line(f"[PASS] 已检测到路径: {path}")

    def _append_launch_details(self, result) -> None:
        for detail in result.details or []:
            self._log.append_line(f"[INFO] {self._format_detail(detail)}")

    def _set_state_text(self, text: str, full_text: str | None = None) -> None:
        self._state.setText(text)
        self._state.setToolTip(full_text or text)

    @staticmethod
    def _short_display(value: str, limit: int = 120) -> str:
        text = str(value or "")
        if len(text) <= limit:
            return text
        keep = max(12, (limit - 3) // 2)
        return text[:keep] + "..." + text[-keep:]

    def _refresh_state_summary(self) -> None:
        if not hasattr(self, "_state"):
            return
        cfg = load_config()
        provider = str(cfg.get("browser_provider") or "未设置")
        if provider == "ziniao_api":
            business_url = str(cfg.get("current_business_url") or "").strip()
            if self._looks_like_plain_chrome_state({"url": business_url, "title": ""}):
                business_url = "疑似旧端口空白页，需重新读取"
            rows = [
                "浏览器类型: ZiNiao API",
                f"紫鸟 API 端口: {cfg.get('ziniao_api_port') or cfg.get('port') or '未设置'}",
                f"店铺浏览器调试端口: {cfg.get('ziniao_debugging_port') or '未设置'}",
                f"当前店铺: {cfg.get('current_store') or '未设置'}",
                f"当前业务 URL: {self._short_display(business_url or '未读取')}",
            ]
        elif provider == "chrome_extension_bridge":
            business_url = str(cfg.get("current_business_url") or "").strip()
            rows = [
                f"浏览器类型: {PROVIDER_LABELS.get(provider, provider)}",
                f"插件桥端口: {cfg.get('chrome_bridge_port') or DEFAULT_BRIDGE_PORT}",
                f"当前业务 URL: {self._short_display(business_url or '未读取')}",
            ]
        else:
            business_url = str(cfg.get("current_business_url") or "").strip()
            rows = [
                f"浏览器类型: {PROVIDER_LABELS.get(provider, provider)}",
                f"当前调试端口: {active_debugging_port(cfg) or '未设置'}",
                f"当前业务 URL: {self._short_display(business_url or '未读取')}",
            ]
        self._set_state_text("\n".join(rows))

    def _on_read_state(self) -> None:
        updates = self._collect_config()
        cfg = load_config()
        cfg.update(updates)
        save_config(updates)

        provider_key = str(cfg.get("browser_provider") or "")
        port = active_debugging_port(cfg)
        if provider_key == "chrome_extension_bridge":
            bridge_port = int(str(cfg.get("chrome_bridge_port") or DEFAULT_BRIDGE_PORT))
            try:
                ok, details = ensure_bridge_server(bridge_port)
                for detail in details:
                    self._log.append_line(f"[INFO] {self._format_detail(detail)}")
                if not ok:
                    raise RuntimeError("Chrome 插件桥服务启动失败")
                bridge_client = ChromeBridgeClient(bridge_port)
                for detail in bridge_client.status_summary():
                    self._log.append_line(f"[INFO] {self._format_detail(detail)}")
                state = bridge_client.state()
                full_text = (
                    f"bridge_port={state['bridge_port']}\n"
                    f"client_id={state.get('client_id') or ''}\n"
                    f"source={state.get('source') or ''}\n"
                    f"url={state['url']}\n"
                    f"title={state['title']}\n"
                    f"readyState={state.get('readyState') or ''}"
                )
                text = (
                    f"bridge_port={state['bridge_port']}\n"
                    f"client_id={self._short_display(state.get('client_id') or '', 96)}\n"
                    f"source={state.get('source') or ''}\n"
                    f"url={self._short_display(state['url'])}\n"
                    f"title={state['title']}\n"
                    f"readyState={state.get('readyState') or ''}"
                )
                self._set_state_text(text, full_text)
                save_config({
                    "chrome_bridge_port": str(bridge_port),
                    "current_business_url": state["url"],
                    "chrome_bridge_last_client_id": state.get("client_id") or "",
                })
                self._log.append_line("[PASS] Chrome 插件桥连接成功")
                self._log.append_line(full_text)
            except Exception as exc:
                self._log.append_line(f"[FAIL] Chrome 插件桥连接失败: {exc}")
                try:
                    bridge_client = ChromeBridgeClient(bridge_port)
                    for detail in bridge_client.status_summary():
                        self._log.append_line(f"[INFO] {self._format_detail(detail)}")
                except Exception:
                    pass
                self._log.append_line("[INFO] 请确认桥接服务已启动、扩展已启用，并刷新目标网页")
                self._refresh_state_summary()
            return

        if provider_key == "ziniao_api":
            store_name = str(cfg.get("current_store") or "").strip()
            if not port or not store_name:
                self._log.append_line("[WARN] 紫鸟 API 本体不是店铺浏览器，不能直接读取页面状态")
                self._log.append_line("[INFO] 请先在「店铺启动」中打开目标店铺，拿到 debuggingPort 后再连接")
                self._refresh_state_summary()
                return

        if not port.isdigit():
            self._log.append_line("[FAIL] 当前调试端口不是数字")
            self._refresh_state_summary()
            return

        try:
            state = BrowserSession(int(port)).state()
            full_text = f"port={state['port']}\nurl={state['url']}\ntitle={state['title']}"
            text = f"port={state['port']}\nurl={self._short_display(state['url'])}\ntitle={state['title']}"
            self._set_state_text(text, full_text)
            if provider_key == "ziniao_api" and self._looks_like_plain_chrome_state(state):
                self._log.append_line("[WARN] 已连接到调试端口，但当前页面像普通 Chrome 空白页")
                self._log.append_line("[WARN] 这通常说明保存的是旧端口，或尚未通过「店铺启动」打开紫鸟店铺浏览器")
                self._log.append_line("[INFO] 本次不会把该页面状态保存为紫鸟业务 URL")
                self._log.append_line(text)
                return

            save_updates = active_debugging_port_update(cfg, port)
            save_updates["current_business_url"] = state["url"]
            save_config(save_updates)
            self._log.append_line("[PASS] 浏览器连接成功")
            self._log.append_line(text)
        except Exception as exc:
            self._log.append_line(f"[FAIL] 浏览器连接失败: {exc}")
            self._refresh_state_summary()

    @staticmethod
    def _looks_like_plain_chrome_state(state: dict) -> bool:
        url = str(state.get("url") or "").strip().lower()
        title = str(state.get("title") or "").strip().lower()
        plain_urls = ("chrome://newtab", "edge://newtab", "about:blank")
        plain_titles = {"new tab", "新标签页", "about:blank", ""}
        return url.startswith(plain_urls) and title in plain_titles

    @staticmethod
    def _format_detail(detail: str) -> str:
        labels = {
            "executable": "可执行文件",
            "workdir": "工作目录",
            "pid": "进程 PID",
            "debugging_port": "调试端口",
            "attach_mode": "连接模式",
            "api_port": "紫鸟 API 端口",
            "company_configured": "已填写公司名称",
            "username_configured": "已填写用户名",
            "password_configured": "已填写密码",
            "process_state": "进程状态",
            "api_ready": "HTTP API 是否响应",
            "api_probe_after": "API 响应用时",
            "update_core_result": "updateCore 返回",
            "update_core_state": "updateCore 状态",
            "last_api_probe": "最后一次 API 探测",
            "hint": "提示",
            "process_exit_code": "进程退出码",
        }
        labels.update({
            "bridge_port": "插件桥端口",
            "bridge_state": "插件桥状态",
            "bridge_pid": "插件桥 PID",
            "bridge_exit_code": "插件桥退出码",
            "initial_probe": "初始检测",
            "status_clients": "插件桥已注册页面数",
            "status_active_clients": "插件桥活跃页面数",
            "status_latest_client": "最近页面 client_id",
            "status_latest_client_age": "最近页面未轮询时长",
            "status_active_client_max_age": "活跃判定窗口",
        })
        if "=" not in detail:
            return detail
        key, value = detail.split("=", 1)
        return f"{labels.get(key, key)}: {value}"

    def _validate_launch_config(self, cfg: dict) -> bool:
        provider_key = str(cfg.get("browser_provider") or "")
        if provider_key == "chrome_extension_bridge":
            if not str(cfg.get("chrome_bridge_port") or "").strip().isdigit():
                QMessageBox.warning(self, "必填项缺失", "请填写数字形式的插件桥端口。")
                return False
            return True
        if provider_key != "ziniao_api":
            return True

        required = (
            ("browser_executable", "可执行文件"),
            ("ziniao_api_port", "紫鸟 API 端口"),
        )
        for key, label in required:
            if not str(cfg.get(key) or "").strip():
                QMessageBox.warning(self, "必填项缺失", f"请填写「{label}」")
                return False
        return True
