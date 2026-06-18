"""Small helpers for Chromium DevTools HTTP endpoints."""

import time
import urllib.parse
import urllib.request


def wait_debug_port(debugging_port: str, timeout: int = 25) -> None:
    endpoint = f"http://127.0.0.1:{debugging_port}/json"
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(endpoint, timeout=2) as response:
                response.read()
            return
        except Exception as exc:
            last_error = exc
            time.sleep(1)
    raise RuntimeError(f"等待端口 {debugging_port} 超时: {last_error}")


def open_url_via_devtools(debugging_port: str, url: str) -> None:
    encoded = urllib.parse.quote(url, safe=":/?&=%")
    endpoint = f"http://127.0.0.1:{debugging_port}/json/new?{encoded}"
    request = urllib.request.Request(endpoint, method="PUT")
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


def open_launcher_page(debugging_port: str, launcher_page: str, timeout: int = 25) -> None:
    if not debugging_port:
        raise RuntimeError("未返回调试端口，无法自动打开平台首页")
    if not launcher_page:
        raise RuntimeError("未返回平台首页 URL，无法自动打开")
    wait_debug_port(debugging_port, timeout=timeout)
    open_url_via_devtools(debugging_port, launcher_page)
