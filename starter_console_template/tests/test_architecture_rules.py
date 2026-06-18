"""Architecture rule tests derived from project development guides."""

from __future__ import annotations

import ast
import re
from pathlib import Path


PLATFORM_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PLATFORM_ROOT.parent

SELECTOR_LITERAL_RE = re.compile(
    r"(css:|x://|xpath:|@\s*class\s*=)",
    re.IGNORECASE,
)
HEAVY_UI_IMPORTS = {"DrissionPage", "openpyxl", "requests"}


def _python_files(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*.py")
        if "__pycache__" not in path.parts
    )


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _format_hits(hits: list[tuple[Path, int, str]]) -> str:
    return "\n".join(
        f"{path.relative_to(REPO_ROOT)}:{line_no}: {detail}"
        for path, line_no, detail in hits
    )


def test_selectors_stay_out_of_runners_and_ui_pages() -> None:
    """Selectors belong in page_elements/, not runners or UI pages."""

    targets = list((PLATFORM_ROOT / "modules").glob("*/runner.py"))
    targets.extend(_python_files(PLATFORM_ROOT / "ui"))

    hits: list[tuple[Path, int, str]] = []
    for path in sorted(targets):
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if SELECTOR_LITERAL_RE.search(node.value):
                preview = node.value.replace("\n", "\\n")
                if len(preview) > 120:
                    preview = preview[:117] + "..."
                hits.append((path, getattr(node, "lineno", 1), preview))

    assert not hits, (
        "Found selector-like string literals outside page_elements/. "
        "Move CSS/XPath selectors into page object files:\n"
        + _format_hits(hits)
    )


def test_ui_top_level_imports_do_not_include_heavy_runtime_dependencies() -> None:
    """UI modules should lazy import browser/file/network heavy dependencies."""

    hits: list[tuple[Path, int, str]] = []
    for path in _python_files(PLATFORM_ROOT / "ui"):
        tree = _parse(path)
        for node in tree.body:
            imported: list[str] = []
            if isinstance(node, ast.Import):
                imported = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module.split(".")[0]]

            blocked = sorted(name for name in imported if name in HEAVY_UI_IMPORTS)
            if blocked:
                hits.append((path, node.lineno, ", ".join(blocked)))

    assert not hits, (
        "Found heavy dependencies imported at UI module top level. "
        "Use lazy imports inside handlers or core modules:\n"
        + _format_hits(hits)
    )


def test_settings_json_writes_go_through_app_config() -> None:
    """Only core/app_config.py may write the platform settings file directly."""

    app_config = PLATFORM_ROOT / "core" / "app_config.py"
    settings_path_re = re.compile(
        r"config_data\s*[/\\]\s*settings\.json|config_data/settings\.json|config_data\\settings\.json",
        re.IGNORECASE,
    )
    direct_write_re = re.compile(
        r"(open\s*\([^)]*(?:config_data\s*[/\\]\s*settings\.json|config_data/settings\.json|config_data\\settings\.json)"
        r"|(?:config_data\s*[/\\]\s*settings\.json|config_data/settings\.json|config_data\\settings\.json)[^;\n]*(?:write_text|write_bytes)"
        r"|json\.dump\s*\()",
        re.IGNORECASE,
    )

    hits: list[tuple[Path, int, str]] = []
    for path in _python_files(PLATFORM_ROOT):
        if path == app_config:
            continue
        text = path.read_text(encoding="utf-8")
        if not settings_path_re.search(text):
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            if direct_write_re.search(line):
                hits.append((path, line_no, line.strip()))

    assert not hits, (
        "Found direct writes to config_data/settings.json outside core/app_config.py. "
        "Use save_config() instead:\n"
        + _format_hits(hits)
    )


def test_module_directories_have_manifest_and_runner() -> None:
    """Every real module directory must contain module.json and runner.py."""

    missing: list[tuple[Path, int, str]] = []
    modules_root = PLATFORM_ROOT / "modules"
    for module_dir in sorted(path for path in modules_root.iterdir() if path.is_dir()):
        if module_dir.name in {"_template", "__pycache__"}:
            continue
        missing_files = [
            name
            for name in ("module.json", "runner.py")
            if not (module_dir / name).exists()
        ]
        if missing_files:
            missing.append((module_dir, 1, ", ".join(missing_files)))

    assert not missing, (
        "Found module directories without required files:\n"
        + _format_hits(missing)
    )
