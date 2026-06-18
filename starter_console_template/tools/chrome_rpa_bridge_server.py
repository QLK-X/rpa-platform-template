r"""Minimal local bridge server for the Chrome RPA Bridge extension.

Run from starter_console_template:
    ..\venv\Scripts\python.exe tools\chrome_rpa_bridge_server.py
"""

from __future__ import annotations

import json
import argparse
import threading
import time
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from urllib.parse import parse_qs, urlparse


HOST = "127.0.0.1"
PORT = 16880
ACTIVE_CLIENT_MAX_AGE = 120
PROTOCOL_PATH = (
    Path(__file__).resolve().parents[1]
    / "browser_extensions"
    / "chrome_rpa_bridge"
    / "bridge_protocol.json"
)


def load_protocol(path: Path = PROTOCOL_PATH) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    actions = payload.get("actions")
    if not isinstance(actions, dict) or not actions:
        raise RuntimeError(f"Chrome bridge protocol has no actions: {path}")
    return payload


PROTOCOL = load_protocol()
ACTION_PROTOCOL = PROTOCOL["actions"]


@dataclass
class BridgeState:
    commands: Queue = field(default_factory=Queue)
    targeted_commands: dict[str, Queue] = field(default_factory=dict)
    results: dict[str, dict] = field(default_factory=dict)
    clients: dict[str, float] = field(default_factory=dict)
    client_meta: dict[str, dict] = field(default_factory=dict)


STATE = BridgeState()


def active_clients(max_age: float = ACTIVE_CLIENT_MAX_AGE) -> dict[str, float]:
    now = time.time()
    return {
        client_id: seen_at
        for client_id, seen_at in STATE.clients.items()
        if now - float(seen_at) <= max_age
    }


def new_command(
    action: str,
    params: dict | None = None,
    tab_id: int | None = None,
    client_id: str | None = None,
) -> dict:
    command = {
        "id": "cmd_" + uuid.uuid4().hex[:10],
        "action": action,
        "params": params or {},
    }
    if tab_id is not None:
        command["tabId"] = tab_id
    if client_id:
        command["client_id"] = client_id
        queue = STATE.targeted_commands.setdefault(client_id, Queue())
        queue.put(command)
    else:
        STATE.commands.put(command)
    return command


def wait_result(command_id: str, timeout: float = 10) -> dict | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if command_id in STATE.results:
            return STATE.results.pop(command_id)
        time.sleep(0.1)
    return None


def parse_protocol_value(raw: str | None, definition: dict):
    value_type = str(definition.get("type") or "string")
    default = definition.get("default")
    if raw is None or raw == "":
        return default
    if value_type == "int":
        return int(raw)
    if value_type == "bool":
        return str(raw).strip().lower() not in {"0", "false", "no", "off"}
    if value_type in {"json", "object"}:
        value = json.loads(raw)
        if value_type == "object" and not isinstance(value, dict):
            raise ValueError("JSON action parameter must be an object")
        return value
    return str(raw)


def build_protocol_command(
    action_text: str,
    query: dict[str, list[str]],
    client_id: str | None = None,
) -> dict:
    definition = ACTION_PROTOCOL.get(action_text)
    if not isinstance(definition, dict):
        raise KeyError(action_text)
    command_name = str(definition.get("command") or "").strip()
    if not command_name:
        raise ValueError(f"Protocol action has no command: {action_text}")
    params = {}
    for name, param_definition in (definition.get("params") or {}).items():
        values = query.get(name)
        raw = values[0] if values else None
        params[name] = parse_protocol_value(raw, param_definition)
    return new_command(command_name, params, client_id=client_id)


class BridgeHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.write_cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/run":
            self.handle_run(parsed)
            return
        if parsed.path == "/api/commands":
            self.handle_commands(parsed)
            return
        if parsed.path == "/api/status":
            self.write_json({
                "ok": True,
                "queued": STATE.commands.qsize(),
                "clients": STATE.clients,
                "active_clients": active_clients(),
                "client_meta": STATE.client_meta,
                "active_client_max_age": ACTIVE_CLIENT_MAX_AGE,
            })
            return
        self.write_json({"ok": False, "error": "not found"}, status=404)

    def handle_run(self, parsed):
        query = parse_qs(parsed.query)
        action_text = str((query.get("action") or [""])[0]).lower()
        client_id = str((query.get("client_id") or [""])[0]).strip() or None
        timeout = float((query.get("timeout") or ["10"])[0] or "10")
        active = active_clients()
        if client_id and client_id not in active:
            self.write_json({
                "ok": False,
                "error": "target client is not active; refresh the target page",
                "target_client_id": client_id,
                "active_clients": active,
            }, status=503)
            return
        if not client_id and not active:
            self.write_json({
                "ok": False,
                "error": "no active extension client; refresh the target page",
                "clients": STATE.clients,
                "active_clients": active,
            }, status=503)
            return
        try:
            command = build_protocol_command(action_text, query, client_id=client_id)
        except KeyError:
            self.write_json({"ok": False, "error": "unsupported action"}, status=400)
            return
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            self.write_json(
                {"ok": False, "error": f"invalid action parameters: {exc}"},
                status=400,
            )
            return

        result = wait_result(command["id"], timeout=timeout)
        if result is None:
            self.write_json({
                "ok": False,
                "error": "no result received",
                "command_id": command["id"],
                "queued": STATE.commands.qsize(),
                "target_client_id": client_id or "",
                "clients": STATE.clients,
            }, status=504)
            return
        self.write_json({"ok": True, "result": result})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/results":
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or "0"))
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self.write_json({"ok": False, "error": "invalid json"}, status=400)
                return
            command_id = str(payload.get("command_id") or "")
            if command_id:
                STATE.results[command_id] = payload
            self.write_json({"ok": True})
            return
        self.write_json({"ok": False, "error": "not found"}, status=404)

    def handle_commands(self, parsed):
        query = parse_qs(parsed.query)
        client_id = str((query.get("client_id") or ["unknown"])[0])
        STATE.clients[client_id] = time.time()
        STATE.client_meta[client_id] = {
            "url": str((query.get("url") or [""])[0]),
            "title": str((query.get("title") or [""])[0]),
            "seen_at": STATE.clients[client_id],
        }
        commands = []
        targeted = STATE.targeted_commands.get(client_id)
        while targeted is not None and not targeted.empty() and len(commands) < 8:
            commands.append(targeted.get())
        while not STATE.commands.empty() and len(commands) < 8:
            commands.append(STATE.commands.get())
        self.write_json({"ok": True, "commands": commands})

    def write_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.write_cors_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def write_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def log_message(self, _format, *_args):
        return


def start_server(port: int | None = None) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((HOST, int(port or PORT)), BridgeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def demo_loop():
    print(f"Chrome RPA Bridge server: http://{HOST}:{PORT}")
    print("Commands: state | scan | status | quit")
    while True:
        text = input("> ").strip().lower()
        if text in {"quit", "exit"}:
            return
        if text == "state":
            command = new_command("get_state")
        elif text == "scan":
            command = new_command("scan_elements", {"maxTop": 260, "limit": 30})
        elif text == "status":
            print(json.dumps({
                "queued": STATE.commands.qsize(),
                "clients": STATE.clients,
            }, ensure_ascii=False, indent=2))
            continue
        else:
            print("unknown command")
            continue
        result = wait_result(command["id"], timeout=10)
        if result is None:
            print("No result received. 请确认：插件已启用、目标页面已刷新、当前打开的是普通网页。")
            continue
        print(json.dumps(result, ensure_ascii=False, indent=2))


def serve_forever(port: int | None = None):
    server = start_server(port)
    print(f"Chrome RPA Bridge server: http://{HOST}:{int(port or PORT)}")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="Run without interactive stdin.")
    parser.add_argument("--port", type=int, default=PORT, help="Local bridge HTTP port.")
    args = parser.parse_args()
    if args.serve:
        serve_forever(args.port)
    else:
        start_server(args.port)
        demo_loop()
