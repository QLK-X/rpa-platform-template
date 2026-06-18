"""Shared JSON configuration helpers."""

import json
import os
import tempfile
from pathlib import Path

CONFIG_PATH = Path("config_data/settings.json")

DEFAULT_CONFIG = {
    "browser_provider": "chrome",
    "browser_executable": "",
    "browser_workdir": "",
    "browser_user_data_dir": ".browser-profile",
    "browser_start_url": "about:blank",
    "browser_extra_args": "",
    "ziniao_api_port": 16851,
    "company": "",
    "username": "",
    "password": "",
    "client_path": "",
    "port": 16851,
    "debugging_port": "",
    "chrome_debugging_port": "9222",
    "edge_debugging_port": "9223",
    "custom_chromium_debugging_port": "9222",
    "ziniao_debugging_port": "",
    "chrome_bridge_port": "16880",
    "launcher_page": "",
    "ip_detection_page": "",
    "current_store": "",
    "current_store_oauth": "",
    "current_site": "",
    "current_home_url": "",
    "current_business_url": "",
    "module_enabled": {},
    "module_display_names": {},
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if not CONFIG_PATH.exists():
        return cfg
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return cfg
    if isinstance(saved, dict):
        cfg.update(saved)
    return cfg


def save_config(updates: dict) -> None:
    cfg = load_config()
    cfg.update(updates)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(CONFIG_PATH.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, CONFIG_PATH)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def provider_debugging_port_key(provider: str | None) -> str:
    mapping = {
        "chrome": "chrome_debugging_port",
        "chrome_attach": "chrome_debugging_port",
        "chrome_extension_bridge": "chrome_bridge_port",
        "edge": "edge_debugging_port",
        "custom_chromium": "custom_chromium_debugging_port",
        "ziniao_api": "ziniao_debugging_port",
    }
    return mapping.get(str(provider or ""), "debugging_port")


def active_debugging_port(cfg: dict) -> str:
    provider = str(cfg.get("browser_provider") or "")
    key = provider_debugging_port_key(provider)
    return str(cfg.get(key) or cfg.get("debugging_port") or "").strip()


def active_debugging_port_update(cfg: dict, port: str) -> dict:
    provider = str(cfg.get("browser_provider") or "")
    key = provider_debugging_port_key(provider)
    clean_port = str(port or "").strip()
    return {
        "debugging_port": clean_port,
        key: clean_port,
    }
