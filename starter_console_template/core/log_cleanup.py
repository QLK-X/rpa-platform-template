"""Built-in module for pruning old task log files."""

from __future__ import annotations

from pathlib import Path


DEFAULT_MAX_LOG_FILES = 7
DEFAULT_LOG_DIR = "logs"


class LogCleanupModule:
    module_id = "log_cleanup"

    def validate(self, config: dict, context: dict) -> list[str]:
        errors: list[str] = []
        max_files = str(config.get("max_log_files") or DEFAULT_MAX_LOG_FILES).strip()
        if not max_files.isdigit() or int(max_files) < 1:
            errors.append("最大保留日志数量必须是大于 0 的整数")
        return errors

    def run(self, config: dict, context: dict, stop_event, reporter) -> dict:
        log_dir = Path(str(config.get("log_dir") or DEFAULT_LOG_DIR)).expanduser()
        if not log_dir.is_absolute():
            log_dir = Path.cwd() / log_dir
        log_dir = log_dir.resolve()
        max_files = int(str(config.get("max_log_files") or DEFAULT_MAX_LOG_FILES).strip())

        if not log_dir.exists():
            reporter.log(f"日志目录不存在，跳过清理: {log_dir}")
            return {
                "log_cleanup_dir": str(log_dir),
                "log_cleanup_total": 0,
                "log_cleanup_deleted": 0,
            }
        if not log_dir.is_dir():
            raise RuntimeError(f"日志路径不是目录: {log_dir}")

        candidates = sorted(
            [path for path in log_dir.iterdir() if path.is_file() and self._is_log_file(path)],
            key=self._sort_key,
        )
        total = len(candidates)
        if total <= max_files:
            reporter.log(f"日志数量 {total} 未超过 {max_files}，无需清理")
            return {
                "log_cleanup_dir": str(log_dir),
                "log_cleanup_total": total,
                "log_cleanup_deleted": 0,
            }

        deleted = 0
        for path in candidates[: total - max_files]:
            if stop_event and stop_event.is_set():
                reporter.log("收到停止请求，日志清理中止")
                break
            try:
                path.unlink()
                deleted += 1
                reporter.log(f"已删除旧日志: {path.name}")
            except FileNotFoundError:
                continue
            except OSError as exc:
                reporter.log(f"删除日志失败，已跳过: {path.name} ({exc})")

        reporter.log(f"日志清理完成，原有 {total} 个，删除 {deleted} 个，保留 {total - deleted} 个")
        return {
            "log_cleanup_dir": str(log_dir),
            "log_cleanup_total": total,
            "log_cleanup_deleted": deleted,
        }

    @staticmethod
    def _is_log_file(path: Path) -> bool:
        if path.name == "last_context.json":
            return False
        return path.suffix.lower() in {".log", ".json", ".txt"}

    @staticmethod
    def _sort_key(path: Path) -> tuple[float, str]:
        try:
            return (path.stat().st_mtime, path.name)
        except OSError:
            return (0.0, path.name)
