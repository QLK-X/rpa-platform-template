"""Chrome extension bridge HTTP client."""

from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


DEFAULT_BRIDGE_PORT = 16880
_IN_PROCESS_SERVER = None


class ChromeBridgeClient:
    """Client for the local Chrome RPA Bridge extension server."""

    def __init__(self, port: int = DEFAULT_BRIDGE_PORT, timeout: float = 10, client_id: str = ""):
        self.port = int(port)
        self.timeout = float(timeout)
        self.client_id = str(client_id or "")

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def status(self) -> dict:
        return self._get_json("/api/status")

    def status_summary(self) -> list[str]:
        status = self.status()
        now = time.time()
        clients = status.get("clients") or {}
        active = status.get("active_clients") or {}
        rows = [
            f"status_clients={len(clients) if isinstance(clients, dict) else 0}",
            f"status_active_clients={len(active) if isinstance(active, dict) else 0}",
        ]
        if isinstance(clients, dict) and clients:
            latest_id, latest_seen = max(
                clients.items(),
                key=lambda item: float(item[1] or 0),
            )
            rows.append(f"status_latest_client={latest_id}")
            rows.append(f"status_latest_client_age={max(0, now - float(latest_seen or 0)):.1f}s")
        if status.get("active_client_max_age"):
            rows.append(f"status_active_client_max_age={status.get('active_client_max_age')}s")
        return rows

    def state(self) -> dict:
        result = self.run("state")
        data = result.get("data") or {}
        response = data.get("response") or {}
        return {
            "bridge_port": self.port,
            "client_id": result.get("client_id") or self.client_id,
            "source": result.get("source") or "",
            "url": response.get("url") or data.get("tabUrl") or "",
            "title": response.get("title") or data.get("tabTitle") or "",
            "readyState": response.get("readyState") or "",
        }

    def scan_elements(
        self,
        *,
        max_top: int = 900,
        offset_top: int = 0,
        segment_height: int = 0,
        limit: int = 80,
        all_frames: bool = False,
        include_shadow: bool = True,
    ) -> dict:
        result = self._run_with_params(
            "scan",
            {
                "maxTop": str(int(max_top)),
                "offsetTop": str(max(0, int(offset_top))),
                "segmentHeight": str(max(0, int(segment_height))),
                "limit": str(max(1, min(1000, int(limit)))),
                "allFrames": self._bool_text(all_frames),
                "includeShadow": self._bool_text(include_shadow),
            },
        )
        data = result.get("data") or {}
        response = data.get("response") or {}
        return response if isinstance(response, dict) else {}

    def scan_top_elements(self, max_top: int = 900, limit: int = 80) -> list[dict]:
        response = self.scan_elements(max_top=max_top, limit=limit)
        elements = response.get("elements") or []
        return elements if isinstance(elements, list) else []

    def find_elements(
        self,
        *,
        text: str = "",
        exact: bool = False,
        role: str = "",
        tag: str = "",
        attrs: dict[str, str] | None = None,
        limit: int = 10,
        all_frames: bool = False,
        include_shadow: bool = True,
    ) -> list[dict]:
        result = self._run_with_params(
            "find",
            {
                "text": str(text or ""),
                "exact": self._bool_text(exact),
                "role": str(role or ""),
                "tag": str(tag or ""),
                "attr": json.dumps(attrs or {}, ensure_ascii=False),
                "limit": str(max(1, min(1000, int(limit)))),
                "allFrames": self._bool_text(all_frames),
                "includeShadow": self._bool_text(include_shadow),
            },
        )
        data = result.get("data") or {}
        response = data.get("response") or {}
        elements = response.get("elements") or []
        return elements if isinstance(elements, list) else []

    def run(self, action: str) -> dict:
        params = {"action": action, "timeout": str(int(self.timeout))}
        if self.client_id:
            params["client_id"] = self.client_id
        query = urllib.parse.urlencode(params)
        payload = self._get_json(f"/api/run?{query}", timeout=self.timeout + 2)
        result = payload.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"Chrome 插件桥返回结果格式异常: {payload}")
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "Chrome 插件桥命令执行失败")
        return result

    @staticmethod
    def _bool_text(value: bool) -> str:
        return "true" if value else "false"

    @staticmethod
    def _locator_params(
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict[str, str]:
        return {
            "selector": str(selector or ""),
            "frameId": str(max(0, int(frame_id))),
            "shadowPath": json.dumps(shadow_path or [], ensure_ascii=False),
        }

    def input_selector(
        self,
        selector: str,
        text: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params["text"] = text
        return self._run_with_params("input", params)

    def click_selector(
        self,
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        return self._run_with_params(
            "click",
            self._locator_params(
                selector,
                frame_id=frame_id,
                shadow_path=shadow_path,
            ),
        )

    def trusted_click_selector(
        self,
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
        timeout_ms: int = 5000,
        expected_url_prefix: str = "",
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params.update(
            {
                "timeoutMs": str(max(0, int(timeout_ms))),
                "expectedUrlPrefix": str(expected_url_prefix or ""),
            }
        )
        command_timeout = max(
            self.timeout,
            (max(0, int(timeout_ms)) / 1000) + 10,
        )
        return self._run_with_params(
            "trusted_click",
            params,
            timeout=command_timeout,
        )

    def hover_selector(
        self,
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        return self._run_with_params(
            "hover",
            self._locator_params(
                selector,
                frame_id=frame_id,
                shadow_path=shadow_path,
            ),
        )

    def hover_text(self, text: str, selector: str = "", exact: bool = True) -> dict:
        return self._run_with_params(
            "hover_text",
            {"text": text, "selector": selector, "exact": self._bool_text(exact)},
        )

    def click_text(self, text: str, selector: str = "", exact: bool = True) -> dict:
        return self._run_with_params(
            "click_text",
            {"text": text, "selector": selector, "exact": self._bool_text(exact)},
        )

    def highlight_selector(
        self,
        selector: str,
        duration: int = 1600,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params["duration"] = str(max(0, int(duration)))
        return self._run_with_params("highlight", params)

    def wait_selector(
        self,
        selector: str,
        *,
        state: str = "visible",
        timeout_ms: int = 10000,
        poll_ms: int = 100,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params.update(
            {
                "state": str(state or "visible"),
                "timeoutMs": str(max(0, int(timeout_ms))),
                "pollMs": str(max(20, int(poll_ms))),
            }
        )
        command_timeout = max(self.timeout, (max(0, int(timeout_ms)) / 1000) + 1)
        return self._run_with_params(
            "wait_selector",
            params,
            timeout=command_timeout,
        )

    def scroll(
        self,
        *,
        selector: str = "",
        x: int = 0,
        y: int = 0,
        behavior: str = "auto",
        block: str = "center",
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params.update(
            {
                "x": str(int(x)),
                "y": str(int(y)),
                "behavior": str(behavior or "auto"),
                "block": str(block or "center"),
            }
        )
        return self._run_with_params("scroll", params)

    def press_key(
        self,
        key: str,
        *,
        selector: str = "",
        code: str = "",
        ctrl: bool = False,
        alt: bool = False,
        shift: bool = False,
        meta: bool = False,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params.update(
            {
                "key": str(key or ""),
                "code": str(code or ""),
                "ctrl": self._bool_text(ctrl),
                "alt": self._bool_text(alt),
                "shift": self._bool_text(shift),
                "meta": self._bool_text(meta),
            }
        )
        return self._run_with_params("press_key", params)

    def select_option(
        self,
        selector: str,
        *,
        value: str = "",
        label: str = "",
        index: int = -1,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        params = self._locator_params(
            selector,
            frame_id=frame_id,
            shadow_path=shadow_path,
        )
        params.update(
            {
                "value": str(value or ""),
                "label": str(label or ""),
                "index": str(int(index)),
            }
        )
        return self._run_with_params("select", params)

    def double_click_selector(
        self,
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        return self._run_with_params(
            "dblclick",
            self._locator_params(
                selector,
                frame_id=frame_id,
                shadow_path=shadow_path,
            ),
        )

    def context_menu_selector(
        self,
        selector: str,
        *,
        frame_id: int = 0,
        shadow_path: list[str] | None = None,
    ) -> dict:
        return self._run_with_params(
            "contextmenu",
            self._locator_params(
                selector,
                frame_id=frame_id,
                shadow_path=shadow_path,
            ),
        )

    def _run_with_params(
        self,
        action: str,
        params: dict[str, str],
        *,
        timeout: float | None = None,
    ) -> dict:
        command_timeout = float(timeout if timeout is not None else self.timeout)
        query_params = {
            "action": action,
            "timeout": str(max(1, int(command_timeout + 0.999))),
            **params,
        }
        if self.client_id:
            query_params["client_id"] = self.client_id
        query = urllib.parse.urlencode(query_params)
        payload = self._get_json(
            f"/api/run?{query}",
            timeout=command_timeout + 2,
        )
        result = payload.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"Chrome 插件桥返回结果格式异常: {payload}")
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "Chrome 插件桥命令执行失败")
        return result

    def _get_json(self, path: str, timeout: float | None = None) -> dict:
        url = self.base_url + path
        try:
            with urllib.request.urlopen(url, timeout=timeout or 3) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Chrome 插件桥 HTTP {exc.code}: {raw}") from exc
        except OSError as exc:
            raise ConnectionError(f"Chrome 插件桥服务未响应: {url}") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Chrome 插件桥返回内容不是 JSON: {raw[:200]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Chrome 插件桥返回内容不是 JSON 对象")
        if payload.get("ok") is False:
            raise RuntimeError(payload.get("error") or f"Chrome 插件桥请求失败: {payload}")
        return payload


def start_bridge_server(port: int = DEFAULT_BRIDGE_PORT) -> subprocess.Popen:
    """Start the local bridge server in a detached background process."""

    script = Path(__file__).resolve().parents[1] / "tools" / "chrome_rpa_bridge_server.py"
    log_dir = script.parents[1] / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stdout = open(log_dir / "chrome_bridge_server.out.log", "ab")
    stderr = open(log_dir / "chrome_bridge_server.err.log", "ab")
    command = [sys.executable, str(script), "--serve", "--port", str(int(port))]
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": stdout,
        "stderr": stderr,
        "cwd": str(script.parents[1]),
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    process = subprocess.Popen(command, **kwargs)
    stdout.close()
    stderr.close()
    return process


def start_bridge_server_in_process(port: int = DEFAULT_BRIDGE_PORT):
    """Start the bridge server inside the current Python process."""

    global _IN_PROCESS_SERVER
    if _IN_PROCESS_SERVER is not None:
        return _IN_PROCESS_SERVER

    script = Path(__file__).resolve().parents[1] / "tools" / "chrome_rpa_bridge_server.py"
    spec = importlib.util.spec_from_file_location("_chrome_rpa_bridge_server", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载插件桥服务脚本: {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _IN_PROCESS_SERVER = module.start_server(int(port))
    return _IN_PROCESS_SERVER


def ensure_bridge_server(port: int = DEFAULT_BRIDGE_PORT, timeout: float = 5) -> tuple[bool, list[str]]:
    details: list[str] = [f"bridge_port={int(port)}"]
    client = ChromeBridgeClient(port)
    try:
        client.status()
        details.append("bridge_state=already_running")
        return True, details
    except Exception as exc:
        details.append(f"initial_probe={exc}")

    try:
        start_bridge_server_in_process(port)
        details.append("bridge_state=in_process_starting")
    except Exception as exc:
        details.append(f"in_process_start_failed={exc}")
        process = start_bridge_server(port)
        details.append(f"bridge_pid={process.pid}")
    else:
        process = None

    deadline = time.time() + timeout
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            details.append(f"bridge_exit_code={process.returncode}")
            return False, details
        try:
            client.status()
            details.append("bridge_state=started")
            return True, details
        except Exception:
            time.sleep(0.2)
    details.append("bridge_state=not_ready")
    return False, details
