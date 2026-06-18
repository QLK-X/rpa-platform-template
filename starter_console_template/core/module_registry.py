"""Module registry and module.json discovery."""

import json
from dataclasses import dataclass, field
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
MODULES_DIR = APP_ROOT / "modules"


@dataclass(frozen=True)
class ConfigFieldDefinition:
    key: str
    label: str
    placeholder: str = ""
    help_text: str = ""
    options: tuple[tuple[str, str], ...] = ()
    field_type: str = ""
    default: str = ""


@dataclass
class ModuleInfo:
    id: str
    name: str
    description: str = ""
    version: str = ""
    entry: str = ""
    category: str = "business"
    risk_level: str = "none"
    risk_actions: list[str] = field(default_factory=list)
    risk_config_key: str = ""
    built_in: bool = False
    can_run_independently: bool = False
    requires_context: list[str] = field(default_factory=list)
    provides_context: list[str] = field(default_factory=list)
    requires_config: list[str] = field(default_factory=list)
    config_fields: dict[str, ConfigFieldDefinition] = field(default_factory=dict)
    path: str = ""
    enabled: bool = True
    display_name: str = ""
    load_error: str = ""

    @property
    def visible_name(self) -> str:
        return self.display_name or self.name

    def as_row(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "entry": self.entry,
            "category": self.category,
            "risk_level": self.risk_level,
            "risk_actions": self.risk_actions,
            "risk_config_key": self.risk_config_key,
            "built_in": self.built_in,
            "can_run_independently": self.can_run_independently,
            "requires_context": self.requires_context,
            "provides_context": self.provides_context,
            "requires_config": self.requires_config,
            "config_fields": self.config_fields,
            "path": self.path,
            "enabled": self.enabled,
            "display_name": self.display_name,
            "load_error": self.load_error,
        }


BROWSER_PROVIDER_OPTIONS = (
    ("chrome", "Google Chrome"),
    ("chrome_attach", "Google Chrome（已有配置文件）"),
    ("chrome_extension_bridge", "Google Chrome（插件桥接）"),
    ("edge", "Microsoft Edge"),
    ("custom_chromium", "自定义 Chromium"),
    ("ziniao_api", "紫鸟 API"),
)

FAILURE_STRATEGY_OPTIONS = (
    ("stop", "失败后停止任务"),
    ("continue", "失败后继续下一步"),
    ("manual", "失败后等待人工处理"),
)

CONFIG_FIELD_DEFINITIONS: dict[str, ConfigFieldDefinition] = {
    "browser_provider": ConfigFieldDefinition(
        key="browser_provider",
        label="浏览器类型",
        help_text="选择本步骤要启动或连接的浏览器类型。",
        options=BROWSER_PROVIDER_OPTIONS,
    ),
    "browser_executable": ConfigFieldDefinition(
        key="browser_executable",
        label="浏览器启动文件",
        placeholder="留空时自动检测，也可手动选择浏览器可执行文件",
        help_text="例如 ziniao.exe、chrome.exe 或 msedge.exe。留空时按浏览器类型自动检测。",
        field_type="select_executable",
    ),
    "store_keyword": ConfigFieldDefinition(
        key="store_keyword",
        label="店铺关键词",
        placeholder="例如：Xingzai-US",
        help_text="用于在紫鸟店铺列表中匹配并启动目标店铺浏览器。",
    ),
    "store_oauth": ConfigFieldDefinition(
        key="store_oauth",
        label="目标店铺",
        help_text="由紫鸟店铺列表选择后保存的 browserOauth，运行时优先精确匹配。",
        field_type="store_select",
    ),
    "step_name": ConfigFieldDefinition(
        key="step_name",
        label="步骤名称",
        placeholder="例如：点击顶部消息入口",
        help_text="交互采集记录中的步骤名称。",
    ),
    "intent": ConfigFieldDefinition(
        key="intent",
        label="用户意图",
        placeholder="例如：打开消息中心，确认是否有未读消息",
        help_text="描述这一步希望页面完成的动作或业务目的。",
    ),
    "expected_url_fragment": ConfigFieldDefinition(
        key="expected_url_fragment",
        label="期望 URL 片段",
        placeholder="例如：sellercentral.amazon.com/home",
        help_text="模块测试时用于判断当前页面是否到达预期地址。",
    ),
    "target_locale": ConfigFieldDefinition(
        key="target_locale",
        label="目标语言",
        help_text="切换到的目标界面语言。",
        options=(
            ("en_US", "English（en_US）"),
            ("zh_CN", "中文简体（zh_CN）"),
            ("pt_BR", "Português（pt_BR）"),
            ("de_DE", "Deutsch（de_DE）"),
            ("fr_FR", "Français（fr_FR）"),
            ("es_ES", "Español（es_ES）"),
            ("it_IT", "Italiano（it_IT）"),
            ("ja_JP", "日本語（ja_JP）"),
            ("nl_NL", "Nederlands（nl_NL）"),
            ("pl_PL", "Polski（pl_PL）"),
        ),
    ),
    "download_dir": ConfigFieldDefinition(
        key="download_dir",
        label="下载目录",
        placeholder="例如：D:\\downloads\\amazon_price_source",
        help_text="库存报告 TXT 文件保存目录。",
    ),
    "target_sites": ConfigFieldDefinition(
        key="target_sites",
        label="目标站点",
        placeholder="例如：US,CA,MX,UK,DE；留空则只下载当前站点",
        help_text="按英文站点缩写填写，多个站点用英文逗号分隔。留空时不切站点，只下载当前站点。",
    ),
}


BUILT_IN_MODULES: dict[str, ModuleInfo] = {
    "browser_launch": ModuleInfo(
        id="browser_launch",
        name="浏览器启动",
        description="启动 Chrome、Edge、自定义 Chromium 或紫鸟 API 客户端，并读取连接状态。",
        category="platform",
        built_in=True,
        can_run_independently=True,
        provides_context=["debugging_port", "browser_provider"],
        requires_config=["browser_provider"],
        config_fields={
            "browser_provider": CONFIG_FIELD_DEFINITIONS["browser_provider"],
            "browser_executable": CONFIG_FIELD_DEFINITIONS["browser_executable"],
        },
    ),
    "store_launch": ModuleInfo(
        id="store_launch",
        name="店铺启动",
        description="调用紫鸟 API 获取店铺列表并打开店铺浏览器，保存 debuggingPort。",
        category="platform",
        entry="core.store_launch.StoreLaunchModule",
        built_in=True,
        can_run_independently=True,
        requires_context=["browser_provider", "ziniao_api_port", "company", "username", "password"],
        provides_context=[
            "debugging_port",
            "launcher_page",
            "current_store",
            "current_store_oauth",
        ],
        requires_config=[],
        config_fields={
            "store_oauth": CONFIG_FIELD_DEFINITIONS["store_oauth"],
            "store_keyword": CONFIG_FIELD_DEFINITIONS["store_keyword"],
        },
    ),
    "browser_close": ModuleInfo(
        id="browser_close",
        name="浏览器关闭",
        description="关闭当前平台管理的浏览器。当前版本仅支持通过紫鸟 API 关闭当前店铺浏览器。",
        category="platform",
        built_in=True,
        can_run_independently=True,
        requires_context=["browser_provider"],
        provides_context=["debugging_port", "current_store"],
    ),
    "log_cleanup": ModuleInfo(
        id="log_cleanup",
        name="日志自动清理",
        description="检查当前任务运行目录下的 logs/ 日志文件，超过 7 个时删除更早的日志。",
        version="0.1.0",
        entry="core.log_cleanup.LogCleanupModule",
        category="platform",
        built_in=True,
        can_run_independently=True,
        provides_context=["log_cleanup_dir", "log_cleanup_total", "log_cleanup_deleted"],
    ),
}


# Backward-compatible dict for existing dashboard code and simple consumers.
MODULES = {key: module.as_row() for key, module in BUILT_IN_MODULES.items()}


def discover_modules(
    cfg: dict | None = None,
    modules_dir: str | Path | None = None,
) -> list[ModuleInfo]:
    enabled_map: dict[str, bool] = {}
    display_names: dict[str, str] = {}
    category_map: dict[str, str] = {}
    if cfg:
        raw = cfg.get("module_enabled") or {}
        if isinstance(raw, dict):
            enabled_map = {str(k): bool(v) for k, v in raw.items()}
        name_raw = cfg.get("module_display_names") or {}
        if isinstance(name_raw, dict):
            display_names = {str(k): str(v) for k, v in name_raw.items()}
        cat_raw = cfg.get("module_category_override") or {}
        if isinstance(cat_raw, dict):
            category_map = {str(k): str(v) for k, v in cat_raw.items()}

    scan_dir = Path(modules_dir).resolve() if modules_dir is not None else MODULES_DIR
    modules = [with_user_settings(module, enabled_map, display_names, category_map) for module in BUILT_IN_MODULES.values()]
    if not scan_dir.exists():
        return modules

    built_in_ids = set(BUILT_IN_MODULES)
    for manifest_path in sorted(scan_dir.glob("*/module.json")):
        if manifest_path.parent.name in built_in_ids:
            continue  # already registered as built-in, skip to avoid duplicates
        modules.append(load_module_manifest(manifest_path, enabled_map, display_names, category_map))
    return modules


def with_user_settings(
    module: ModuleInfo,
    enabled_map: dict[str, bool],
    display_names: dict[str, str],
    category_map: dict[str, str] | None = None,
) -> ModuleInfo:
    copy = ModuleInfo(**module.as_row())
    copy.enabled = enabled_map.get(copy.id, True)
    copy.display_name = display_names.get(copy.id, "")
    if category_map and copy.id in category_map:
        copy.category = category_map[copy.id]
    return copy


def load_module_manifest(
    manifest_path: Path,
    enabled_map: dict[str, bool],
    display_names: dict[str, str],
    category_map: dict[str, str] | None = None,
) -> ModuleInfo:
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("module.json must be a JSON object")

        module_id = str(raw.get("id") or manifest_path.parent.name).strip()
        name = str(raw.get("name") or module_id).strip()
        module = ModuleInfo(
            id=module_id,
            name=name,
            description=str(raw.get("description") or ""),
            version=str(raw.get("version") or ""),
            entry=str(raw.get("entry") or ""),
            category=(category_map or {}).get(module_id, str(raw.get("category") or "business")),
            risk_level=str(raw.get("risk_level") or "none"),
            risk_actions=to_string_list(raw.get("risk_actions")),
            risk_config_key=str(raw.get("risk_config_key") or ""),
            built_in=False,
            can_run_independently=bool(raw.get("can_run_independently", False)),
            requires_context=to_string_list(raw.get("requires_context")),
            provides_context=to_string_list(raw.get("provides_context")),
            requires_config=to_string_list(raw.get("requires_config")),
            config_fields=parse_config_fields(raw.get("config_fields")),
            path=str(manifest_path.parent),
            enabled=enabled_map.get(module_id, bool(raw.get("enabled", True))),
            display_name=display_names.get(module_id, ""),
        )
        return module
    except Exception as exc:
        module_id = manifest_path.parent.name
        return ModuleInfo(
            id=module_id,
            name=module_id,
            path=str(manifest_path.parent),
            enabled=False,
            load_error=str(exc),
        )


def to_string_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)] if str(value).strip() else []


def parse_config_fields(value) -> dict[str, ConfigFieldDefinition]:
    if not isinstance(value, dict):
        return {}
    fields: dict[str, ConfigFieldDefinition] = {}
    for key, raw_def in value.items():
        field_key = str(key).strip()
        if not field_key or not isinstance(raw_def, dict):
            continue
        options = parse_config_options(raw_def.get("options"))
        fields[field_key] = ConfigFieldDefinition(
            key=field_key,
            label=str(raw_def.get("label") or field_key),
            placeholder=str(raw_def.get("placeholder") or ""),
            help_text=str(raw_def.get("help_text") or raw_def.get("description") or ""),
            options=options,
            field_type=str(raw_def.get("type") or raw_def.get("widget") or "").strip(),
            default=str(raw_def.get("default") or ""),
        )
    return fields


def parse_config_options(value) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list):
        return ()
    options: list[tuple[str, str]] = []
    for item in value:
        if isinstance(item, dict):
            item_value = str(item.get("value") or "").strip()
            label = str(item.get("label") or item_value).strip()
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            item_value = str(item[0]).strip()
            label = str(item[1]).strip()
        else:
            item_value = str(item).strip()
            label = item_value
        if item_value or label:
            options.append((item_value, label or item_value))
    return tuple(options)


def config_fields_for_module(module: ModuleInfo | None) -> list[ConfigFieldDefinition]:
    if not module:
        return []
    fields = []
    for key in module.requires_config:
        if key in module.config_fields:
            fields.append(module.config_fields[key])
            continue
        fields.append(
            CONFIG_FIELD_DEFINITIONS.get(
                key,
                ConfigFieldDefinition(
                    key=key,
                    label=key,
                    placeholder=f"填写 {key}",
                    help_text="扩展模块声明的自定义参数。",
                ),
            )
        )
    known_keys = {field.key for field in fields}
    for key, definition in module.config_fields.items():
        if key not in known_keys:
            fields.append(definition)
    return fields


def option_label(options: tuple[tuple[str, str], ...], value: str) -> str:
    for item_value, label in options:
        if item_value == value:
            return label
    return value


def option_labels(options: tuple[tuple[str, str], ...], value: str) -> str:
    values = [item.strip() for item in str(value or "").split(",") if item.strip()]
    if not values:
        return ""
    label_map = {item_value: label for item_value, label in options}
    return "、".join(label_map.get(item, item) for item in values)


def failure_strategy_label(value: str) -> str:
    return option_label(FAILURE_STRATEGY_OPTIONS, value)
