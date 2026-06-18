"""Browser session helpers for interactive RPA development."""

import json
import urllib.request


class BrowserSession:
    """Thin wrapper around DrissionPage Chromium connection."""

    def __init__(self, port: int):
        self.port = int(port)
        self._browser = None
        self._tab = None

    def connect(self):
        from DrissionPage import Chromium, ChromiumOptions

        try:
            version = read_devtools_version(self.port)
        except Exception as exc:
            raise ConnectionError(
                f"端口 {self.port} 无响应，浏览器没有真正开启调试端口。"
                "请确认启动参数包含 --remote-debugging-port，且没有普通 Chrome 进程占用同一个用户数据目录。"
            ) from exc

        if not version.get("webSocketDebuggerUrl"):
            raise ConnectionError(f"端口 {self.port} 有响应，但不是可用的 Chrome DevTools 调试端口。")

        co = ChromiumOptions().set_address(f"127.0.0.1:{self.port}")
        co.set_timeouts(base=5, page_load=15, script=8)
        try:
            self._browser = Chromium(co)
            self._tab = self._browser.latest_tab
        except Exception as exc:
            raise ConnectionError(
                f"DrissionPage 连接端口 {self.port} 失败。DevTools 端口存在，但自动化会话创建失败: {exc}"
            ) from exc
        return self._tab

    def disconnect(self) -> None:
        """Close the local CDP WebSocket connection without closing the browser window."""
        if self._browser is not None:
            try:
                self._browser._driver.stop()
            except Exception:
                pass
            self._browser = None
            self._tab = None

    @property
    def tab(self):
        if self._tab is None:
            return self.connect()
        return self._tab

    def state(self) -> dict:
        tab = self.tab
        return {
            "port": self.port,
            "url": tab.url,
            "title": tab.title,
        }

    def scan_top_elements(self, max_top: int = 180) -> list[dict]:
        tab = self.tab
        script = r"""
const maxTop = arguments[0];
const out = [];
const selector = [
  'button',
  'a',
  'input',
  'textarea',
  'select',
  'kat-button',
  'kat-link',
  'kat-dropdown',
  'kat-input',
  'kat-textarea',
  'kat-predictive-input',
  'kat-modal',
  'kat-panel',
  'iframe',
  '[role="button"]',
  '[aria-label]',
  '[data-testid]',
  '[data-cy]',
  '[data-test-tag]'
].join(',');
for (const el of document.querySelectorAll(selector)) {
  const r = el.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0) continue;
  if (r.top > maxTop) continue;
  out.push({
    tag: el.tagName.toLowerCase(),
    text: (el.innerText || el.textContent || '').trim().slice(0, 100),
    aria: el.getAttribute('aria-label'),
    title: el.getAttribute('title'),
    id: el.id,
    className: String(el.className || '').slice(0, 120),
    testid: el.getAttribute('data-testid'),
    datacy: el.getAttribute('data-cy'),
    testtag: el.getAttribute('data-test-tag'),
    href: el.getAttribute('href'),
    x: Math.round(r.x),
    y: Math.round(r.y),
    w: Math.round(r.width),
    h: Math.round(r.height),
    html: el.outerHTML.slice(0, 500)
  });
}
return out;
"""
        return tab.run_js(script, max_top)


def read_devtools_version(port: int) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:{int(port)}/json/version", timeout=3) as response:
        raw = response.read().decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConnectionError(f"端口返回内容不是 JSON: {raw[:200]}") from exc
    if not isinstance(data, dict):
        raise ConnectionError("端口返回内容不是 DevTools version 对象")
    return data
