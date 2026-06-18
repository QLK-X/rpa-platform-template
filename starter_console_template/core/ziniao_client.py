"""ZiNiao HTTP API client."""

import json
import uuid
import urllib.error
import urllib.request


class ZiniaoClient:
    """Small wrapper around ZiNiao local HTTP API."""

    def __init__(self, port: int, user_info: dict, timeout: int = 120):
        self._port = int(port)
        self._user_info = user_info
        self._timeout = int(timeout)
        self._url = f"http://127.0.0.1:{self._port}"

    def send_http(self, action: str, extra: dict | None = None) -> dict | None:
        data = {"action": action, "requestId": str(uuid.uuid4())}
        data.update(self._user_info)
        if extra:
            data.update(extra)
        payload = json.dumps(data).encode("utf-8")
        request = urllib.request.Request(self._url, data=payload, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
            return json.loads(raw)
        except (OSError, urllib.error.URLError, json.JSONDecodeError):
            return None

    def get_browser_list(self) -> list[dict]:
        result = self.send_http("getBrowserList")
        if result is None:
            raise RuntimeError("紫鸟 API 无响应，请确认客户端已用 API 模式启动")
        if str(result.get("statusCode")) != "0":
            raise RuntimeError("获取店铺列表失败: " + json.dumps(result, ensure_ascii=False))
        stores = result.get("browserList") or []
        if not isinstance(stores, list):
            raise RuntimeError("店铺列表格式异常: " + json.dumps(result, ensure_ascii=False))
        return stores

    def open_store(self, store_oauth: str) -> dict:
        extra = {
            "isWaitPluginUpdate": 0,
            "isHeadless": 0,
            "isWebDriverReadOnlyMode": 0,
            "cookieTypeLoad": 0,
            "cookieTypeSave": 0,
            "runMode": "1",
            "isLoadUserPlugin": False,
            "pluginIdType": 1,
            "privacyMode": 0,
            "browserOauth": store_oauth,
        }
        result = self.send_http("startBrowser", extra)
        if result is None:
            raise RuntimeError("打开店铺失败: 紫鸟 API 无响应")
        if str(result.get("statusCode")) != "0":
            raise RuntimeError("打开店铺失败: " + json.dumps(result, ensure_ascii=False))
        return result

    def close_store(self, store_oauth: str) -> dict:
        extra = {
            "duplicate": 0,
            "browserOauth": store_oauth,
        }
        result = self.send_http("stopBrowser", extra)
        if result is None:
            raise RuntimeError("关闭店铺失败: 紫鸟 API 无响应")
        if str(result.get("statusCode")) != "0":
            raise RuntimeError("关闭店铺失败: " + json.dumps(result, ensure_ascii=False))
        return result


def build_user_info(cfg: dict) -> dict:
    return {
        "company": str(cfg.get("company") or "").strip(),
        "username": str(cfg.get("username") or "").strip(),
        "password": str(cfg.get("password") or ""),
    }


def store_label(store: dict) -> str:
    for key in ("browserName", "name", "storeName", "shopName", "title"):
        value = str(store.get(key) or "").strip()
        if value:
            return value
    return str(store.get("browserOauth") or store.get("id") or "未知店铺")


def store_oauth(store: dict) -> str:
    for key in ("browserOauth", "oauth", "storeOauth", "id"):
        value = str(store.get(key) or "").strip()
        if value:
            return value
    return ""
