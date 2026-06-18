"""Export a saved task into a standalone runnable mini app."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.app_config import load_config
from core.module_registry import (
    ConfigFieldDefinition,
    ModuleInfo,
    config_fields_for_module,
    discover_modules,
)
from core.task_store import TaskDefinition, load_task, safe_id


DEFAULT_EXPORT_ROOT = APP_ROOT.parent / "exported_tasks"
CORE_FILES = [
    "app_config.py",
    "browser_close.py",
    "browser_provider.py",
    "browser_session.py",
    "chrome_bridge.py",
    "devtools_http.py",
    "log_cleanup.py",
    "module_executor.py",
    "module_registry.py",
    "store_launch.py",
    "task_store.py",
    "workflow_engine.py",
    "ziniao_client.py",
]
BUILT_IN_MODULE_IDS = {"browser_launch", "store_launch", "browser_close", "log_cleanup"}
FIXED_REQUIRED_EXPORT_KEYS = {
    "ziniao_api_port",
    "company",
    "username",
    "password",
    "current_store_oauth",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a task into a standalone mini app.")
    parser.add_argument("task", help="Task id, task json path, or task name.")
    parser.add_argument("--name", default="", help="Export directory name. Defaults to task id.")
    parser.add_argument("--output-root", default=str(DEFAULT_EXPORT_ROOT), help="Output root directory.")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing export directory.")
    args = parser.parse_args()

    task = resolve_task(args.task)
    export_name = safe_id(args.name or task.id or task.name) or "exported_task"
    target_dir = Path(args.output_root).resolve() / export_name
    export_task(task, target_dir, force=args.force)
    print(f"[PASS] Exported task '{task.name}' to {target_dir}")


def resolve_task(identifier: str) -> TaskDefinition:
    candidate = Path(identifier)
    if candidate.exists():
        return load_task(candidate)

    tasks_dir = APP_ROOT / "config_data" / "tasks"
    by_id = tasks_dir / f"{safe_id(identifier)}.json"
    if by_id.exists():
        return load_task(by_id)

    for path in sorted(tasks_dir.glob("*.json")):
        task = load_task(path)
        if task.id == identifier or task.name == identifier:
            return task
    raise SystemExit(f"Task not found: {identifier}")


def export_task(task: TaskDefinition, target_dir: Path, force: bool = False) -> None:
    if target_dir.exists():
        if not force:
            raise SystemExit(f"Export directory already exists: {target_dir}. Use --force to overwrite.")
        shutil.rmtree(target_dir)

    target_dir.mkdir(parents=True)
    for subdir in ("config", "core", "logs", "modules", "outputs", "page_elements", "styles"):
        (target_dir / subdir).mkdir(parents=True, exist_ok=True)

    cfg = load_config()
    module_map = {module.id: module for module in discover_modules(cfg)}
    module_ids = [step.module_id for step in task.steps if step.enabled]
    module_ids.extend(handler.module_id for handler in task.failure_handlers)
    module_ids = list(dict.fromkeys(module_ids))
    used_modules = [module_map.get(module_id) for module_id in module_ids]
    missing = [module_id for module_id, module in zip(module_ids, used_modules) if module is None]
    if missing:
        raise SystemExit("Missing modules: " + ", ".join(missing))

    copy_core_files(target_dir)
    copy_styles(target_dir)
    copy_public_page_elements(target_dir)
    copy_external_modules(target_dir, [module for module in used_modules if module and not module.built_in])
    write_json(target_dir / "config" / "task.json", build_export_task_payload(task, module_map))
    write_json(target_dir / "config" / "settings.json", build_settings(cfg, task, module_map))
    write_json(target_dir / "config" / "schema.json", build_schema(task, module_map))
    write_text(target_dir / "task_runner.py", TASK_RUNNER_TEMPLATE)
    write_text(target_dir / "app.py", APP_TEMPLATE)
    write_text(target_dir / "build.py", BUILD_TEMPLATE)
    write_text(target_dir / "一键打包.bat", BUILD_BAT_TEMPLATE)
    write_text(target_dir / "调试打包.bat", DEBUG_BUILD_BAT_TEMPLATE)
    write_text(target_dir / "README.md", build_readme(task))
    write_text(target_dir / "requirements.txt", "PySide6\nDrissionPage\nopenpyxl\nrequests\n")


def copy_core_files(target_dir: Path) -> None:
    for name in CORE_FILES:
        shutil.copy2(APP_ROOT / "core" / name, target_dir / "core" / name)
    app_config_path = target_dir / "core" / "app_config.py"
    app_config_text = app_config_path.read_text(encoding="utf-8")
    app_config_text = app_config_text.replace(
        'CONFIG_PATH = Path("config_data/settings.json")',
        'CONFIG_PATH = Path("config/settings.json")',
    )
    app_config_path.write_text(app_config_text, encoding="utf-8")
    write_text(target_dir / "core" / "__init__.py", "")


def copy_styles(target_dir: Path) -> None:
    src = APP_ROOT / "styles" / "exported_task.qss"
    if src.exists():
        shutil.copy2(src, target_dir / "styles" / "exported_task.qss")


def copy_public_page_elements(target_dir: Path) -> None:
    src = APP_ROOT / "page_elements"
    dst = target_dir / "page_elements"
    if src.exists():
        shutil.copytree(src, dst, dirs_exist_ok=True, ignore=ignore_generated)
    if not (dst / "__init__.py").exists():
        write_text(dst / "__init__.py", "")


def copy_external_modules(target_dir: Path, modules: list[ModuleInfo]) -> None:
    for module in modules:
        if not module.path:
            continue
        src = Path(module.path)
        if src.exists():
            shutil.copytree(
                src,
                target_dir / "modules" / module.id,
                dirs_exist_ok=True,
                ignore=ignore_generated,
            )
    write_text(target_dir / "modules" / "__init__.py", "")


def ignore_generated(_dir: str, names: list[str]) -> set[str]:
    ignored = {"__pycache__", ".pytest_cache", "outputs"}
    ignored.update(name for name in names if name.endswith((".pyc", ".pyo")))
    return ignored


def build_export_task_payload(task: TaskDefinition, module_map: dict[str, ModuleInfo]) -> dict:
    payload = task.as_dict()
    for step in payload.get("steps") or []:
        module = module_map.get(str(step.get("module_id") or ""))
        if not module:
            continue
        fields = {field.key: field for field in config_fields_for_module(module)}
        config = step.get("config") or {}
        for key, value in list(config.items()):
            field = fields.get(key)
            if field and field.field_type == "select_executable":
                config.pop(key, None)
            elif field and field.field_type in {"save_file", "select_directory"}:
                config[key] = portable_path_value(value)
    return payload


def portable_path_value(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return "" if Path(text).is_absolute() else text


ZINIAO_CONTEXT_KEYS = {
    "browser_provider",
    "ziniao_api_port",
    "company",
    "username",
    "password",
    "debugging_port",
}


def task_needs_ziniao(task: TaskDefinition, module_map: dict[str, ModuleInfo]) -> bool:
    module_ids = [step.module_id for step in task.steps if step.enabled]
    module_ids.extend(handler.module_id for handler in task.failure_handlers)
    for module_id in module_ids:
        module = module_map.get(module_id)
        if not module:
            continue
        if module.id in {"store_launch", "browser_launch", "browser_close"}:
            return True
        context_keys = set(module.requires_context) | set(module.provides_context)
        if context_keys & ZINIAO_CONTEXT_KEYS:
            return True
    return False


def build_settings(cfg: dict, task: TaskDefinition, module_map: dict[str, ModuleInfo]) -> dict:
    settings: dict = {}
    if task_needs_ziniao(task, module_map):
        settings.update(
            {
                "browser_provider": "ziniao_api",
                "ziniao_api_port": str(cfg.get("ziniao_api_port") or cfg.get("port") or "16851"),
                "company": str(cfg.get("company") or ""),
                "username": str(cfg.get("username") or ""),
                "password": str(cfg.get("password") or ""),
                "browser_executable": "",
                "client_path": "",
                "browser_workdir": "",
                "current_store": "",
                "current_store_oauth": "",
                "debugging_port": "",
                "ziniao_debugging_port": "",
                "launcher_page": "",
                "ip_detection_page": "",
                "current_site": "",
                "current_home_url": "",
                "current_business_url": "",
            }
        )
    for step in task.steps:
        if not step.enabled:
            continue
        module = module_map.get(step.module_id)
        if not module:
            continue
        for field in export_config_fields(module, step.config):
            if field.key == "browser_executable":
                settings["browser_executable"] = ""
                settings["client_path"] = ""
                settings["browser_workdir"] = ""
                continue
            if field.key in step.config:
                value = step.config.get(field.key, "")
                settings[field.key] = (
                    portable_path_value(value)
                    if field.field_type in {"save_file", "select_directory"}
                    else value
                )
            elif field.key not in settings:
                settings[field.key] = field.default
    for row in build_required_review_rows(task, module_map):
        if not row.get("_default_overridden"):
            continue
        key = row["key"]
        value = row.get("default", "")
        if key == "browser_executable":
            settings["browser_executable"] = ""
            settings["client_path"] = ""
            settings["browser_workdir"] = ""
            continue
        settings[key] = (
            portable_path_value(value)
            if row.get("widget") in {"save_file", "select_directory"}
            else value
        )
    return settings


def infer_required(field: ConfigFieldDefinition, module: ModuleInfo) -> bool:
    if field.key not in module.requires_config:
        return False
    if str(field.default or "").strip():
        return False
    if str(field.placeholder or "").strip().startswith("留空"):
        return False
    return True


def build_schema(task: TaskDefinition, module_map: dict[str, ModuleInfo]) -> list[dict]:
    return [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in build_required_review_rows(task, module_map)
    ]


def build_required_review_rows(
    task: TaskDefinition, module_map: dict[str, ModuleInfo]
) -> list[dict]:
    rows = []
    if task_needs_ziniao(task, module_map):
        rows.extend(
            [
                field_row(
                    "ziniao_api_port",
                    "紫鸟 API 端口",
                    "例如：16851",
                    required=True,
                    source="紫鸟登录",
                ),
                field_row(
                    "company",
                    "公司名称",
                    "紫鸟企业登录公司名称",
                    required=True,
                    source="紫鸟登录",
                ),
                field_row(
                    "username",
                    "用户名",
                    "紫鸟用户名",
                    required=True,
                    source="紫鸟登录",
                ),
                field_row(
                    "password",
                    "密码",
                    "紫鸟密码",
                    widget="password",
                    required=True,
                    source="紫鸟登录",
                ),
                field_row(
                    "browser_executable",
                    "浏览器启动文件",
                    "留空时自动检测，也可手动选择浏览器可执行文件",
                    widget="select_executable",
                    required=False,
                    source="浏览器启动",
                ),
            ]
        )
    has_store_launch = any(
        step.enabled and step.module_id == "store_launch" for step in task.steps
    )
    if has_store_launch:
        rows.append(
            field_row(
                "current_store_oauth",
                "目标店铺",
                "填写登录信息后点击“刷新店铺列表”",
                widget="store_select",
                required=True,
                source="紫鸟登录",
            )
        )
    seen = {row["key"] for row in rows}
    for step in task.steps:
        if not step.enabled:
            continue
        module = module_map.get(step.module_id)
        if not module:
            continue
        for field in export_config_fields(module, step.config):
            if has_store_launch and module.id == "store_launch" and field.key in {
                "store_oauth",
                "store_keyword",
            }:
                continue
            if field.key in seen:
                continue
            rows.append(
                {
                    "key": field.key,
                    "label": field.label,
                    "placeholder": field.placeholder,
                    "help_text": field.help_text,
                    "options": [{"value": value, "label": label} for value, label in field.options],
                    "widget": export_widget_type(field),
                    "default": field.default,
                    "required": infer_required(field, module),
                    "_source": module.visible_name,
                }
            )
            seen.add(field.key)
    overrides = task.export_field_overrides or {}
    for row in rows:
        key = row["key"]
        inferred_required = bool(row["required"])
        row["_inferred_required"] = inferred_required
        row["_fixed_required"] = key in FIXED_REQUIRED_EXPORT_KEYS
        row["_base_default"] = str(row.get("default") or "")
        row["_base_placeholder"] = str(row.get("placeholder") or "")
        row["_base_help_text"] = str(row.get("help_text") or "")
        row["_default_editable"] = row.get("widget") not in {"password", "select_executable"}
        row["_default_overridden"] = False
        override = overrides.get(key) if isinstance(overrides.get(key), dict) else {}
        if row["_fixed_required"]:
            row["required"] = True
        elif isinstance(override.get("required"), bool):
            row["required"] = override["required"]
        for attr in ("default", "placeholder", "help_text"):
            if attr == "default" and not row["_default_editable"]:
                continue
            if attr in override:
                row[attr] = str(override.get(attr) or "")
                if attr == "default":
                    row["_default_overridden"] = True
    return rows


def export_config_fields(module: ModuleInfo, step_config: dict) -> list:
    required_keys = set(module.requires_config)
    configured_keys = set((step_config or {}).keys())
    return [
        field
        for field in config_fields_for_module(module)
        if field.key in required_keys or field.key in configured_keys
    ]


def export_widget_type(field) -> str:
    if field.field_type in {"multi_select", "save_file", "select_directory", "select_executable"}:
        return field.field_type
    if field.options:
        return "combo"
    return "line"


def field_row(
    key: str,
    label: str,
    placeholder: str = "",
    widget: str = "line",
    required: bool = False,
    source: str = "",
) -> dict:
    return {
        "key": key,
        "label": label,
        "placeholder": placeholder,
        "help_text": "",
        "options": [],
        "widget": widget,
        "default": "",
        "required": required,
        "_source": source,
    }


def write_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_readme(task: TaskDefinition) -> str:
    return f"""# {task.name}

这是从平台任务导出的独立运行包。

## 运行方式

```powershell
python app.py
```

## 一键打包 EXE

双击 `一键打包.bat`，或执行：

```powershell
python build.py
```

脚本会安装缺少的构建依赖并生成目录版 EXE。打包结果位于 `dist/<任务名称>/`。
打包完成后会自动运行一次自检（在打包环境中真实加载全部模块），自检不通过则打包按失败处理，坏包不会产出。

## 打包后无法运行怎么排查

1. 查看 EXE 同目录的 `crash.log`：程序崩溃时会把完整错误堆栈写入该文件。
2. 双击 `调试打包.bat` 打一个调试版（带黑色控制台窗口的 `_debug` EXE），运行它可实时看到全部日志和报错。
3. `dist/<任务名称>/build_info.json` 记录了打包时的 Python 和依赖版本，用于排查"换电脑打包结果不一致"。

注意：`dist` 目录中的 `modules/`、`page_elements/` 只保留数据文件（如 `module.json`），
业务代码已冻结进 EXE 内部；修改代码后必须重新打包才会生效。

## 目录

- `config/settings.json`：独立配置。
- `config/task.json`：固化任务流程。
- `logs/`：运行日志。
- `outputs/`：建议业务输出目录。
- `modules/`：任务所需业务模块。

## 上下文变量

任务运行时，模块 `run()` 返回的 dict 会合并进 runtime context。后续步骤配置可以使用 `${{key}}` 引用前一步输出，例如 `${{price_source_downloaded_file}}`。
"""


TASK_RUNNER_TEMPLATE = r'''"""Standalone exported task runner."""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

APP_ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
MODULES_DIR = APP_ROOT / "modules"
os.chdir(APP_ROOT)
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.app_config import load_config
from core.module_executor import ExecutionOptions, ModuleExecutor
from core.module_registry import config_fields_for_module, discover_modules
from core.task_store import TaskDefinition, load_failure_handler, load_step
from core.workflow_engine import WorkflowEngine, WorkflowRunOptions


class ExportedTaskRunner:
    def __init__(self, emit=print):
        self.emit = emit
        self.stop_event = threading.Event()
        self.allow_risky_action = False
        self.risk_confirmation = ""
        self.task = read_json(APP_ROOT / "config" / "task.json")
        self.settings = load_config()
        self.context = dict(self.settings)
        self.context["runtime_root"] = str(APP_ROOT)
        discovered_modules = discover_modules(self.settings, modules_dir=MODULES_DIR)
        self.module_list = tuple(discovered_modules)
        self.modules = {module.id: module for module in self.module_list}
        self.executor = ModuleExecutor(
            modules=list(self.module_list),
            runtime_root=APP_ROOT,
        )
        self.task_definition = TaskDefinition(
            id=str(self.task.get("id") or "exported_task"),
            name=str(self.task.get("name") or self.task.get("id") or "Exported task"),
            description=str(self.task.get("description") or ""),
            enabled=bool(self.task.get("enabled", True)),
            steps=[
                load_step(item)
                for item in self.task.get("steps") or []
                if isinstance(item, dict)
            ],
            failure_handlers=[
                load_failure_handler(item)
                for item in self.task.get("failure_handlers") or []
                if isinstance(item, dict)
            ],
        )
        self._engine = None
        self._preflight_passed = False
        self.failure_handlers = list(self.task.get("failure_handlers") or [])
        self.log_path = APP_ROOT / "logs" / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + self.task["id"] + ".log")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def stop(self) -> None:
        self.stop_event.set()
        if self._engine:
            self._engine.request_stop()

    def pending_risk_actions(self) -> list[str]:
        actions = []
        for step in self.task.get("steps") or []:
            if not step.get("enabled", True):
                continue
            module = self.modules.get(str(step.get("module_id") or ""))
            if not module or module.risk_level != "high":
                continue
            config = self.step_config(module.id, step.get("config") or {})
            if module.risk_config_key and not as_bool(config.get(module.risk_config_key)):
                continue
            labels = module.risk_actions or [step.get("display_name") or module.visible_name]
            for label in labels:
                if label and label not in actions:
                    actions.append(label)
        return actions

    def authorize_risky_actions(self, confirmation: str) -> None:
        self.allow_risky_action = True
        self.risk_confirmation = str(confirmation or "").strip()

    def log(self, message: str) -> None:
        self.emit(message)
        with self.log_path.open("a", encoding="utf-8") as file:
            file.write(message + "\n")

    def preflight_modules(self, write_result: bool = True) -> dict:
        required_ids = []
        for step in self.task.get("steps") or []:
            if step.get("enabled", True):
                module_id = str(step.get("module_id") or "").strip()
                if module_id:
                    required_ids.append(module_id)
        for handler in self.failure_handlers:
            module_id = str(handler.get("module_id") or "").strip()
            if module_id:
                required_ids.append(module_id)
        required_ids = list(dict.fromkeys(required_ids))

        discovered_ids = sorted(self.modules)
        missing_ids = [module_id for module_id in required_ids if module_id not in self.modules]
        unavailable = {}
        entry_errors = {}
        for module_id in required_ids:
            module = self.modules.get(module_id)
            if not module:
                continue
            if module.load_error or not module.enabled:
                unavailable[module_id] = module.load_error or "模块未启用"
                continue
            if not module.entry:
                if not module.built_in:
                    unavailable[module_id] = "模块缺少 entry"
                continue
            preflight_context = dict(self.context)
            for key in module.requires_context:
                if not preflight_context.get(key):
                    preflight_context[key] = "__module_preflight__"
            execution = self.executor.execute(
                module_id=module_id,
                config={},
                context=preflight_context,
                execution=ExecutionOptions(
                    source="exported_preflight",
                    validate_only=True,
                    skip_validate=True,
                ),
            )
            if not execution.ok:
                error = execution.error or {}
                entry_errors[module_id] = (
                    f"{error.get('type') or 'ModuleUnavailableError'}: "
                    f"{error.get('message') or execution.status}"
                )

        result = {
            "ok": not missing_ids and not unavailable and not entry_errors,
            "runtime_root": str(APP_ROOT),
            "modules_dir": str(MODULES_DIR),
            "required_ids": required_ids,
            "missing_ids": missing_ids,
            "unavailable": unavailable,
            "entry_errors": entry_errors,
            "discovered_ids": discovered_ids,
        }
        if write_result:
            write_json(APP_ROOT / "logs" / "module_preflight.json", result)
        return result

    def require_module_preflight(self) -> None:
        if self._preflight_passed:
            return
        result = self.preflight_modules()
        if result["ok"]:
            self._preflight_passed = True
            self.log(
                f"[PASS] 模块预检通过，共发现 {len(result['discovered_ids'])} 个模块"
            )
            return
        lines = [
            "任务模块预检失败",
            f"扫描目录: {result['modules_dir']}",
            "缺失模块 ID: " + (", ".join(result["missing_ids"]) or "无"),
            "已发现模块 ID: " + (", ".join(result["discovered_ids"]) or "无"),
        ]
        if result["unavailable"]:
            lines.append(
                "不可用模块: "
                + json.dumps(result["unavailable"], ensure_ascii=False)
            )
        if result["entry_errors"]:
            lines.append(
                "入口加载错误: "
                + json.dumps(result["entry_errors"], ensure_ascii=False)
            )
        for line in lines:
            self.log(f"[FAIL] {line}")
        raise RuntimeError("\n".join(lines))

    def run(self) -> dict:
        self.require_module_preflight()
        self._engine = WorkflowEngine(
            self.task_definition,
            runtime_root=APP_ROOT,
            stop_event=self.stop_event,
            log=self.log,
            options=WorkflowRunOptions(
                source="exported_task",
                allow_risky_action=self.allow_risky_action,
                risk_confirmation=self.risk_confirmation,
            ),
            modules=self.module_list,
            config_resolver=self._prepare_step_config,
        )
        try:
            self._engine.run()
            self.context = self._engine.context
            write_json(APP_ROOT / "logs" / "last_context.json", self.context)
            return self.context
        except Exception as exc:
            self.log(f"[FAIL] 任务失败: {exc}")
            self.log(traceback.format_exc())
            self.context = self._engine.context
            write_json(APP_ROOT / "logs" / "last_context.json", self.context)
            raise
        finally:
            self._engine = None

    def step_config(self, module_id: str, raw_config: dict) -> dict:
        return self._prepare_step_config(module_id, raw_config, self.context)

    def _prepare_step_config(
        self,
        module_id: str,
        raw_config: dict,
        context: dict,
    ) -> dict:
        merged = dict(raw_config)
        module = self.modules.get(module_id)
        if module:
            for field in config_fields_for_module(module):
                raw_value = raw_config.get(field.key)
                if isinstance(raw_value, str) and raw_value.strip().startswith("${"):
                    continue
                if field.key in context:
                    merged[field.key] = context.get(field.key, "")
        for key, value in list(merged.items()):
            if value == "" and key in context:
                merged[key] = context.get(key, "")
        return WorkflowEngine.resolve_config_refs(merged, context)


def as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
'''


APP_TEMPLATE = r'''"""Standalone task UI."""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

_RUNTIME_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)


def _write_crash_log(exc_type, exc_value, exc_tb) -> None:
    try:
        with (_RUNTIME_DIR / "crash.log").open("a", encoding="utf-8") as file:
            file.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=file)
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


sys.excepthook = _write_crash_log
threading.excepthook = lambda args: _write_crash_log(
    args.exc_type, args.exc_value, args.exc_traceback
)

if len(sys.argv) >= 3 and sys.argv[1] == "--run-worker":
    # 子进程 worker 模式：不启动 GUI，直接执行冻结在 EXE 内的 worker 模块。
    import runpy

    os.chdir(_RUNTIME_DIR)
    if str(_RUNTIME_DIR) not in sys.path:
        sys.path.insert(0, str(_RUNTIME_DIR))
    _worker_module = sys.argv[2]
    sys.argv = [sys.argv[0]] + sys.argv[3:]
    runpy.run_module(_worker_module, run_name="__main__")
    sys.exit(0)

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from task_runner import APP_ROOT, ExportedTaskRunner, read_json, write_json
from core.browser_provider import get_provider
from core.ziniao_client import ZiniaoClient, build_user_info, store_label, store_oauth

os.chdir(APP_ROOT)

STYLE_PATH = APP_ROOT / "styles" / "exported_task.qss"
BROWSER_FIELD_KEYS = {
    "ziniao_api_port",
    "company",
    "username",
    "password",
    "browser_executable",
    "current_store_oauth",
}
OUTPUT_FIELD_WIDGETS = {"save_file", "select_directory"}


def set_class(widget: QWidget, name: str) -> QWidget:
    widget.setProperty("class", name)
    return widget


def apply_app_style(app: QApplication) -> None:
    families = set(QFontDatabase.families())
    family = next(
        (name for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans SC") if name in families),
        QFontDatabase.systemFont(QFontDatabase.GeneralFont).family(),
    )
    app.setFont(QFont(family, 10))
    try:
        app.setStyleSheet(STYLE_PATH.read_text(encoding="utf-8"))
    except OSError:
        # 样式文件缺失时退回 Qt 原生样式，不影响任务运行。
        pass


class UiSignals(QObject):
    log = Signal(str)
    finished = Signal(bool, str)


def split_multi_value(value: str) -> set[str]:
    return {item.strip() for item in str(value or "").split(",") if item.strip()}


class MultiSelectWidget(QWidget):
    def __init__(self, options: list[dict], current_value: str, parent=None):
        super().__init__(parent)
        selected = split_multi_value(current_value)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索选项")
        self.search.textChanged.connect(self.apply_filter)
        top.addWidget(self.search)

        self.btn_select_all = QPushButton("全选")
        self.btn_select_all.clicked.connect(lambda: self.set_all(Qt.Checked))
        top.addWidget(self.btn_select_all)

        self.btn_clear = QPushButton("清空")
        self.btn_clear.clicked.connect(lambda: self.set_all(Qt.Unchecked))
        top.addWidget(self.btn_clear)
        layout.addLayout(top)

        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(120)
        self.list_widget.setMaximumHeight(180)
        for option in options:
            value = str(option.get("value") or "")
            item = QListWidgetItem(str(option.get("label") or value))
            item.setData(Qt.UserRole, value)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if value in selected else Qt.Unchecked)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)

    def value(self) -> str:
        values = []
        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            if item.checkState() == Qt.Checked:
                values.append(str(item.data(Qt.UserRole) or ""))
        return ",".join(value for value in values if value)

    def set_all(self, state: Qt.CheckState) -> None:
        for row in range(self.list_widget.count()):
            self.list_widget.item(row).setCheckState(state)

    def apply_filter(self, text: str) -> None:
        keyword = text.strip().lower()
        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            value = str(item.data(Qt.UserRole) or "")
            haystack = f"{item.text()} {value}".lower()
            item.setHidden(bool(keyword) and keyword not in haystack)


class SaveFilePathWidget(QWidget):
    def __init__(self, current_value: str, placeholder: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.edit = QLineEdit(current_value)
        self.edit.setPlaceholderText(placeholder)
        layout.addWidget(self.edit, 1)

        self.browse = QPushButton("选择...")
        self.browse.clicked.connect(self.select_file)
        layout.addWidget(self.browse)

    def value(self) -> str:
        return self.edit.text().strip()

    def select_file(self) -> None:
        initial = self.value() or str(APP_ROOT / "outputs" / "提交记录.xlsx")
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "选择提交记录 Excel 文件",
            initial,
            "Excel 工作簿 (*.xlsx)",
        )
        if selected:
            path = Path(selected)
            if path.suffix.lower() != ".xlsx":
                path = path.with_suffix(".xlsx")
            self.edit.setText(str(path))


class DirectoryPathWidget(QWidget):
    def __init__(self, current_value: str, placeholder: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.edit = QLineEdit(current_value)
        self.edit.setPlaceholderText(placeholder)
        layout.addWidget(self.edit, 1)

        self.browse = QPushButton("选择目录...")
        self.browse.clicked.connect(self.select_directory)
        layout.addWidget(self.browse)

    def value(self) -> str:
        return self.edit.text().strip()

    def select_directory(self) -> None:
        initial = self.value() or str(APP_ROOT / "outputs")
        selected = QFileDialog.getExistingDirectory(self, "选择输出目录", initial)
        if selected:
            self.edit.setText(selected)


class ExecutablePathWidget(QWidget):
    def __init__(self, current_value: str, placeholder: str, detect_callback, parent=None):
        super().__init__(parent)
        self.detect_callback = detect_callback

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.edit = QLineEdit(current_value)
        self.edit.setPlaceholderText(placeholder)
        layout.addWidget(self.edit, 1)

        self.browse = QPushButton("选择...")
        self.browse.clicked.connect(self.select_file)
        layout.addWidget(self.browse)

        self.detect = QPushButton("自动检测")
        self.detect.clicked.connect(self.detect_executable)
        layout.addWidget(self.detect)

    def value(self) -> str:
        return self.edit.text().strip()

    def set_value(self, value: str) -> None:
        self.edit.setText(str(value or ""))

    def select_file(self) -> None:
        current = self.value()
        initial = str(Path(current).parent) if current else str(APP_ROOT)
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "选择浏览器启动文件",
            initial,
            "可执行文件 (*.exe);;所有文件 (*)",
        )
        if selected:
            self.set_value(selected)

    def detect_executable(self) -> None:
        executable = self.detect_callback()
        if executable:
            self.set_value(executable)


class StoreSelectWidget(QWidget):
    def __init__(self, current_oauth: str, current_label: str, refresh_callback, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        if current_oauth:
            self.combo.addItem(current_label or "上次选择的店铺", current_oauth)
        else:
            self.combo.addItem("请填写登录信息后刷新店铺列表", "")
        layout.addWidget(self.combo, 1)

        self.refresh = QPushButton("刷新店铺列表")
        self.refresh.clicked.connect(refresh_callback)
        layout.addWidget(self.refresh)

    def value(self) -> str:
        return str(self.combo.currentData() or "")

    def label(self) -> str:
        return self.combo.currentText().strip() if self.value() else ""

    def set_stores(self, stores: list[dict], selected_oauth: str = "") -> None:
        self.combo.clear()
        for store in stores:
            oauth = store_oauth(store)
            if oauth:
                self.combo.addItem(store_label(store), oauth)
        if not self.combo.count():
            self.combo.addItem("当前账号没有可用店铺", "")
            return
        index = self.combo.findData(selected_oauth)
        self.combo.setCurrentIndex(index if index >= 0 else 0)


class TaskApp(QWidget):
    def __init__(self):
        super().__init__()
        self.settings_path = APP_ROOT / "config" / "settings.json"
        self.schema_path = APP_ROOT / "config" / "schema.json"
        self.task_path = APP_ROOT / "config" / "task.json"
        self.settings = read_json(self.settings_path)
        self.schema = read_json(self.schema_path)
        self.task = read_json(self.task_path)
        self.task_name = str(self.task.get("name") or "独立任务运行器")
        self.setWindowTitle(self.task_name)
        self.inputs = {}
        self.runner = None
        self.signals = UiSignals()
        self.signals.log.connect(self.append_log)
        self.signals.finished.connect(self.on_finished)
        self.build_ui()

    def build_ui(self):
        self.setObjectName("AppShell")
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self._build_top_bar())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("BodyCanvas")
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(24, 20, 24, 24)
        body_layout.setSpacing(16)
        body_layout.addWidget(self._build_config_column(), 5)
        body_layout.addWidget(self._build_runtime_column(), 4)
        scroll.setWidget(body)
        shell.addWidget(scroll, 1)

        self.setMinimumSize(960, 660)
        self.resize(1180, 800)

    def _build_top_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 14, 24, 14)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel(self.task_name)
        title.setObjectName("AppTitle")
        subtitle = QLabel("独立任务程序 · 配置、运行与日志")
        subtitle.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        row.addLayout(titles)
        row.addStretch()

        self.status_badge = set_class(QLabel("准备就绪"), "Badge")
        self.status_badge.setProperty("status", "ready")
        row.addWidget(self.status_badge)
        return bar

    def set_status(self, text: str, status: str) -> None:
        self.status_badge.setText(text)
        self.status_badge.setProperty("status", status)
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

    def _panel(self, title: str):
        frame = set_class(QFrame(), "Panel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(set_class(QLabel(title), "SectionTitle"))
        return frame, layout

    def _build_config_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        browser_rows, param_rows, output_rows = [], [], []
        for field in self.schema:
            widget = self._create_field_widget(field)
            self.inputs[field["key"]] = widget
            if field["key"] in BROWSER_FIELD_KEYS:
                browser_rows.append((field, widget))
            elif field.get("widget") in OUTPUT_FIELD_WIDGETS:
                output_rows.append((field, widget))
            else:
                param_rows.append((field, widget))

        for title, rows in (
            ("浏览器与店铺", browser_rows),
            ("任务参数", param_rows),
            ("输出设置", output_rows),
        ):
            if not rows:
                continue
            panel, panel_layout = self._panel(title)
            form = QFormLayout()
            form.setHorizontalSpacing(14)
            form.setVerticalSpacing(10)
            form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            for field, widget in rows:
                label_text = field["label"]
                if field.get("required"):
                    label_text = '<span style="color:#E24B4A">*</span> ' + label_text
                form.addRow(set_class(QLabel(label_text), "FieldLabel"), widget)
            panel_layout.addLayout(form)
            layout.addWidget(panel)
        layout.addStretch()
        return column

    def _create_field_widget(self, field: dict) -> QWidget:
        key = field["key"]
        current_value = str(self.settings.get(key, field.get("default") or ""))
        if field.get("widget") == "multi_select":
            widget = MultiSelectWidget(field.get("options") or [], current_value)
        elif field.get("widget") == "save_file":
            widget = SaveFilePathWidget(current_value, field.get("placeholder") or "")
        elif field.get("widget") == "select_directory":
            widget = DirectoryPathWidget(current_value, field.get("placeholder") or "")
        elif field.get("widget") == "select_executable":
            widget = ExecutablePathWidget(
                current_value,
                field.get("placeholder") or "",
                self.detect_browser_executable,
            )
        elif field.get("widget") == "store_select":
            widget = StoreSelectWidget(
                current_value,
                str(self.settings.get("current_store") or ""),
                self.refresh_store_list,
            )
        elif field.get("options"):
            widget = QComboBox()
            for option in field["options"]:
                widget.addItem(option["label"], option["value"])
            index = widget.findData(current_value)
            widget.setCurrentIndex(index if index >= 0 else 0)
        else:
            widget = QLineEdit(current_value)
            widget.setPlaceholderText(field.get("placeholder") or "")
            if field.get("widget") == "password":
                widget.setEchoMode(QLineEdit.Password)
        if field.get("help_text"):
            widget.setToolTip(field["help_text"])
        return widget

    def _build_runtime_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self._build_actions_panel())
        layout.addWidget(self._build_log_panel(), 1)
        return column

    def _build_actions_panel(self) -> QWidget:
        panel, layout = self._panel("任务操作")
        self.btn_start = set_class(QPushButton("启动任务"), "Primary")
        self.btn_start.clicked.connect(self.start_task)
        self.btn_stop = set_class(QPushButton("停止任务"), "Danger")
        self.btn_stop.clicked.connect(self.stop_task)
        self.btn_stop.setEnabled(False)

        first = QHBoxLayout()
        first.addWidget(self.btn_start, 2)
        first.addWidget(self.btn_stop, 1)
        layout.addLayout(first)

        self.btn_save = QPushButton("保存配置")
        self.btn_save.clicked.connect(self.save_settings)
        layout.addWidget(self.btn_save)
        return panel

    def _build_log_panel(self) -> QWidget:
        panel, layout = self._panel("运行日志")
        toolbar = QHBoxLayout()
        toolbar.addWidget(set_class(QLabel("实时输出"), "Muted"))
        toolbar.addStretch()
        clear = set_class(QPushButton("清空"), "Quiet")
        clear.clicked.connect(lambda: self.log.clear())
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)

        self.log = QPlainTextEdit()
        self.log.setObjectName("RunLog")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(260)
        layout.addWidget(self.log, 1)
        return panel

    def read_form(self):
        data = dict(self.settings)
        for key, widget in self.inputs.items():
            if isinstance(widget, MultiSelectWidget):
                data[key] = widget.value()
            elif isinstance(widget, (SaveFilePathWidget, DirectoryPathWidget, ExecutablePathWidget)):
                data[key] = widget.value()
            elif isinstance(widget, StoreSelectWidget):
                data[key] = widget.value()
                data["current_store"] = widget.label()
            elif isinstance(widget, QComboBox):
                data[key] = str(widget.currentData() or "")
            else:
                data[key] = widget.text().strip()
        return data

    def detect_browser_executable(self) -> str:
        cfg = self.read_form()
        provider_key = str(cfg.get("browser_provider") or "ziniao_api")
        try:
            provider = get_provider(provider_key)
            if hasattr(provider, "resolve_executable"):
                executable, details = provider.resolve_executable(cfg)
            else:
                executable, details = provider.detect_executable()
            for detail in details:
                self.append_log(f"[INFO] {detail}")
            if not executable:
                self.append_log("[FAIL] 未检测到浏览器启动文件，请点击“选择...”手动指定。")
                return ""
            workdir = str(Path(executable).parent)
            self.settings.update(
                {
                    "browser_executable": executable,
                    "client_path": executable,
                    "browser_workdir": workdir,
                }
            )
            write_json(self.settings_path, self.settings)
            self.append_log(f"[PASS] 已检测到浏览器启动文件: {executable}")
            return executable
        except Exception as exc:
            self.append_log(f"[FAIL] 自动检测浏览器启动文件失败: {exc}")
            return ""

    def refresh_store_list(self):
        widget = self.inputs.get("current_store_oauth")
        if not isinstance(widget, StoreSelectWidget):
            return
        cfg = self.read_form()
        missing = [
            label for key, label in (
                ("ziniao_api_port", "紫鸟 API 端口"),
                ("company", "公司名称"),
                ("username", "用户名"),
                ("password", "密码"),
            )
            if not str(cfg.get(key) or "").strip()
        ]
        if missing:
            self.append_log("[FAIL] 请先填写: " + "、".join(missing))
            return
        widget.refresh.setEnabled(False)
        try:
            provider = get_provider("ziniao_api")
            client = ZiniaoClient(
                int(str(cfg.get("ziniao_api_port") or "16851")),
                build_user_info(cfg),
                timeout=2,
            )
            if client.send_http("updateCore") is None:
                self.append_log("[INFO] 紫鸟 API 未启动，正在自动检测并启动客户端...")
                executable = self.detect_browser_executable()
                if not executable:
                    raise RuntimeError("未检测到紫鸟客户端，请点击“选择...”手动指定紫鸟启动文件")

                cfg["browser_executable"] = executable
                cfg["client_path"] = executable
                cfg["browser_workdir"] = str(Path(executable).parent)

                result = provider.launch(cfg)
                for detail in result.details or []:
                    if detail.startswith(("api_port=", "process_state=", "api_probe_after=")):
                        self.append_log(f"[INFO] {detail}")
                if not result.ok:
                    raise RuntimeError(result.message)
                self.append_log("[PASS] 紫鸟 API 已就绪")

            client = ZiniaoClient(
                int(str(cfg.get("ziniao_api_port") or "16851")),
                build_user_info(cfg),
                timeout=30,
            )
            stores = client.get_browser_list()
            widget.set_stores(stores, str(cfg.get("current_store_oauth") or ""))
            self.append_log(f"[PASS] 已获取 {len(stores)} 个可用店铺")
        except Exception as exc:
            self.append_log(f"[FAIL] 获取店铺列表失败: {exc}")
        finally:
            widget.refresh.setEnabled(True)

    def save_settings(self):
        self.settings = self.read_form()
        write_json(self.settings_path, self.settings)
        self.append_log("[OK] 配置已保存")

    def validate_required_fields(self) -> bool:
        data = self.read_form()
        for field in self.schema:
            if not field.get("required"):
                continue
            if str(data.get(field["key"]) or "").strip():
                continue
            label = field["label"]
            if field.get("widget") == "multi_select":
                message = f"请至少勾选一个「{label}」"
            elif field.get("widget") == "store_select":
                message = f"请先刷新店铺列表并选择「{label}」"
            else:
                message = f"请填写「{label}」"
            QMessageBox.warning(self, "必填项缺失", message)
            return False
        return True

    def start_task(self):
        if not self.validate_required_fields():
            return
        self.save_settings()
        self.runner = ExportedTaskRunner(emit=self.signals.log.emit)
        try:
            self.runner.require_module_preflight()
        except Exception as exc:
            self.append_log(f"[FAIL] 无法启动任务: {exc}")
            self.runner = None
            return
        risk_actions = self.runner.pending_risk_actions()
        if risk_actions:
            answer = QMessageBox.question(
                self,
                "确认高风险动作",
                "本次任务可能执行以下高风险动作：\n"
                + "\n".join(f"- {action}" for action in risk_actions)
                + "\n\n是否确认仅对本次任务运行授权？",
            )
            if answer != QMessageBox.Yes:
                self.append_log("[INFO] 用户取消了高风险任务运行")
                self.runner = None
                return
            self.runner.authorize_risky_actions(
                "用户在导出任务界面确认本次高风险任务运行"
            )
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.set_status("运行中", "running")
        thread = threading.Thread(target=self._run_task, daemon=True)
        thread.start()

    def _run_task(self):
        try:
            self.runner.run()
            self.signals.finished.emit(True, "任务完成")
        except Exception as exc:
            self.signals.finished.emit(False, str(exc))

    def stop_task(self):
        if self.runner:
            self.runner.stop()
            self.append_log("[WARN] 已请求停止任务")
            self.set_status("正在停止", "warning")

    def append_log(self, message: str):
        self.log.appendPlainText(message)

    def on_finished(self, ok: bool, message: str):
        self.append_log(("[PASS] " if ok else "[FAIL] ") + message)
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        if ok:
            self.set_status("已完成", "ready")
        else:
            self.set_status("运行失败", "error")


def run_module_preflight() -> int:
    runner = ExportedTaskRunner()
    result = runner.preflight_modules()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 4


if __name__ == "__main__":
    if "--module-preflight" in sys.argv:
        raise SystemExit(run_module_preflight())
    app = QApplication(sys.argv)
    apply_app_style(app)
    window = TaskApp()
    window.show()
    sys.exit(app.exec())
'''


BUILD_TEMPLATE = r'''"""Build this exported task as a portable Windows application."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TASK_PATH = ROOT / "config" / "task.json"
REQUIREMENTS_PATH = ROOT / "requirements.txt"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the exported task with PyInstaller.")
    parser.add_argument("--skip-install", action="store_true", help="Do not install build dependencies.")
    parser.add_argument("--name", default="", help="Override the generated application name.")
    parser.add_argument(
        "--console",
        action="store_true",
        help="打包调试版：带控制台窗口，实时显示日志与报错，文件名加 _debug 后缀。",
    )
    args = parser.parse_args()

    task = read_json(TASK_PATH)
    app_name = sanitize_name(args.name or task.get("name") or task.get("id") or "exported_task")
    if args.console:
        app_name += "_debug"

    if not args.skip_install:
        install_dependencies()
    ensure_pyinstaller()

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--console" if args.console else "--windowed",
        "--noupx",
        "--name",
        app_name,
        "--paths",
        str(ROOT),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT),
        "--collect-all",
        "DrissionPage",
        "--collect-submodules",
        "modules",
    ]
    for module_name in ("core.store_launch", "core.log_cleanup"):
        command.extend(["--hidden-import", module_name])
    for module_name in dynamic_module_imports(task):
        command.extend(["--hidden-import", module_name])
    command.append(str(ROOT / "app.py"))

    print("[INFO] 开始打包，请稍候...")
    subprocess.run(command, cwd=ROOT, check=True)

    app_dir = ROOT / "dist" / app_name
    copy_runtime_data(app_dir)
    write_build_info(app_dir)
    run_packaged_selfcheck(app_dir, app_name)
    print(f"[PASS] 打包完成: {app_dir}")
    print(f"[INFO] 启动文件: {app_dir / (app_name + '.exe')}")
    return 0


def run_packaged_selfcheck(app_dir: Path, app_name: str) -> None:
    exe_path = app_dir / (app_name + ".exe")
    if not exe_path.exists():
        raise RuntimeError(f"未找到打包产物: {exe_path}")
    print("[INFO] 正在运行打包后自检（在打包环境中真实加载全部模块）...")
    completed = subprocess.run(
        [str(exe_path), "--module-preflight"],
        cwd=str(app_dir),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=180,
    )
    if completed.returncode != 0:
        if completed.stdout:
            print(completed.stdout)
        if completed.stderr:
            print(completed.stderr)
        report_path = app_dir / "logs" / "module_preflight.json"
        raise RuntimeError(
            f"打包后自检失败（退出码={completed.returncode}），该包不可分发。"
            f"详情见: {report_path}"
        )
    print("[PASS] 打包后自检通过：全部模块在打包环境中可正常加载。")


def write_build_info(app_dir: Path) -> None:
    import platform
    from importlib import metadata

    packages = {}
    for name in ("PySide6", "DrissionPage", "pyinstaller", "openpyxl", "requests"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = "not installed"
    info = {
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version,
        "platform": platform.platform(),
        "packages": packages,
    }
    (app_dir / "build_info.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def install_dependencies() -> None:
    command = [sys.executable, "-m", "pip", "install"]
    if REQUIREMENTS_PATH.exists():
        command.extend(["-r", str(REQUIREMENTS_PATH)])
    command.append("pyinstaller")
    print("[INFO] 检查并安装运行及打包依赖...")
    subprocess.run(command, cwd=ROOT, check=True)


def ensure_pyinstaller() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--version"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if completed.returncode:
        raise RuntimeError("PyInstaller 不可用，请先执行: python -m pip install pyinstaller")
    print(f"[INFO] PyInstaller {completed.stdout.strip()}")


def dynamic_module_imports(task: dict) -> list[str]:
    module_ids = []
    for step in task.get("steps") or []:
        if step.get("enabled", True):
            module_ids.append(str(step.get("module_id") or ""))
    for handler in task.get("failure_handlers") or []:
        module_ids.append(str(handler.get("module_id") or ""))

    imports = []
    for module_id in dict.fromkeys(item for item in module_ids if item):
        manifest_path = ROOT / "modules" / module_id / "module.json"
        if not manifest_path.exists():
            continue
        manifest = read_json(manifest_path)
        entry = str(manifest.get("entry") or "")
        if "." in entry:
            imports.append(entry.rsplit(".", 1)[0])
    return imports


def copy_runtime_data(app_dir: Path) -> None:
    # 模块/页面元素的 .py 代码已冻结进 EXE，dist 只保留数据文件（module.json 等），
    # 避免出现"磁盘上有源码但改了不生效"的双份来源陷阱。
    app_dir.mkdir(parents=True, exist_ok=True)
    common_ignores = ("__pycache__", "*.pyc", "*.pyo", ".pytest_cache", "outputs")
    ignores_by_dir = {
        "config": common_ignores,
        "modules": common_ignores + ("*.py",),
        "page_elements": common_ignores + ("*.py",),
        "styles": common_ignores,
    }
    for name, ignores in ignores_by_dir.items():
        source = ROOT / name
        target = app_dir / name
        if not source.exists():
            continue
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target, ignore=shutil.ignore_patterns(*ignores))
    (app_dir / "logs").mkdir(exist_ok=True)
    (app_dir / "outputs").mkdir(exist_ok=True)


def sanitize_name(value: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]+', "_", str(value or "")).strip().rstrip(". ")
    return name or "exported_task"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print(f"[FAIL] 打包命令执行失败，退出码={exc.returncode}")
        raise SystemExit(exc.returncode)
    except Exception as exc:
        print(f"[FAIL] 打包失败: {exc}")
        raise SystemExit(1)
'''


BUILD_BAT_TEMPLATE = r'''@echo off
chcp 65001 >nul
cd /d "%~dp0"
python build.py
if errorlevel 1 (
  echo.
  echo 打包失败，请查看上方错误信息。
) else (
  echo.
  echo 打包成功。
)
pause
'''


DEBUG_BUILD_BAT_TEMPLATE = r'''@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包调试版（带控制台窗口，运行时实时显示日志与报错）...
python build.py --console
if errorlevel 1 (
  echo.
  echo 打包失败，请查看上方错误信息。
) else (
  echo.
  echo 调试版打包成功，运行 dist 目录中带 _debug 后缀的 EXE 可实时查看报错。
)
pause
'''


if __name__ == "__main__":
    main()
