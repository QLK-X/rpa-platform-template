"""Task workflow execution engine shared by platform task UI."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.app_config import (
    active_debugging_port,
    active_debugging_port_update,
    load_config,
    save_config,
)
from core.browser_close import close_current_ziniao_store
from core.browser_provider import get_provider
from core.chrome_bridge import DEFAULT_BRIDGE_PORT
from core.module_executor import ExecutionOptions, ModuleExecutor, StandardReporter
from core.module_registry import ModuleInfo, discover_modules
from core.task_store import FailureHandler, TaskDefinition, TaskStep


LogCallback = Callable[[str], None]
ConfigResolver = Callable[[str, dict, dict], dict]


@dataclass
class WorkflowRunOptions:
    """Runtime controls supplied by task entrypoints."""

    allow_risky_action: bool = False
    risk_confirmation: str = ""
    source: str = "task"


class WorkflowEngine:
    """Run task steps through ModuleExecutor while preserving workflow state."""

    def __init__(
        self,
        task: TaskDefinition,
        *,
        runtime_root: Path,
        stop_event: threading.Event | None = None,
        log: LogCallback | None = None,
        options: WorkflowRunOptions | None = None,
        modules: list[ModuleInfo] | tuple[ModuleInfo, ...] | None = None,
        config_resolver: ConfigResolver | None = None,
    ):
        self._task = task
        self._runtime_root = Path(runtime_root)
        self._stop_event = stop_event or threading.Event()
        self._log = log or (lambda message: None)
        self._options = options or WorkflowRunOptions()
        self._modules = tuple(modules) if modules is not None else None
        self._config_resolver = config_resolver
        self._failure_handlers: list[FailureHandler] = list(task.failure_handlers)
        self._runtime_context: dict = {}

    def request_stop(self) -> None:
        self._stop_event.set()

    @property
    def context(self) -> dict:
        """Return a snapshot of the current merged workflow context."""

        return self._build_context()

    def run(self) -> None:
        enabled_steps = [step for step in self._task.steps if step.enabled]
        if not enabled_steps:
            raise RuntimeError("任务没有启用的步骤")

        self._emit(f"[INFO] 开始任务: {self._task.name}")
        for index, step in enumerate(enabled_steps, start=1):
            if self._stop_event.is_set():
                self._emit("[WARN] 任务已停止")
                return
            self._emit(f"[INFO] 第 {index} 步: {step.display_name or step.module_id}")
            try:
                self._run_step(step)
                self._emit(f"[PASS] 第 {index} 步完成")
            except Exception as exc:
                message = f"第 {index} 步失败: {exc}"
                self._emit(f"[FAIL] {message}")
                if self._try_recovery(step):
                    self._emit(f"[PASS] 第 {index} 步（恢复后）完成")
                    continue
                if step.on_failure == "continue":
                    self._emit("[WARN] 失败策略为继续，进入下一步")
                    continue
                if step.on_failure == "manual":
                    raise RuntimeError(message + "；失败策略为等待人工处理")
                raise RuntimeError(message)
        self._emit(f"[PASS] 任务完成: {self._task.name}")

    def _emit(self, message: str) -> None:
        self._log(message)

    def _run_step(self, step: TaskStep) -> None:
        if step.module_id == "browser_launch":
            self._run_browser_launch(step)
            return
        if step.module_id == "store_launch":
            self._run_external_module(step)
            return
        if step.module_id == "browser_close":
            self._run_browser_close()
            return
        self._run_external_module(step)

    def _base_context(self) -> dict:
        cfg = load_config()
        context = dict(cfg)
        context.update({
            "runtime_root": str(self._runtime_root),
            "debugging_port": active_debugging_port(cfg),
            "browser_provider": str(cfg.get("browser_provider") or ""),
            "ziniao_api_port": str(cfg.get("ziniao_api_port") or ""),
            "current_store": str(cfg.get("current_store") or ""),
            "current_store_oauth": str(cfg.get("current_store_oauth") or ""),
            "current_site": str(cfg.get("current_site") or ""),
            "current_home_url": str(cfg.get("current_home_url") or ""),
            "current_business_url": str(cfg.get("current_business_url") or ""),
            "current_language": str(cfg.get("current_language") or ""),
            "current_locale": str(cfg.get("current_locale") or ""),
            "chrome_bridge_port": str(cfg.get("chrome_bridge_port") or DEFAULT_BRIDGE_PORT),
            "chrome_bridge_last_client_id": str(cfg.get("chrome_bridge_last_client_id") or ""),
        })
        return context

    def _build_context(self) -> dict:
        context = self._base_context()
        context.update(self._runtime_context)
        return context

    def _merge_runtime_result(self, result: dict | None) -> None:
        if not result or not isinstance(result, dict):
            return
        self._runtime_context.update(result)
        save_config({k: str(v) for k, v in result.items() if isinstance(v, (str, int, float))})

    def _refresh_runtime_from_config(self) -> None:
        self._runtime_context.update(self._base_context())

    @staticmethod
    def resolve_config_refs(config: dict, context: dict) -> dict:
        def resolve_value(value):
            if isinstance(value, str):
                for key, context_value in context.items():
                    value = value.replace("${" + key + "}", str(context_value))
                return value
            if isinstance(value, dict):
                return {k: resolve_value(v) for k, v in value.items()}
            if isinstance(value, list):
                return [resolve_value(item) for item in value]
            return value

        return {key: resolve_value(value) for key, value in dict(config or {}).items()}

    def _run_module_by_id(self, module_id: str, config: dict) -> dict:
        cfg = load_config()
        context = self._build_context()
        if self._config_resolver:
            resolved_config = self._config_resolver(module_id, dict(config or {}), context)
        else:
            resolved_config = self.resolve_config_refs(config, context)
        modules = (
            list(self._modules)
            if self._modules is not None
            else discover_modules(cfg)
        )
        execution = ModuleExecutor(
            modules=modules,
            runtime_root=self._runtime_root,
        ).execute(
            module_id=module_id,
            config=resolved_config,
            context=context,
            execution=ExecutionOptions(
                source=self._options.source,
                allow_risky_action=self._options.allow_risky_action,
                risk_confirmation=self._options.risk_confirmation,
            ),
            stop_event=self._stop_event,
            reporter=StandardReporter(self._emit),
            raise_on_error=True,
        )
        self._merge_runtime_result(execution.result)
        return execution.result

    def _try_recovery(self, step: TaskStep) -> bool:
        if not self._failure_handlers:
            return False
        for handler in self._failure_handlers:
            if self._stop_event.is_set():
                return False
            self._emit(f"[WARN] 尝试故障处理: {handler.module_id}")
            try:
                result = self._run_module_by_id(handler.module_id, {})
            except Exception as exc:
                self._emit(f"[WARN] 故障处理器执行失败: {exc}")
                continue
            if not result.get("recovery_applied"):
                self._emit("[INFO] 故障处理器判断：不适用当前情况，跳过")
                continue
            self._emit(f"[INFO] 故障已恢复，重试步骤（最多 {handler.max_retries} 次）")
            for attempt in range(1, handler.max_retries + 1):
                if self._stop_event.is_set():
                    return False
                try:
                    self._run_step(step)
                    self._emit(f"[PASS] 重试第 {attempt} 次成功")
                    return True
                except Exception as retry_exc:
                    self._emit(f"[WARN] 重试第 {attempt} 次失败: {retry_exc}")
            self._emit("[FAIL] 恢复后仍然失败，交由步骤失败策略处理")
            return False
        return False

    def _run_external_module(self, step: TaskStep) -> None:
        self._run_module_by_id(step.module_id, step.config)

    def _run_browser_launch(self, step: TaskStep) -> None:
        cfg = load_config()
        step_config = dict(step.config)
        if not str(step_config.get("browser_executable") or "").strip():
            step_config.pop("browser_executable", None)
        cfg.update(step_config)
        provider_key = str(step.config.get("browser_provider") or cfg.get("browser_provider") or "chrome")
        cfg["browser_provider"] = provider_key
        save_config({"browser_provider": provider_key})

        provider = get_provider(provider_key)
        executable = str(cfg.get("browser_executable") or "").strip()
        if not executable and provider_key != "chrome_extension_bridge":
            if hasattr(provider, "resolve_executable"):
                executable, details = provider.resolve_executable(cfg)
            else:
                executable, details = provider.detect_executable()
            for detail in details:
                self._emit(f"[INFO] {detail}")
            if executable:
                cfg["browser_executable"] = executable
                save_config(
                    {
                        "browser_executable": executable,
                        "client_path": executable,
                        "browser_workdir": str(Path(executable).parent),
                    }
                )
        result = provider.launch(cfg)
        for detail in result.details or []:
            self._emit(f"[INFO] {detail}")
        if not result.ok:
            raise RuntimeError(result.message)
        if result.debugging_port:
            save_config(active_debugging_port_update({"browser_provider": provider_key}, str(result.debugging_port)))
        self._refresh_runtime_from_config()
        if result.command:
            self._emit("[OK] command=" + " ".join(result.command))
        self._emit("[PASS] 浏览器启动成功")

    def _run_browser_close(self) -> None:
        for line in close_current_ziniao_store():
            self._emit(line)
        self._refresh_runtime_from_config()
