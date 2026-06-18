"""Behavior tests for the UI-independent task workflow engine."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest


PLATFORM_ROOT = Path(__file__).resolve().parents[1]
if str(PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(PLATFORM_ROOT))

from core.task_store import FailureHandler, TaskDefinition, TaskStep
from core.workflow_engine import WorkflowEngine


class FakeModuleExecutor:
    """Small ModuleExecutor stand-in driven by a per-test callback."""

    behavior = None
    calls: list[dict] = []
    module_sets: list[list | None] = []

    def __init__(self, modules=None, runtime_root=None):
        self.modules = modules
        self.runtime_root = runtime_root
        self.__class__.module_sets.append(modules)

    def execute(self, **kwargs):
        call = dict(kwargs)
        self.__class__.calls.append(call)
        result = self.__class__.behavior(call)
        return SimpleNamespace(result=result or {})


@pytest.fixture
def isolated_engine(monkeypatch):
    from core import workflow_engine

    FakeModuleExecutor.calls = []
    FakeModuleExecutor.module_sets = []
    FakeModuleExecutor.behavior = lambda _call: {}
    monkeypatch.setattr(workflow_engine, "ModuleExecutor", FakeModuleExecutor)
    monkeypatch.setattr(workflow_engine, "discover_modules", lambda _cfg: [])
    monkeypatch.setattr(workflow_engine, "load_config", lambda: {})
    monkeypatch.setattr(workflow_engine, "save_config", lambda _updates: {})
    return FakeModuleExecutor


def make_step(
    module_id: str,
    *,
    config: dict | None = None,
    on_failure: str = "stop",
) -> TaskStep:
    return TaskStep(
        id=f"step_{module_id}",
        module_id=module_id,
        display_name=module_id,
        config=config or {},
        on_failure=on_failure,
    )


def make_engine(
    steps: list[TaskStep],
    *,
    failure_handlers: list[FailureHandler] | None = None,
    stop_event: threading.Event | None = None,
) -> WorkflowEngine:
    task = TaskDefinition(
        id="workflow_test",
        name="Workflow test",
        steps=steps,
        failure_handlers=failure_handlers or [],
    )
    return WorkflowEngine(
        task,
        runtime_root=PLATFORM_ROOT,
        stop_event=stop_event,
    )


def test_resolve_config_refs_handles_nested_values() -> None:
    resolved = WorkflowEngine.resolve_config_refs(
        {
            "plain": "${site}",
            "combined": "report-${site}-${batch}",
            "nested": {
                "items": ["${site}", {"path": "${root}/output"}],
            },
            "untouched": 3,
        },
        {
            "site": "US",
            "batch": 7,
            "root": "D:/work",
        },
    )

    assert resolved == {
        "plain": "US",
        "combined": "report-US-7",
        "nested": {
            "items": ["US", {"path": "D:/work/output"}],
        },
        "untouched": 3,
    }


def test_step_result_is_available_to_later_step(isolated_engine) -> None:
    def behavior(call):
        if call["module_id"] == "producer":
            return {"download_dir": "D:/downloads/run_001"}
        assert call["module_id"] == "consumer"
        assert call["config"]["source_dir"] == "D:/downloads/run_001"
        assert call["context"]["download_dir"] == "D:/downloads/run_001"
        return {"processed": True}

    isolated_engine.behavior = behavior
    engine = make_engine(
        [
            make_step("producer"),
            make_step(
                "consumer",
                config={"source_dir": "${download_dir}"},
            ),
        ]
    )

    engine.run()

    assert [call["module_id"] for call in isolated_engine.calls] == [
        "producer",
        "consumer",
    ]


def test_fixed_modules_and_custom_config_resolver_are_used(
    isolated_engine,
    monkeypatch,
) -> None:
    from core import workflow_engine

    fixed_modules = [SimpleNamespace(id="configured_module")]
    resolver_calls = []

    def fail_if_discovered(_cfg):
        raise AssertionError("fixed module list should prevent rediscovery")

    def resolve(module_id, config, context):
        resolver_calls.append((module_id, config, context))
        return {"resolved_value": context["runtime_value"]}

    monkeypatch.setattr(workflow_engine, "discover_modules", fail_if_discovered)
    isolated_engine.behavior = lambda _call: {"completed": True}
    task = TaskDefinition(
        id="injected_workflow",
        name="Injected workflow",
        steps=[make_step("configured_module", config={"raw": "value"})],
    )
    engine = WorkflowEngine(
        task,
        runtime_root=PLATFORM_ROOT,
        modules=fixed_modules,
        config_resolver=resolve,
    )
    engine._runtime_context["runtime_value"] = "from_context"

    engine.run()

    assert isolated_engine.module_sets == [fixed_modules]
    assert isolated_engine.calls[0]["config"] == {
        "resolved_value": "from_context",
    }
    assert resolver_calls[0][0:2] == (
        "configured_module",
        {"raw": "value"},
    )


def test_continue_failure_strategy_runs_next_step(isolated_engine) -> None:
    def behavior(call):
        if call["module_id"] == "failing":
            raise RuntimeError("expected failure")
        return {"completed": True}

    isolated_engine.behavior = behavior
    engine = make_engine(
        [
            make_step("failing", on_failure="continue"),
            make_step("next_step"),
        ]
    )

    engine.run()

    assert [call["module_id"] for call in isolated_engine.calls] == [
        "failing",
        "next_step",
    ]


def test_failure_handler_recovers_and_retries_step(isolated_engine) -> None:
    target_attempts = 0

    def behavior(call):
        nonlocal target_attempts
        if call["module_id"] == "target":
            target_attempts += 1
            if target_attempts == 1:
                raise RuntimeError("session expired")
            return {"target_completed": True}
        assert call["module_id"] == "login_recovery"
        return {"recovery_applied": True}

    isolated_engine.behavior = behavior
    engine = make_engine(
        [make_step("target")],
        failure_handlers=[
            FailureHandler(
                id="handler_login",
                module_id="login_recovery",
                max_retries=2,
            )
        ],
    )

    engine.run()

    assert [call["module_id"] for call in isolated_engine.calls] == [
        "target",
        "login_recovery",
        "target",
    ]
    assert target_attempts == 2


def test_stop_event_prevents_step_execution(isolated_engine) -> None:
    stop_event = threading.Event()
    stop_event.set()
    engine = make_engine(
        [make_step("should_not_run")],
        stop_event=stop_event,
    )

    engine.run()

    assert isolated_engine.calls == []
