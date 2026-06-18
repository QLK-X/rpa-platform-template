"""Browser close helpers for platform built-in modules."""

import json

from core.app_config import load_config, save_config
from core.ziniao_client import ZiniaoClient, build_user_info, store_label, store_oauth


def close_current_ziniao_store() -> list[str]:
    """Close the current ZiNiao store browser and clear store-scoped state."""
    cfg = load_config()
    if str(cfg.get("browser_provider") or "") != "ziniao_api":
        raise RuntimeError("浏览器关闭当前仅支持紫鸟 API。请先选择并启动「ZiNiao API」。")

    api_port = int(str(cfg.get("ziniao_api_port") or cfg.get("port") or "16851"))
    client = ZiniaoClient(api_port, build_user_info(cfg), timeout=120)
    label = str(cfg.get("current_store") or "").strip()
    oauth = str(cfg.get("current_store_oauth") or "").strip()

    lines = []
    if not oauth:
        oauth, label = _resolve_current_store_oauth(client, label)
        lines.append("[INFO] 未保存 browserOauth，已通过店铺列表重新匹配当前店铺")

    lines.append(f"[INFO] 关闭紫鸟店铺浏览器: {label or oauth}")
    result = client.close_store(oauth)
    lines.append("[PASS] 紫鸟 stopBrowser 已返回成功")
    lines.append("[INFO] response=" + json.dumps(result, ensure_ascii=False))

    save_config(_closed_store_updates())
    lines.append("[OK] 已清理当前店铺浏览器状态")
    return lines


def _resolve_current_store_oauth(client: ZiniaoClient, current_store: str) -> tuple[str, str]:
    keyword = current_store.strip().lower()
    if not keyword:
        raise RuntimeError("当前没有已打开店铺记录，无法确定要关闭哪个紫鸟店铺浏览器")

    stores = client.get_browser_list()
    store = next((item for item in stores if keyword in store_label(item).lower()), None)
    if not store:
        raise RuntimeError(f"未找到当前店铺对应的 browserOauth: {current_store}")
    oauth = store_oauth(store)
    if not oauth:
        raise RuntimeError(f"当前店铺缺少 browserOauth: {current_store}")
    return oauth, store_label(store)


def _closed_store_updates() -> dict:
    return {
        "debugging_port": "",
        "ziniao_debugging_port": "",
        "launcher_page": "",
        "ip_detection_page": "",
        "current_store": "",
        "current_store_oauth": "",
        "current_site": "",
        "current_home_url": "",
        "current_business_url": "",
        "current_language": "",
        "current_locale": "",
    }
