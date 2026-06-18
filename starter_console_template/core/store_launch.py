"""ZiNiao store launch module shared by UI, tasks, and exported packages."""

from __future__ import annotations

from core.app_config import active_debugging_port_update
from core.browser_session import BrowserSession
from core.devtools_http import open_launcher_page
from core.ziniao_client import ZiniaoClient, build_user_info, store_label, store_oauth


class StoreLaunchModule:
    module_id = "store_launch"

    def validate(self, config: dict, context: dict) -> list[str]:
        errors = []
        if str(context.get("browser_provider") or "") != "ziniao_api":
            errors.append("店铺启动只支持紫鸟 API，请先启动紫鸟浏览器客户端。")
        for key, label in (
            ("ziniao_api_port", "紫鸟 API 端口"),
            ("company", "公司名称"),
            ("username", "用户名"),
            ("password", "密码"),
        ):
            if not str(context.get(key) or "").strip():
                errors.append(f"缺少{label}")
        oauth = str(config.get("store_oauth") or context.get("current_store_oauth") or "").strip()
        keyword = str(config.get("store_keyword") or context.get("current_store") or "").strip()
        if not oauth and not keyword:
            errors.append("请选择目标店铺或填写店铺关键词")
        return errors

    def run(self, config: dict, context: dict, stop_event, reporter) -> dict:
        if stop_event.is_set():
            return {}
        port = int(str(context.get("ziniao_api_port") or context.get("port") or "16851"))
        client = ZiniaoClient(port, build_user_info(context), timeout=120)
        selected_oauth = str(
            config.get("store_oauth") or context.get("current_store_oauth") or ""
        ).strip()
        keyword = str(
            config.get("store_keyword") or context.get("current_store") or ""
        ).strip().lower()

        stores = client.get_browser_list()
        if selected_oauth:
            store = next((item for item in stores if store_oauth(item) == selected_oauth), None)
            if not store:
                raise RuntimeError("已选择的店铺已不在当前紫鸟账号列表中，请刷新店铺列表后重选")
        else:
            store = next((item for item in stores if keyword in store_label(item).lower()), None)
            if not store:
                raise RuntimeError(f"未找到匹配店铺: {keyword}")

        oauth = store_oauth(store)
        if not oauth:
            raise RuntimeError("目标店铺缺少 browserOauth，无法打开")
        label = store_label(store)
        reporter.log(f"打开店铺: {label}")
        result = client.open_store(oauth)
        debugging_port = str(result.get("debuggingPort") or "").strip()
        if not debugging_port:
            raise RuntimeError("紫鸟未返回 debuggingPort")

        updates = {
            "current_store": label,
            "current_store_oauth": oauth,
            "launcher_page": str(result.get("launcherPage") or "").strip(),
            "current_home_url": str(result.get("launcherPage") or "").strip(),
            "ip_detection_page": str(result.get("ipDetectionPage") or "").strip(),
        }
        updates.update(active_debugging_port_update({"browser_provider": "ziniao_api"}, debugging_port))
        launcher_page = updates["launcher_page"]
        if launcher_page and not stop_event.is_set():
            reporter.log("通过 DevTools 打开店铺平台首页")
            open_launcher_page(debugging_port, launcher_page)
            session = BrowserSession(int(debugging_port))
            state = session.state()
            updates["current_business_url"] = state.get("url") or ""
            session.disconnect()
            reporter.log(f"当前店铺 URL: {updates['current_business_url']}")
        reporter.log(f"店铺调试端口: {debugging_port}")
        return updates
