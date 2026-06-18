"""Static validator for task JSON context-key references and failure_handler contracts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.app_config import load_config
from core.module_registry import discover_modules
from core.task_store import TaskDefinition, load_task

# 平台共享 context key 白名单，与 task_manager_page._base_context() 一致，
# 完整说明见 docs/CONTEXT_KEY_GLOSSARY.md。
PLATFORM_CONTEXT_KEYS = {
    "runtime_root",
    "debugging_port",
    "browser_provider",
    "ziniao_api_port",
    "current_store",
    "current_store_oauth",
    "current_site",
    "current_home_url",
    "current_business_url",
    "current_language",
    "current_locale",
    "chrome_bridge_port",
    "chrome_bridge_last_client_id",
}

CONTEXT_REF_PATTERN = re.compile(r"\$\{([a-zA-Z0-9_]+)\}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验任务 JSON 中的 ${context_key} 引用是否能在执行到该步骤时被解析。"
    )
    parser.add_argument("path", help="任务 JSON 文件路径，或包含多个任务 JSON 的目录")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    cfg = load_config()
    modules = {module.id: module for module in discover_modules(cfg)}

    target = Path(args.path)
    task_paths = sorted(target.glob("*.json")) if target.is_dir() else [target]

    issues: list[dict] = []
    for task_path in task_paths:
        issues.extend(validate_task(load_task(task_path), modules))

    if args.json:
        print(json.dumps({"ok": not issues, "issues": issues}, ensure_ascii=False, indent=2))
    elif not issues:
        print("OK: 未发现 context key 问题")
    else:
        for issue in issues:
            step_id = issue["step_id"] or "-"
            module_id = issue["module_id"] or "-"
            print(f"[{issue['task_id']}] {step_id} ({module_id}): {issue['message']}")

    return 0 if not issues else 1


def validate_task(task: TaskDefinition, modules: dict) -> list[dict]:
    issues: list[dict] = []
    if task.load_error:
        issues.append(_issue(task.id, "", "", f"任务文件加载失败: {task.load_error}"))
        return issues

    available = set(PLATFORM_CONTEXT_KEYS)
    for step in task.steps:
        if not step.enabled:
            continue
        module = modules.get(step.module_id)
        if module is None:
            issues.append(_issue(task.id, step.id, step.module_id, f"模块未注册: {step.module_id}"))
            continue
        for ref in collect_refs(step.config):
            if ref not in available:
                issues.append(
                    _issue(task.id, step.id, step.module_id, f"引用了尚未提供的 context key: ${{{ref}}}")
                )
        available.update(module.provides_context)

    for handler in task.failure_handlers:
        module = modules.get(handler.module_id)
        if module is None:
            issues.append(_issue(task.id, handler.id, handler.module_id, f"故障处理模块未注册: {handler.module_id}"))
            continue
        if module.category != "failure_handler":
            issues.append(
                _issue(task.id, handler.id, handler.module_id, f"模块 category 应为 failure_handler，当前为 {module.category}")
            )
        if "recovery_applied" not in module.provides_context:
            issues.append(
                _issue(task.id, handler.id, handler.module_id, "故障处理模块未在 provides_context 中声明 recovery_applied")
            )

    return issues


def collect_refs(value) -> set[str]:
    refs: set[str] = set()
    if isinstance(value, str):
        refs.update(CONTEXT_REF_PATTERN.findall(value))
    elif isinstance(value, dict):
        for item in value.values():
            refs.update(collect_refs(item))
    elif isinstance(value, list):
        for item in value:
            refs.update(collect_refs(item))
    return refs


def _issue(task_id: str, step_id: str, module_id: str, message: str) -> dict:
    return {"task_id": task_id, "step_id": step_id, "module_id": module_id, "message": message}


if __name__ == "__main__":
    raise SystemExit(main())
