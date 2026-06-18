"""Machine-readable CLI for module discovery, validation, and execution."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.app_config import active_debugging_port, load_config
from core.module_executor import ExecutionOptions, ModuleExecutor, StandardReporter
from core.module_registry import discover_modules


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    cfg = load_config()
    modules = discover_modules(cfg)
    module_map = {module.id: module for module in modules}

    if args.command == "list":
        payload = [module_payload(module) for module in modules]
        return emit(payload, args.json, 0)

    module = module_map.get(args.module_id)
    if args.command == "describe":
        if not module:
            return emit({"ok": False, "error": f"模块未找到: {args.module_id}"}, args.json, 4)
        return emit(module_payload(module, include_manifest=True), args.json, 0)

    config = merge_objects(
        read_object_file(args.config_file),
        read_object_json(args.config_json, "--config-json"),
    )
    context = dict(cfg)
    context.update({
        "runtime_root": str(APP_ROOT),
        "debugging_port": active_debugging_port(cfg),
    })
    context.update(read_object_file(args.context_file))
    context.update(read_object_json(args.context_json, "--context-json"))

    reporter = StandardReporter(
        (lambda line: print(line, file=sys.stderr)) if args.json else print
    )
    result = ModuleExecutor(modules, APP_ROOT).execute(
        module_id=args.module_id,
        config=config,
        context=context,
        execution=ExecutionOptions(
            source="cli",
            allow_risky_action=bool(args.allow_risky_action),
            risk_confirmation=str(args.risk_confirmation or ""),
            skip_validate=bool(args.skip_validate),
            validate_only=args.command == "validate",
        ),
        reporter=reporter,
    )
    if args.command == "run" and result.ok and module:
        report_context_drift(module, result.result, reporter)

    return emit(result.as_dict(), args.json, result.exit_code)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run platform modules without opening the UI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list")
    list_parser.add_argument("--json", action="store_true")

    describe = subparsers.add_parser("describe")
    describe.add_argument("module_id")
    describe.add_argument("--json", action="store_true")

    for name in ("validate", "run"):
        command = subparsers.add_parser(name)
        command.add_argument("module_id")
        command.add_argument("--config-file", default="")
        command.add_argument("--context-file", default="")
        command.add_argument("--config-json", default="")
        command.add_argument("--context-json", default="")
        command.add_argument("--skip-validate", action="store_true")
        command.add_argument("--allow-risky-action", action="store_true")
        command.add_argument("--risk-confirmation", default="")
        command.add_argument("--json", action="store_true")
    return parser


def report_context_drift(module, result, reporter: StandardReporter) -> None:
    """运行成功后比较 module.provides_context 声明与实际返回 key，非阻塞提示。"""
    declared = set(module.provides_context)
    actual = set(result.keys()) if isinstance(result, dict) else set()
    missing = declared - actual
    extra = actual - declared
    if missing:
        reporter.log(f"provides_context 声明但未返回: {sorted(missing)}", level="warn")
    if extra:
        reporter.log(f"运行结果返回但未在 provides_context 声明: {sorted(extra)}", level="warn")


def module_payload(module, include_manifest: bool = False) -> dict:
    payload = {
        "id": module.id,
        "name": module.name,
        "description": module.description,
        "version": module.version,
        "enabled": module.enabled,
        "entry": module.entry,
        "can_run_independently": module.can_run_independently,
        "risk_level": module.risk_level,
        "risk_actions": module.risk_actions,
        "risk_config_key": module.risk_config_key,
        "requires_config": module.requires_config,
        "config_fields": {
            key: asdict(value) for key, value in module.config_fields.items()
        },
        "requires_context": module.requires_context,
        "provides_context": module.provides_context,
        "load_error": module.load_error,
    }
    if include_manifest:
        manifest = Path(module.path) / "module.json" if module.path else None
        payload["module_json"] = (
            json.loads(manifest.read_text(encoding="utf-8"))
            if manifest and manifest.exists()
            else {}
        )
    return payload


def read_object_file(value: str) -> dict:
    if not value:
        return {}
    path = Path(value)
    return ensure_object(json.loads(path.read_text(encoding="utf-8")), str(path))


def read_object_json(value: str, label: str) -> dict:
    if not value:
        return {}
    return ensure_object(json.loads(value), label)


def ensure_object(value, label: str) -> dict:
    if not isinstance(value, dict):
        raise SystemExit(f"{label} 必须是 JSON 对象")
    return value


def merge_objects(*values: dict) -> dict:
    merged = {}
    for value in values:
        merged.update(value)
    return merged


def emit(payload, as_json: bool, exit_code: int) -> int:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif isinstance(payload, list):
        for item in payload:
            print(f"{item['id']}: {item['name']}")
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
