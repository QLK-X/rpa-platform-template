"""Unified module loading, validation, execution, and result classification."""

from __future__ import annotations

import importlib
import json
import threading
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from time import monotonic

from core.module_registry import ModuleInfo, config_fields_for_module, discover_modules


EXIT_SUCCESS = 0
EXIT_RUN_FAILED = 1
EXIT_CONFIG_ERROR = 2
EXIT_ENVIRONMENT_MISSING = 3
EXIT_MODULE_UNAVAILABLE = 4
EXIT_RESULT_NOT_SERIALIZABLE = 5
EXIT_RISK_NOT_AUTHORIZED = 10
EXIT_STOPPED = 130

SENSITIVE_PARTS = ("password", "cookie", "token", "authorization", "oauth", "secret", "验证码")


@dataclass
class ExecutionOptions:
    source: str = "platform"
    allow_risky_action: bool = False
    risk_confirmation: str = ""
    skip_validate: bool = False
    validate_only: bool = False
    write_logs: bool = True


@dataclass
class ExecutionResult:
    ok: bool
    status: str
    exit_code: int
    module_id: str
    started_at: str
    finished_at: str
    duration_ms: int
    result: dict = field(default_factory=dict)
    error: dict | None = None
    validation_errors: list[str] = field(default_factory=list)
    validation_skipped: bool = False
    log_json_path: str = ""
    log_text_path: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


class ModuleExecutionError(RuntimeError):
    def __init__(self, result: ExecutionResult):
        self.result = result
        message = str((result.error or {}).get("message") or result.status)
        super().__init__(message)


class StandardReporter:
    def __init__(self, emit=None):
        self._emit = emit or (lambda _message: None)
        self.lines: list[str] = []

    def log(self, message: str, level: str = "info") -> None:
        prefix = {
            "debug": "[DEBUG]",
            "info": "[INFO]",
            "pass": "[PASS]",
            "warn": "[WARN]",
            "warning": "[WARN]",
            "error": "[FAIL]",
        }.get(str(level).lower(), "[INFO]")
        line = f"{prefix} {message}"
        self.lines.append(line)
        self._emit(line)

    def progress(self, current, total, message: str = "") -> None:
        suffix = f" {message}" if message else ""
        self.log(f"进度 {current}/{total}{suffix}")

    def status(self, message: str) -> None:
        self.log(message)


class ModuleExecutor:
    def __init__(self, modules: list[ModuleInfo] | None = None, runtime_root: str | Path | None = None):
        self._modules = {module.id: module for module in modules} if modules is not None else None
        self._runtime_root = Path(runtime_root or Path.cwd()).resolve()

    def execute(
        self,
        module_id: str,
        config: dict | None = None,
        context: dict | None = None,
        execution: ExecutionOptions | dict | None = None,
        stop_event=None,
        reporter=None,
        raise_on_error: bool = False,
    ) -> ExecutionResult:
        started = datetime.now().astimezone()
        started_tick = monotonic()
        config = self._with_defaults(module_id, dict(config or {}), context or {})
        context = dict(context or {})
        context.setdefault("runtime_root", str(self._runtime_root))
        options = self._execution_options(execution)
        stop_event = stop_event or threading.Event()
        reporter = reporter or StandardReporter()

        module = self._find_module(module_id, context)
        if not module:
            result = self._failure(
                module_id, started, started_tick, EXIT_MODULE_UNAVAILABLE, "module_unavailable",
                "ModuleUnavailableError", f"模块未找到: {module_id}", options, config, context, reporter,
            )
            return self._finish(result, raise_on_error)
        if module.load_error or not module.enabled or not module.entry:
            message = module.load_error or ("模块未启用" if not module.enabled else "模块缺少 entry")
            result = self._failure(
                module_id, started, started_tick, EXIT_MODULE_UNAVAILABLE, "module_unavailable",
                "ModuleUnavailableError", message, options, config, context, reporter,
            )
            return self._finish(result, raise_on_error)

        missing_context = [key for key in module.requires_context if not context.get(key)]
        if missing_context:
            result = self._failure(
                module_id, started, started_tick, EXIT_ENVIRONMENT_MISSING, "environment_missing",
                "EnvironmentMissingError", "缺少运行环境: " + ", ".join(missing_context),
                options, config, context, reporter,
            )
            return self._finish(result, raise_on_error)

        if not options.validate_only and self._risk_authorization_required(module, config, options):
            result = self._failure(
                module_id, started, started_tick, EXIT_RISK_NOT_AUTHORIZED, "risk_not_authorized",
                "RiskNotAuthorizedError", "高风险动作未获得本次明确授权",
                options, config, context, reporter,
            )
            return self._finish(result, raise_on_error)

        try:
            instance = self._load_instance(module)
        except Exception as exc:
            result = self._failure(
                module_id, started, started_tick, EXIT_MODULE_UNAVAILABLE, "module_unavailable",
                type(exc).__name__, f"模块入口加载失败: {exc}", options, config, context, reporter,
                traceback_text=traceback.format_exc(),
            )
            return self._finish(result, raise_on_error)

        validation_errors: list[str] = []
        if not options.skip_validate:
            try:
                validation_errors = list(instance.validate(config, context) or [])
            except Exception as exc:
                validation_errors = [f"模块 validate() 执行失败: {exc}"]
            if validation_errors:
                result = self._failure(
                    module_id, started, started_tick, EXIT_CONFIG_ERROR, "validation_failed",
                    "ValidationError", "; ".join(validation_errors), options, config, context, reporter,
                    validation_errors=validation_errors,
                )
                return self._finish(result, raise_on_error)

        if stop_event.is_set():
            result = self._failure(
                module_id, started, started_tick, EXIT_STOPPED, "stopped",
                "ExecutionStopped", "模块运行已停止", options, config, context, reporter,
            )
            return self._finish(result, raise_on_error)

        if options.validate_only:
            finished = datetime.now().astimezone()
            result = ExecutionResult(
                ok=True,
                status="validated",
                exit_code=EXIT_SUCCESS,
                module_id=module_id,
                started_at=started.isoformat(),
                finished_at=finished.isoformat(),
                duration_ms=int((monotonic() - started_tick) * 1000),
                validation_skipped=options.skip_validate,
            )
            self._write_logs(result, module, options, config, context, reporter)
            return result

        try:
            raw_result = instance.run(config, context, stop_event, reporter) or {}
            if stop_event.is_set():
                result = self._failure(
                    module_id, started, started_tick, EXIT_STOPPED, "stopped",
                    "ExecutionStopped", "模块运行已停止", options, config, context, reporter,
                )
                return self._finish(result, raise_on_error)
            if not isinstance(raw_result, dict):
                raise TypeError(f"模块返回值必须是 dict，实际为 {type(raw_result).__name__}")
            try:
                json.dumps(raw_result, ensure_ascii=False)
            except (TypeError, ValueError) as exc:
                result = self._failure(
                    module_id, started, started_tick, EXIT_RESULT_NOT_SERIALIZABLE,
                    "result_not_serializable", type(exc).__name__, str(exc),
                    options, config, context, reporter, traceback_text=traceback.format_exc(),
                )
                return self._finish(result, raise_on_error)
        except ModuleExecutionError:
            raise
        except Exception as exc:
            result = self._failure(
                module_id, started, started_tick, EXIT_RUN_FAILED, "failed",
                type(exc).__name__, str(exc), options, config, context, reporter,
                traceback_text=traceback.format_exc(),
            )
            return self._finish(result, raise_on_error)

        finished = datetime.now().astimezone()
        result = ExecutionResult(
            ok=True,
            status="success",
            exit_code=EXIT_SUCCESS,
            module_id=module_id,
            started_at=started.isoformat(),
            finished_at=finished.isoformat(),
            duration_ms=int((monotonic() - started_tick) * 1000),
            result=raw_result,
            validation_skipped=options.skip_validate,
        )
        self._write_logs(result, module, options, config, context, reporter)
        return result

    def _with_defaults(self, module_id: str, config: dict, context: dict) -> dict:
        module = self._find_module(module_id, context)
        if module:
            for field in config_fields_for_module(module):
                config.setdefault(field.key, field.default)
        return config

    def _find_module(self, module_id: str, cfg: dict) -> ModuleInfo | None:
        modules = self._modules
        if modules is None:
            modules = {module.id: module for module in discover_modules(cfg)}
        return modules.get(module_id)

    @staticmethod
    def _execution_options(value) -> ExecutionOptions:
        if isinstance(value, ExecutionOptions):
            return value
        if isinstance(value, dict):
            allowed = {key: value[key] for key in ExecutionOptions.__dataclass_fields__ if key in value}
            return ExecutionOptions(**allowed)
        return ExecutionOptions()

    @staticmethod
    def _load_instance(module: ModuleInfo):
        module_name, class_name = module.entry.rsplit(".", 1)
        return getattr(importlib.import_module(module_name), class_name)()

    @staticmethod
    def _risk_authorization_required(
        module: ModuleInfo, config: dict, options: ExecutionOptions
    ) -> bool:
        if module.risk_level != "high":
            return False
        risk_key = getattr(module, "risk_config_key", "")
        if risk_key and not _as_bool(config.get(risk_key)):
            return False
        return not (options.allow_risky_action and options.risk_confirmation.strip())

    def _failure(
        self, module_id, started, started_tick, exit_code, status, error_type, message,
        options, config, context, reporter, validation_errors=None, traceback_text="",
    ) -> ExecutionResult:
        finished = datetime.now().astimezone()
        result = ExecutionResult(
            ok=False,
            status=status,
            exit_code=exit_code,
            module_id=module_id,
            started_at=started.isoformat(),
            finished_at=finished.isoformat(),
            duration_ms=int((monotonic() - started_tick) * 1000),
            error={"type": error_type, "message": message, "traceback": traceback_text},
            validation_errors=list(validation_errors or []),
            validation_skipped=options.skip_validate,
        )
        module = self._find_module(module_id, context)
        self._write_logs(result, module, options, config, context, reporter)
        return result

    def _write_logs(self, result, module, options, config, context, reporter) -> None:
        if not options.write_logs:
            return
        log_dir = self._runtime_root / "logs" / "module_runs"
        log_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        stem = f"{stamp}_{result.module_id}"
        text_path = log_dir / f"{stem}.log"
        json_path = log_dir / f"{stem}.json"
        result.log_text_path = str(text_path)
        result.log_json_path = str(json_path)
        lines = list(getattr(reporter, "lines", []) or [])
        text_path.write_text("\n".join(lines), encoding="utf-8")
        payload = result.as_dict()
        payload.update({
            "module_version": getattr(module, "version", "") if module else "",
            "module_entry": getattr(module, "entry", "") if module else "",
            "source": options.source,
            "config": _redact(config),
            "context": _redact(context),
            "risk_authorized": bool(options.allow_risky_action and options.risk_confirmation.strip()),
        })
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _finish(result: ExecutionResult, raise_on_error: bool) -> ExecutionResult:
        if raise_on_error and not result.ok:
            raise ModuleExecutionError(result)
        return result


def _redact(value):
    if isinstance(value, dict):
        return {
            key: ("***" if any(part in str(key).lower() for part in SENSITIVE_PARTS) else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}
