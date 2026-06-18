"""File-based task workflow storage."""

import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path


TASKS_DIR = Path("config_data/tasks")


@dataclass
class TaskStep:
    id: str
    module_id: str
    display_name: str
    enabled: bool = True
    config: dict = field(default_factory=dict)
    on_failure: str = "stop"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "module_id": self.module_id,
            "display_name": self.display_name,
            "enabled": self.enabled,
            "config": self.config,
            "on_failure": self.on_failure,
        }


@dataclass
class FailureHandler:
    id: str
    module_id: str
    max_retries: int = 1

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "module_id": self.module_id,
            "max_retries": self.max_retries,
        }


@dataclass
class TaskDefinition:
    id: str
    name: str
    description: str = ""
    enabled: bool = True
    steps: list[TaskStep] = field(default_factory=list)
    failure_handlers: list[FailureHandler] = field(default_factory=list)
    export_field_overrides: dict[str, dict] = field(default_factory=dict)
    path: str = ""
    load_error: str = ""

    def as_dict(self) -> dict:
        payload = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "steps": [step.as_dict() for step in self.steps],
            "failure_handlers": [h.as_dict() for h in self.failure_handlers],
        }
        if self.export_field_overrides:
            payload["export_field_overrides"] = self.export_field_overrides
        return payload


def list_tasks() -> list[TaskDefinition]:
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    tasks = []
    for path in sorted(TASKS_DIR.glob("*.json")):
        tasks.append(load_task(path))
    return tasks


def load_task(path: Path) -> TaskDefinition:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("task file must be a JSON object")
        task_id = str(raw.get("id") or path.stem).strip()
        task = TaskDefinition(
            id=task_id,
            name=str(raw.get("name") or task_id),
            description=str(raw.get("description") or ""),
            enabled=bool(raw.get("enabled", True)),
            steps=[load_step(item) for item in raw.get("steps") or [] if isinstance(item, dict)],
            failure_handlers=[load_failure_handler(item) for item in raw.get("failure_handlers") or [] if isinstance(item, dict)],
            export_field_overrides=load_export_field_overrides(
                raw.get("export_field_overrides"),
                raw.get("export_required_overrides"),
            ),
            path=str(path),
        )
        return task
    except Exception as exc:
        return TaskDefinition(id=path.stem, name=path.stem, path=str(path), enabled=False, load_error=str(exc))


def load_step(raw: dict) -> TaskStep:
    return TaskStep(
        id=str(raw.get("id") or new_step_id()),
        module_id=str(raw.get("module_id") or ""),
        display_name=str(raw.get("display_name") or raw.get("module_id") or ""),
        enabled=bool(raw.get("enabled", True)),
        config=raw.get("config") if isinstance(raw.get("config"), dict) else {},
        on_failure=str(raw.get("on_failure") or "stop"),
    )


def load_export_field_overrides(raw, legacy_required_raw=None) -> dict[str, dict]:
    overrides: dict[str, dict] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            key_text = str(key).strip()
            if not key_text or not isinstance(value, dict):
                continue
            item: dict = {}
            if isinstance(value.get("required"), bool):
                item["required"] = value["required"]
            for attr in ("default", "placeholder", "help_text"):
                if attr in value:
                    item[attr] = str(value.get(attr) or "")
            if item:
                overrides[key_text] = item
    if isinstance(legacy_required_raw, dict):
        for key, value in legacy_required_raw.items():
            key_text = str(key).strip()
            if key_text and isinstance(value, bool):
                overrides.setdefault(key_text, {})["required"] = value
    return overrides


def save_task(task: TaskDefinition) -> Path:
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    path = TASKS_DIR / f"{safe_id(task.id)}.json"
    fd, tmp_path = tempfile.mkstemp(dir=str(TASKS_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(task.as_dict(), file, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return path


def delete_task(task_id: str) -> bool:
    path = TASKS_DIR / f"{safe_id(task_id)}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def new_task(name: str = "新任务") -> TaskDefinition:
    task_id = unique_task_id(name)
    return TaskDefinition(
        id=task_id,
        name=name,
        steps=[new_step("log_cleanup", "日志自动清理")],
    )


def load_failure_handler(raw: dict) -> FailureHandler:
    return FailureHandler(
        id=str(raw.get("id") or new_handler_id()),
        module_id=str(raw.get("module_id") or ""),
        max_retries=max(1, int(raw.get("max_retries") or 1)),
    )


def new_handler_id() -> str:
    return "handler_" + uuid.uuid4().hex[:8]


def new_failure_handler(module_id: str) -> FailureHandler:
    return FailureHandler(id=new_handler_id(), module_id=module_id)


def new_step(module_id: str, display_name: str) -> TaskStep:
    return TaskStep(id=new_step_id(), module_id=module_id, display_name=display_name)


def new_step_id() -> str:
    return "step_" + uuid.uuid4().hex[:8]


def unique_task_id(name: str) -> str:
    base = safe_id(name) or "task"
    task_id = base
    index = 2
    while (TASKS_DIR / f"{task_id}.json").exists():
        task_id = f"{base}_{index}"
        index += 1
    return task_id


def safe_id(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value or "").strip()).strip("_")
    return clean.lower()
