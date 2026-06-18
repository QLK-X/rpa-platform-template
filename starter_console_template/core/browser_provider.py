"""Browser provider abstraction for launching debuggable browsers."""

import json
import os
import shutil
import shlex
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from core.chrome_bridge import DEFAULT_BRIDGE_PORT, ensure_bridge_server

if os.name == "nt":
    import winreg


@dataclass
class LaunchResult:
    ok: bool
    message: str
    debugging_port: int | None = None
    command: list[str] | None = None
    details: list[str] | None = None


class BrowserProvider:
    """Base browser provider contract."""

    key = "base"
    name = "Base"
    supports_direct_debugging = False

    def default_config(self) -> dict:
        return {}

    def launch(self, cfg: dict) -> LaunchResult:
        raise NotImplementedError

    def detect_executable(self) -> tuple[str, list[str]]:
        return "", ["当前 provider 不支持自动检测"]


class ChromiumProvider(BrowserProvider):
    """Launch Chrome, Edge, or another Chromium-based browser."""

    key = "chromium"
    name = "Chromium"
    supports_direct_debugging = True

    def __init__(self, key: str, name: str, default_executable: str = ""):
        self.key = key
        self.name = name
        self.default_executable = default_executable

    def default_config(self) -> dict:
        detected, _ = self.detect_executable()
        executable = detected or self.default_executable
        port_map = {
            "chrome": "9222",
            "edge": "9223",
            "custom_chromium": "9222",
        }
        profile_map = {
            "chrome": ".browser-profiles/chrome",
            "edge": ".browser-profiles/edge",
            "custom_chromium": ".browser-profiles/custom-chromium",
        }
        return {
            "browser_executable": executable,
            "browser_workdir": os.path.dirname(executable) if executable else "",
            "debugging_port": port_map.get(self.key, "9222"),
            "browser_user_data_dir": profile_map.get(self.key, ".browser-profile"),
            "browser_start_url": "about:blank",
            "browser_extra_args": "",
        }

    def detect_executable(self) -> tuple[str, list[str]]:
        if self.key == "chrome":
            candidates = detect_chromium_candidates(
                app_name="Google Chrome",
                process_names=("chrome.exe",),
                executable_names=("chrome.exe",),
                registry_names=("chrome.exe",),
                install_dirs=chrome_install_dirs(),
            )
        elif self.key == "edge":
            candidates = detect_chromium_candidates(
                app_name="Microsoft Edge",
                process_names=("msedge.exe",),
                executable_names=("msedge.exe",),
                registry_names=("msedge.exe",),
                install_dirs=edge_install_dirs(),
            )
        else:
            candidates = detect_chromium_candidates(
                app_name="Custom Chromium",
                process_names=("chrome.exe", "msedge.exe", "chromium.exe"),
                executable_names=("chromium.exe", "chrome.exe", "msedge.exe"),
                registry_names=("chrome.exe", "msedge.exe"),
                install_dirs=chrome_install_dirs() + edge_install_dirs() + chromium_install_dirs(),
            )
        return first_existing_candidate(candidates)

    def launch(self, cfg: dict) -> LaunchResult:
        port = int(str(cfg.get("debugging_port") or "9222"))
        executable = (cfg.get("browser_executable") or self.default_executable).strip()
        if not executable:
            return LaunchResult(False, f"{self.name} executable is not configured")
        if not Path(executable).exists():
            return LaunchResult(False, f"Browser executable does not exist: {executable}")

        user_data_dir = (cfg.get("browser_user_data_dir") or ".browser-profile").strip()
        start_url = (cfg.get("browser_start_url") or "about:blank").strip()
        extra_args = shlex.split(cfg.get("browser_extra_args") or "")

        command = [
            executable,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_data_dir}",
            *extra_args,
            start_url,
        ]

        workdir = (cfg.get("browser_workdir") or "").strip() or None
        process = popen_browser(command, cwd=workdir)
        details = [
            f"executable={executable}",
            f"workdir={workdir or os.getcwd()}",
            f"pid={process.pid}",
            f"debugging_port={port}",
        ]

        port_ready = False
        for attempt in range(1, 61):  # 最多等 30 秒（每 0.5s 检查一次）
            time.sleep(0.5)
            if process.poll() is not None:
                details.append(f"process_exit_code={process.returncode}")
                return LaunchResult(False, f"{self.name} 进程意外退出（exit={process.returncode}）", None, command, details)
            if _port_is_reachable(port):
                details.append(f"port_ready_after={attempt * 0.5:.1f}s")
                port_ready = True
                break

        if not port_ready:
            details.append("hint=调试端口 30 秒内未就绪")

        return LaunchResult(True, f"{self.name} 已启动" + ("，调试端口已就绪" if port_ready else "，调试端口尚未就绪"), port, command, details)


class ZiniaoApiProvider(BrowserProvider):
    """Launch ZiNiao client in official HTTP API mode."""

    key = "ziniao_api"
    name = "ZiNiao API"
    supports_direct_debugging = False

    def default_config(self) -> dict:
        executable, _ = self.detect_executable()
        return {
            "browser_executable": executable,
            "browser_workdir": os.path.dirname(executable) if executable else "",
            "ziniao_api_port": "16851",
            "debugging_port": "",
            "browser_user_data_dir": "",
            "browser_start_url": "",
            "browser_extra_args": "",
        }

    def detect_executable(self) -> tuple[str, list[str]]:
        return first_existing_candidate(detect_ziniao_candidates())

    def resolve_executable(self, cfg: dict) -> tuple[str, list[str]]:
        configured = str(
            cfg.get("browser_executable") or cfg.get("client_path") or ""
        ).strip()
        details: list[str] = []
        if configured:
            if Path(configured).exists():
                return configured, [f"configured_path={configured}"]
            details.append(f"configured_path_missing={configured}")

        detected, detection_details = self.detect_executable()
        details.extend(detection_details)
        return detected, details

    def launch(self, cfg: dict) -> LaunchResult:
        api_port = int(str(cfg.get("ziniao_api_port") or "16851"))
        user_info = {
            "company": str(cfg.get("company") or "").strip(),
            "username": str(cfg.get("username") or "").strip(),
            "password": str(cfg.get("password") or ""),
        }
        existing_api = send_ziniao_http(api_port, "updateCore", user_info)
        if existing_api is not None:
            return LaunchResult(
                True,
                "紫鸟 HTTP API 已运行",
                None,
                None,
                [
                    f"api_port={api_port}",
                    "process_state=already_running",
                    f"update_core_result={format_probe_result(existing_api)}",
                    "api_ready=True",
                ],
            )

        executable, detection_details = self.resolve_executable(cfg)
        if not executable:
            return LaunchResult(
                False,
                "未检测到紫鸟客户端，请确认已安装紫鸟浏览器",
                None,
                None,
                detection_details,
            )

        workdir = (cfg.get("browser_workdir") or "").strip() or os.path.dirname(executable)
        if workdir and not Path(workdir).exists():
            return LaunchResult(False, f"ZiNiao workdir does not exist: {workdir}")

        command = [
            executable,
            "--run_type=web_driver",
            "--ipc_type=http",
            f"--port={api_port}",
        ]
        process = popen_browser(command, cwd=workdir or None)

        details = detection_details + [
            f"executable={executable}",
            f"workdir={workdir or os.getcwd()}",
            f"api_port={api_port}",
            f"pid={process.pid}",
            f"company_configured={bool(str(cfg.get('company') or '').strip())}",
            f"username_configured={bool(str(cfg.get('username') or '').strip())}",
            "password_configured=" + str(bool(str(cfg.get("password") or "").strip())),
        ]

        api_ready = False
        last_probe_result = "no_response"
        process_exit_code = None

        for second in range(1, 9):
            time.sleep(1)
            returncode = process.poll()
            if returncode is not None and process_exit_code is None:
                process_exit_code = returncode
                details.append(f"process_exit_code={returncode}")
                if returncode != 0:
                    details.append("process_state=launcher_exited_abnormally")
                    return LaunchResult(
                        False,
                        "ZiNiao launcher exited abnormally before API port became available",
                        None,
                        command,
                        details,
                    )

            result = send_ziniao_http(api_port, "updateCore", user_info)
            last_probe_result = format_probe_result(result)
            if result is None:
                continue

            details.append(f"api_probe_after={second}s")
            details.append(f"update_core_result={format_probe_result(result)}")
            code = result.get("statusCode")
            if code is None or str(code) in {"0", "-10003"}:
                details.append("update_core_state=ready_or_unsupported")
                api_ready = True
                break
            details.append(f"update_core_state=waiting_status_{code}")

        if process_exit_code is None:
            details.append("process_state=running")
        elif process_exit_code == 0:
            details.append("process_state=launcher_exited_normally")
        else:
            details.append("process_state=launcher_exited_abnormally")
        details.append(f"api_ready={api_ready}")
        if not api_ready:
            details.append(f"last_api_probe={last_probe_result}")
            details.append(
                "hint=启动器退出码 0 不代表失败。请检查紫鸟窗口或系统托盘；如果已有普通模式紫鸟，请从托盘彻底退出后重试 API 模式。"
            )

        return LaunchResult(
            api_ready,
            (
                "紫鸟客户端已启动，HTTP API 已响应"
                if api_ready
                else "紫鸟客户端启动后 HTTP API 仍未响应，请检查紫鸟窗口或系统托盘"
            ),
            None,
            command,
            details,
        )


class ChromeAttachProvider(ChromiumProvider):
    """Connect to an already-running Chrome, or launch Chrome with the system user profile."""

    def __init__(self):
        super().__init__("chrome_attach", "Google Chrome（已有配置文件）", default_chrome_path())

    def detect_executable(self) -> tuple[str, list[str]]:
        candidates = detect_chromium_candidates(
            app_name="Google Chrome",
            process_names=("chrome.exe",),
            executable_names=("chrome.exe",),
            registry_names=("chrome.exe",),
            install_dirs=chrome_install_dirs(),
        )
        return first_existing_candidate(candidates)

    def default_config(self) -> dict:
        detected, _ = self.detect_executable()
        executable = detected or self.default_executable or ""
        return {
            "browser_executable": executable,
            "browser_workdir": os.path.dirname(executable) if executable else "",
            "debugging_port": "9222",
            "browser_user_data_dir": default_chrome_user_data_dir(),
            "browser_start_url": "about:blank",
            "browser_extra_args": "",
        }

    def launch(self, cfg: dict) -> LaunchResult:
        port = int(str(cfg.get("debugging_port") or "9222"))
        executable = (cfg.get("browser_executable") or self.default_executable).strip()
        user_data_dir = (cfg.get("browser_user_data_dir") or default_chrome_user_data_dir()).strip()
        start_url = (cfg.get("browser_start_url") or "about:blank").strip()
        extra_args = shlex.split(cfg.get("browser_extra_args") or "")

        if not executable:
            return LaunchResult(False, "Chrome 可执行文件未配置")
        if not Path(executable).exists():
            return LaunchResult(False, f"Chrome 可执行文件不存在: {executable}")
        if not user_data_dir:
            return LaunchResult(False, "Chrome 用户数据目录未配置")

        if _port_is_reachable(port):
            return LaunchResult(
                True,
                f"已检测到运行中的 Chrome 调试端口 {port}，可直接连接",
                port,
                details=["attach_mode=existing_debug_port", f"debugging_port={port}"],
            )

        if _chrome_is_running():
            return LaunchResult(
                False,
                chrome_attach_error_message(port, user_data_dir, "Chrome 已经在运行，但当前调试端口没有响应。"),
                details=[
                    "hint=chrome_running_without_debug_port",
                    f"debugging_port={port}",
                    f"user_data_dir={user_data_dir}",
                ],
            )

        command = [
            executable,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--remote-allow-origins=*",
            *extra_args,
            start_url,
        ]
        workdir = (cfg.get("browser_workdir") or "").strip() or os.path.dirname(executable) or None
        process = popen_browser(command, cwd=workdir)
        details = [
            "attach_mode=launch_existing_user_data",
            f"executable={executable}",
            f"workdir={workdir or os.getcwd()}",
            f"user_data_dir={user_data_dir}",
            f"pid={process.pid}",
            f"debugging_port={port}",
        ]

        for attempt in range(1, 81):
            time.sleep(0.5)
            returncode = process.poll()
            if returncode is not None:
                details.append(f"process_exit_code={returncode}")
                return LaunchResult(
                    False,
                    chrome_attach_error_message(port, user_data_dir, f"Chrome 进程提前退出，退出码 {returncode}。"),
                    None,
                    command,
                    details,
                )
            if _port_is_reachable(port):
                details.append(f"port_ready_after={attempt * 0.5:.1f}s")
                return LaunchResult(True, f"Chrome 已用现有用户数据目录启动，调试端口 {port} 已就绪", port, command, details)

        details.append("hint=debug_port_not_ready_after_40s")
        return LaunchResult(
            False,
            chrome_attach_error_message(port, user_data_dir, f"Chrome 窗口已启动，但调试端口 {port} 在 40 秒内没有响应。"),
            None,
            command,
            details,
        )


class ChromeExtensionBridgeProvider(BrowserProvider):
    """Use the Chrome extension bridge for a normal logged-in Chrome profile."""

    key = "chrome_extension_bridge"
    name = "Google Chrome（插件桥接）"
    supports_direct_debugging = False

    def default_config(self) -> dict:
        return {
            "chrome_bridge_port": str(DEFAULT_BRIDGE_PORT),
            "browser_executable": "",
            "browser_workdir": "",
            "debugging_port": "",
            "browser_user_data_dir": "",
            "browser_start_url": "",
            "browser_extra_args": "",
        }

    def detect_executable(self) -> tuple[str, list[str]]:
        return "", ["插件桥接模式不需要检测 Chrome 路径；请在普通 Chrome 中安装 RPA Chrome Bridge 扩展。"]

    def launch(self, cfg: dict) -> LaunchResult:
        port = int(str(cfg.get("chrome_bridge_port") or DEFAULT_BRIDGE_PORT))
        ok, details = ensure_bridge_server(port)
        if ok:
            details.append("hint=请确认 Chrome 扩展已启用，并刷新目标网页后再读取状态或扫描元素。")
            return LaunchResult(
                True,
                f"Chrome 插件桥服务已就绪，端口 {port}",
                None,
                details=details,
            )
        details.append("hint=请手动运行 tools/chrome_rpa_bridge_server.py，或检查端口是否被占用。")
        return LaunchResult(
            False,
            f"Chrome 插件桥服务启动失败，端口 {port}",
            None,
            details=details,
        )


def default_chrome_path() -> str:
    path, _ = first_existing_candidate(
        detect_chromium_candidates(
            app_name="Google Chrome",
            process_names=("chrome.exe",),
            executable_names=("chrome.exe",),
            registry_names=("chrome.exe",),
            install_dirs=chrome_install_dirs(),
        )
    )
    return path


def default_chrome_user_data_dir() -> str:
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        return str(Path(local_app_data) / "Google" / "Chrome" / "User Data")
    return ""


def _port_is_reachable(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def _chrome_is_running() -> bool:
    if os.name != "nt":
        return False
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "if (Get-Process chrome -ErrorAction SilentlyContinue) { 'YES' }"],
            capture_output=True, text=True, timeout=5,
        )
        return "YES" in result.stdout
    except Exception:
        return False


def popen_browser(command: list[str], cwd: str | None = None):
    kwargs = {
        "cwd": cwd,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    return subprocess.Popen(command, **kwargs)


def chrome_attach_error_message(port: int, user_data_dir: str, prefix: str) -> str:
    return (
        f"{prefix}\n\n"
        "这通常不是 AI 连接代码的问题，而是 Chrome 没有真正开放 DevTools 调试端口。\n"
        "使用已有用户数据目录时，需要满足两个条件：\n"
        "1. 启动前完全关闭所有普通 Chrome 窗口和后台进程。\n"
        "2. 由本程序用 --remote-debugging-port 启动 Chrome。\n\n"
        "处理方法：\n"
        "1. 右键任务栏/托盘里的 Chrome 图标，选择「退出」。\n"
        "2. 在 Chrome 设置里关闭「关闭 Google Chrome 后继续运行后台应用」。\n"
        "3. 回到本程序点击「启动浏览器」。\n"
        "4. 启动成功后再点击「连接并读取状态」。\n\n"
        f"手动排查命令示例：chrome.exe --remote-debugging-port={port} --user-data-dir=\"{user_data_dir}\""
    )


def default_edge_path() -> str:
    path, _ = first_existing_candidate(
        detect_chromium_candidates(
            app_name="Microsoft Edge",
            process_names=("msedge.exe",),
            executable_names=("msedge.exe",),
            registry_names=("msedge.exe",),
            install_dirs=edge_install_dirs(),
        )
    )
    return path


def default_ziniao_path() -> str:
    path, _ = first_existing_candidate(detect_ziniao_candidates())
    return path


def detect_chromium_candidates(
    app_name: str,
    process_names: tuple[str, ...],
    executable_names: tuple[str, ...],
    registry_names: tuple[str, ...],
    install_dirs: list[str],
) -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    candidates.extend(detect_running_process_paths(process_names))
    candidates.extend(detect_registry_app_paths(registry_names))
    candidates.extend(detect_registry_uninstall_paths(app_name, executable_names))
    candidates.extend(detect_path_executables(executable_names))
    for install_dir in install_dirs:
        candidates.append((install_dir, "常见安装目录"))
    return dedupe_candidates(candidates)


def detect_ziniao_candidates() -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    candidates.extend(detect_running_process_paths(("ziniao.exe",)))
    candidates.extend(detect_registry_app_paths(("ziniao.exe",)))
    candidates.extend(detect_registry_uninstall_paths("ZiNiao", ("ziniao.exe",)))
    candidates.extend(detect_registry_uninstall_paths("紫鸟", ("ziniao.exe",)))
    candidates.extend(detect_path_executables(("ziniao.exe",)))
    candidates.extend(
        [
            (r"D:\app\ziniao\ziniao.exe", "常见安装目录"),
            (r"D:\ziniao\ziniao.exe", "常见安装目录"),
            (r"C:\Program Files\ziniao\ziniao.exe", "常见安装目录"),
            (r"C:\Program Files (x86)\ziniao\ziniao.exe", "常见安装目录"),
            (str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ziniao" / "ziniao.exe"), "LOCALAPPDATA"),
        ]
    )
    return dedupe_candidates(candidates)


def detect_running_process_paths(process_names: tuple[str, ...]) -> list[tuple[str, str]]:
    if os.name != "nt":
        return []
    names = ",".join(process_names)
    command = [
        "powershell",
        "-NoProfile",
        "-Command",
        (
            "$names=@("
            + ",".join(repr(name) for name in process_names)
            + "); "
            "Get-Process | Where-Object { $names -contains ($_.ProcessName + '.exe') } | "
            "ForEach-Object { $_.Path }"
        ),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except Exception:
        return []
    candidates = []
    for line in result.stdout.splitlines():
        path = line.strip()
        if path:
            candidates.append((path, f"运行中进程: {names}"))
    return candidates


def detect_registry_app_paths(executable_names: tuple[str, ...]) -> list[tuple[str, str]]:
    if os.name != "nt":
        return []
    candidates: list[tuple[str, str]] = []
    roots = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    views = (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY)
    for root in roots:
        for view in views:
            for exe_name in executable_names:
                subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
                value = read_registry_value(root, subkey, "", view)
                if value:
                    candidates.append((value, "注册表 App Paths"))
    return candidates


def detect_registry_uninstall_paths(app_name: str, executable_names: tuple[str, ...]) -> list[tuple[str, str]]:
    if os.name != "nt":
        return []
    candidates: list[tuple[str, str]] = []
    roots = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    views = (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY)
    uninstall_roots = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    )
    for root in roots:
        for view in views:
            for uninstall_root in uninstall_roots:
                for display_name, install_location in iter_uninstall_entries(root, uninstall_root, view):
                    if app_name.lower() not in display_name.lower():
                        continue
                    for exe_name in executable_names:
                        if install_location:
                            candidates.append((str(Path(install_location) / exe_name), "注册表卸载信息"))
    return candidates


def iter_uninstall_entries(root, subkey: str, view: int):
    try:
        access = winreg.KEY_READ | view
        with winreg.OpenKey(root, subkey, 0, access) as key:
            count = winreg.QueryInfoKey(key)[0]
            for index in range(count):
                try:
                    child_name = winreg.EnumKey(key, index)
                    child_path = subkey + "\\" + child_name
                    display_name = read_registry_value(root, child_path, "DisplayName", view) or ""
                    install_location = read_registry_value(root, child_path, "InstallLocation", view) or ""
                    yield str(display_name), str(install_location)
                except OSError:
                    continue
    except OSError:
        return


def read_registry_value(root, subkey: str, value_name: str, view: int) -> str:
    try:
        access = winreg.KEY_READ | view
        with winreg.OpenKey(root, subkey, 0, access) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return str(value)
    except OSError:
        return ""


def detect_path_executables(executable_names: tuple[str, ...]) -> list[tuple[str, str]]:
    candidates = []
    for exe_name in executable_names:
        path = shutil.which(exe_name)
        if path:
            candidates.append((path, "系统 PATH"))
        candidates.extend(detect_where_executable(exe_name))
    return candidates


def detect_where_executable(exe_name: str) -> list[tuple[str, str]]:
    if os.name != "nt":
        return []
    try:
        result = subprocess.run(["where", exe_name], capture_output=True, text=True, timeout=5)
    except Exception:
        return []
    return [(line.strip(), "where 命令") for line in result.stdout.splitlines() if line.strip()]


def chrome_install_dirs() -> list[str]:
    return [
        env_path("PROGRAMFILES", "Google", "Chrome", "Application", "chrome.exe"),
        env_path("PROGRAMFILES(X86)", "Google", "Chrome", "Application", "chrome.exe"),
        env_path("LOCALAPPDATA", "Google", "Chrome", "Application", "chrome.exe"),
    ]


def edge_install_dirs() -> list[str]:
    return [
        env_path("PROGRAMFILES", "Microsoft", "Edge", "Application", "msedge.exe"),
        env_path("PROGRAMFILES(X86)", "Microsoft", "Edge", "Application", "msedge.exe"),
        env_path("LOCALAPPDATA", "Microsoft", "Edge", "Application", "msedge.exe"),
    ]


def chromium_install_dirs() -> list[str]:
    return [
        env_path("PROGRAMFILES", "Chromium", "Application", "chromium.exe"),
        env_path("PROGRAMFILES(X86)", "Chromium", "Application", "chromium.exe"),
        env_path("LOCALAPPDATA", "Chromium", "Application", "chromium.exe"),
    ]


def env_path(env_name: str, *parts: str) -> str:
    root = os.environ.get(env_name, "")
    return str(Path(root).joinpath(*parts)) if root else ""


def first_existing_candidate(candidates: list[tuple[str, str]]) -> tuple[str, list[str]]:
    details = []
    for path, source in candidates:
        if not path:
            continue
        exists = Path(path).exists()
        details.append(f"{source}: {path} ({'存在' if exists else '不存在'})")
        if exists:
            return path, details
    return "", details


def dedupe_candidates(candidates: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    out = []
    for path, source in candidates:
        if not path:
            continue
        key = str(Path(path)).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append((path, source))
    return out


def send_ziniao_http(port: int, action: str, user_info: dict) -> dict | None:
    data = {"action": action, "requestId": str(uuid.uuid4())}
    data.update(user_info)
    payload = json.dumps(data).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}",
        data=payload,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            raw = response.read().decode("utf-8", errors="replace")
        return json.loads(raw)
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return None


def format_probe_result(result: dict | None) -> str:
    if result is None:
        return "no_response"
    try:
        return json.dumps(result, ensure_ascii=False)
    except TypeError:
        return str(result)


PROVIDERS = {
    "chrome": ChromiumProvider("chrome", "Google Chrome", default_chrome_path()),
    "chrome_attach": ChromeAttachProvider(),
    "chrome_extension_bridge": ChromeExtensionBridgeProvider(),
    "edge": ChromiumProvider("edge", "Microsoft Edge", default_edge_path()),
    "custom_chromium": ChromiumProvider("custom_chromium", "Custom Chromium"),
    "ziniao_api": ZiniaoApiProvider(),
}


def get_provider(key: str) -> BrowserProvider:
    return PROVIDERS.get(key) or PROVIDERS["chrome"]
