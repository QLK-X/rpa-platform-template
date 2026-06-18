"""Contract and browser behavior tests for the Chrome extension bridge."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs

import pytest


PLATFORM_ROOT = Path(__file__).resolve().parents[1]
if str(PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(PLATFORM_ROOT))

from core.chrome_bridge import ChromeBridgeClient
from tools import chrome_rpa_bridge_server as bridge_server


EXTENSION_ROOT = PLATFORM_ROOT / "browser_extensions" / "chrome_rpa_bridge"
PROTOCOL_PATH = EXTENSION_ROOT / "bridge_protocol.json"
CONTENT_PATH = EXTENSION_ROOT / "content.js"
BACKGROUND_PATH = EXTENSION_ROOT / "background.js"
MANIFEST_PATH = EXTENSION_ROOT / "manifest.json"
FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "chrome_bridge_find.html"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def available_browser() -> Path | None:
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe",
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]
    return next((path for path in candidates if path.exists()), None)


def test_protocol_is_shared_by_server_extension_and_client() -> None:
    actions = load_protocol()["actions"]
    content = CONTENT_PATH.read_text(encoding="utf-8")

    assert bridge_server.ACTION_PROTOCOL == actions
    for public_action, definition in actions.items():
        command = definition["command"]
        client_method = definition["client_method"]
        assert re.search(rf"^\s{{4}}{re.escape(command)}\s*:", content, re.MULTILINE), (
            f"content.js does not implement protocol command {command!r} "
            f"for action {public_action!r}"
        )
        assert hasattr(ChromeBridgeClient, client_method), (
            f"ChromeBridgeClient is missing {client_method!r} "
            f"for action {public_action!r}"
        )


def test_extension_injects_all_frames_and_background_routes_commands() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    content_script = manifest["content_scripts"][0]
    background = BACKGROUND_PATH.read_text(encoding="utf-8")

    assert content_script["all_frames"] is True
    assert content_script["match_about_blank"] is True
    assert "webNavigation" in manifest["permissions"]
    assert "debugger" in manifest["permissions"]
    assert "execute_all_frames" in background
    assert "route_frame" in background
    assert "chrome.webNavigation.getAllFrames" in background
    assert "chrome.tabs.sendMessage" in background


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_background_routes_and_aggregates_frame_commands() -> None:
    background = BACKGROUND_PATH.read_text(encoding="utf-8")
    script = f"""
const assert = require("assert");
let messageListener = null;
global.chrome = {{
  storage: {{
    local: {{
      get: async () => ({{}}),
      set: async () => undefined
    }}
  }},
  runtime: {{
    onInstalled: {{ addListener: () => undefined }},
    onMessage: {{ addListener: (listener) => {{ messageListener = listener; }} }}
  }},
  tabs: {{
    sendMessage: async (_tabId, message, options) => {{
      if (options.frameId === 3 && message.commandAction === "click_selector") {{
        return {{ clicked: {{ selector: "#inside-frame" }} }};
      }}
      return {{ elements: [{{ selector: `#frame-${{options.frameId}}` }}] }};
    }}
  }},
  webNavigation: {{
    getFrame: async () => ({{
      parentFrameId: 0,
      url: "https://frame.test/"
    }}),
    getAllFrames: (_options, callback) => callback([
      {{ frameId: 0, parentFrameId: -1, url: "https://top.test/" }},
      {{ frameId: 3, parentFrameId: 0, url: "https://frame.test/" }}
    ])
  }}
}};
eval({json.dumps(background)});

function invoke(message) {{
  return new Promise((resolve, reject) => {{
    const keepChannel = messageListener(message, {{ tab: {{ id: 9 }} }}, resolve);
    if (!keepChannel) reject(new Error("Message channel was not kept open."));
    setTimeout(() => reject(new Error("Timed out waiting for response.")), 1000);
  }});
}}

(async () => {{
  const routed = await invoke({{
    action: "route_frame",
    frameId: 3,
    commandAction: "click_selector",
    params: {{ selector: "#inside-frame" }}
  }});
  assert.strictEqual(routed.frame.frameId, 3);
  assert.strictEqual(routed.frame.parentFrameId, 0);
  assert.strictEqual(routed.frame.url, "https://frame.test/");
  assert.strictEqual(routed.response.clicked.selector, "#inside-frame");

  const allFrames = await invoke({{
    action: "execute_all_frames",
    commandAction: "scan_elements",
    params: {{ maxTop: 0 }}
  }});
  assert.strictEqual(allFrames.frames.length, 2);
  assert.deepStrictEqual(
    allFrames.frames.map((item) => item.frame.frameId),
    [0, 3]
  );
  console.log("frame routing ok");
}})().catch((error) => {{
  console.error(error);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    assert "frame routing ok" in completed.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_background_dispatches_trusted_click_with_iframe_offset() -> None:
    background = BACKGROUND_PATH.read_text(encoding="utf-8")
    script = f"""
const assert = require("assert");
let messageListener = null;
const debuggerCalls = [];
global.fetch = async () => ({{
  ok: true,
  json: async () => ({{active_clients: {{}}, client_meta: {{}}}})
}});
global.chrome = {{
  storage: {{
    local: {{
      get: async () => ({{}}),
      set: async () => undefined
    }}
  }},
  runtime: {{
    lastError: null,
    onInstalled: {{ addListener: () => undefined }},
    onMessage: {{ addListener: (listener) => {{ messageListener = listener; }} }}
  }},
  tabs: {{
    sendMessage: async (_tabId, message, options) => {{
      assert.strictEqual(options.frameId, 3);
      assert.strictEqual(message.commandAction, "get_click_point");
      return {{
        point: {{
          x: 10,
          y: 20,
          element: {{selector: "#inside-frame"}}
        }}
      }};
    }},
    query: async () => ([{{
      id: 9,
      windowId: 1,
      active: true,
      url: "https://top.test/",
      title: "Top"
    }}])
  }},
  webNavigation: {{
    getAllFrames: (_options, callback) => callback([
      {{ frameId: 0, parentFrameId: -1, url: "https://top.test/" }},
      {{ frameId: 3, parentFrameId: 0, url: "https://frame.test/" }}
    ]),
    getFrame: async () => ({{
      parentFrameId: 0,
      url: "https://frame.test/"
    }})
  }},
  debugger: {{
    attach: (_target, _version, callback) => callback(),
    detach: (_target, callback) => callback(),
    sendCommand: (_target, method, params, callback) => {{
      debuggerCalls.push([method, params]);
      if (method === "Page.getFrameTree") {{
        callback({{
          frameTree: {{
            frame: {{id: "cdp-top", url: "https://top.test/"}},
            childFrames: [{{
              frame: {{
                id: "cdp-child",
                parentId: "cdp-top",
                url: "https://frame.test/"
              }}
            }}]
          }}
        }});
        return;
      }}
      if (method === "DOM.getFrameOwner") {{
        callback({{backendNodeId: 77}});
        return;
      }}
      if (method === "DOM.getBoxModel") {{
        callback({{
          model: {{
            content: [100, 200, 400, 200, 400, 500, 100, 500]
          }}
        }});
        return;
      }}
      callback({{}});
    }}
  }}
}};
eval({json.dumps(background)});

function invoke(message) {{
  return new Promise((resolve, reject) => {{
    const keepChannel = messageListener(message, {{ tab: {{ id: 9 }} }}, resolve);
    if (!keepChannel) reject(new Error("Message channel was not kept open."));
    setTimeout(() => reject(new Error("Timed out waiting for response.")), 1000);
  }});
}}

(async () => {{
  const result = await invoke({{
    action: "trusted_click",
    selector: "#inside-frame",
    frameId: 3,
    shadowPath: [],
    timeoutMs: 0,
    expectedUrlPrefix: ""
  }});
  assert.strictEqual(result.dispatched, true);
  assert.strictEqual(result.point.topX, 110);
  assert.strictEqual(result.point.topY, 220);
  assert.deepStrictEqual(result.point.frameChain, [0, 3]);
  const mouseEvents = debuggerCalls.filter(
    ([method]) => method === "Input.dispatchMouseEvent"
  );
  assert.strictEqual(mouseEvents.length, 3);
  assert.deepStrictEqual(
    mouseEvents.map(([_method, params]) => params.type),
    ["mouseMoved", "mousePressed", "mouseReleased"]
  );
  assert.strictEqual(mouseEvents[1][1].x, 110);
  assert.strictEqual(mouseEvents[1][1].y, 220);
  console.log("trusted click ok");
}})().catch((error) => {{
  console.error(error);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    assert "trusted click ok" in completed.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_trusted_click_waits_for_reused_target_client_registration() -> None:
    background = BACKGROUND_PATH.read_text(encoding="utf-8")
    script = f"""
const assert = require("assert");
let messageListener = null;
let statusCalls = 0;
let tabCalls = 0;
const sourceUrl = "https://saaserp-pos.yibainetwork.com/#/home_page";
const targetUrl = "https://salecentersaas.yibainetwork.com/#/message_center";
global.fetch = async () => {{
  statusCalls += 1;
  const targetReady = statusCalls >= 3;
  return {{
    ok: true,
    json: async () => ({{
      clients: {{source_client: 1, target_client: 1}},
      active_clients: {{source_client: 1, target_client: 1}},
      client_meta: {{
        source_client: {{url: sourceUrl, title: "浜胯繄鍟嗘埛绯荤粺", seen_at: 1}},
        target_client: {{
          url: targetReady ? targetUrl : "https://old.example.test/",
          title: targetReady ? "SaaS鍒婄櫥绯荤粺" : "Old",
          seen_at: targetReady ? 3 : 1
        }}
      }}
    }})
  }};
}};
global.chrome = {{
  storage: {{
    local: {{
      get: async () => ({{}}),
      set: async () => undefined
    }}
  }},
  runtime: {{
    lastError: null,
    onInstalled: {{addListener: () => undefined}},
    onMessage: {{addListener: (listener) => {{messageListener = listener;}}}}
  }},
  tabs: {{
    sendMessage: async () => ({{
      point: {{x: 20, y: 30, element: {{selector: "#publish"}}}}
    }}),
    query: async () => {{
      tabCalls += 1;
      return [
        {{id: 9, windowId: 1, active: tabCalls === 1, url: sourceUrl, title: "浜胯繄鍟嗘埛绯荤粺"}},
        {{
          id: 10,
          windowId: 1,
          active: tabCalls > 1,
          url: tabCalls > 1 ? targetUrl : "https://old.example.test/",
          title: tabCalls > 1 ? "SaaS鍒婄櫥绯荤粺" : "Old"
        }}
      ];
    }}
  }},
  webNavigation: {{
    getAllFrames: (_options, callback) => callback([
      {{frameId: 0, parentFrameId: -1, url: sourceUrl}}
    ]),
    getFrame: async () => ({{parentFrameId: -1, url: sourceUrl}})
  }},
  debugger: {{
    attach: (_target, _version, callback) => callback(),
    detach: (_target, callback) => callback(),
    sendCommand: (_target, _method, _params, callback) => callback({{}})
  }}
}};
eval({json.dumps(background)});

function invoke(message) {{
  return new Promise((resolve, reject) => {{
    const keepChannel = messageListener(message, {{tab: {{id: 9}}}}, resolve);
    if (!keepChannel) reject(new Error("Message channel was not kept open."));
    setTimeout(() => reject(new Error("Timed out waiting for response.")), 3000);
  }});
}}

(async () => {{
  const result = await invoke({{
    action: "trusted_click",
    selector: "#publish",
    frameId: 0,
    shadowPath: [],
    timeoutMs: 500,
    expectedUrlPrefix: "https://salecentersaas.yibainetwork.com/",
    clientId: "source_client"
  }});
  assert.strictEqual(result.newClientId, "target_client");
  assert.strictEqual(result.newClientUrl, targetUrl);
  assert.strictEqual(result.clientMatchStrategy, "expected_url_prefix");
  assert.strictEqual(result.clientNewlyRegistered, false);
  assert.strictEqual(result.expectedUrlReached, true);
  assert.ok(statusCalls >= 3);
  console.log("trusted click target client ok");
}})().catch((error) => {{
  console.error(error);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    assert "trusted click target client ok" in completed.stdout


def test_server_builds_all_commands_from_protocol() -> None:
    protocol = load_protocol()

    for public_action, definition in protocol["actions"].items():
        command = bridge_server.build_protocol_command(
            public_action,
            {},
            client_id=f"client_{public_action}",
        )
        assert command["action"] == definition["command"]
        assert command["params"] == {
            name: param["default"]
            for name, param in definition.get("params", {}).items()
        }

    input_command = bridge_server.build_protocol_command(
        "input",
        parse_qs("selector=%23search-box&text=Beijing"),
        client_id="client_input_values",
    )
    assert input_command["action"] == "input_selector"
    assert input_command["params"] == {
        "selector": "#search-box",
        "text": "Beijing",
        "frameId": 0,
        "shadowPath": [],
    }

    find_command = bridge_server.build_protocol_command(
        "find",
        parse_qs(
            "text=Export&exact=true&role=button"
            "&attr=%7B%22aria-label%22%3A%22Export%22%7D&limit=5"
        ),
        client_id="client_find_values",
    )
    assert find_command["action"] == "find_elements"
    assert find_command["params"] == {
        "text": "Export",
        "exact": True,
        "role": "button",
        "tag": "",
        "attr": {"aria-label": "Export"},
        "limit": 5,
        "allFrames": False,
        "includeShadow": True,
    }


def test_python_client_find_elements_serializes_filters(monkeypatch) -> None:
    client = ChromeBridgeClient(client_id="test_client")
    captured = {}

    def fake_run(action, params, **_kwargs):
        captured.update({"action": action, "params": params})
        return {
            "data": {
                "response": {
                    "elements": [
                        {
                            "selector": "#export",
                            "matchCount": 1,
                        }
                    ]
                }
            }
        }

    monkeypatch.setattr(client, "_run_with_params", fake_run)

    elements = client.find_elements(
        text="Export",
        exact=True,
        role="button",
        tag="button",
        attrs={"aria-label": "Export"},
        limit=5,
    )

    assert captured["action"] == "find"
    assert captured["params"] == {
        "text": "Export",
        "exact": "true",
        "role": "button",
        "tag": "button",
        "attr": '{"aria-label": "Export"}',
        "limit": "5",
        "allFrames": "false",
        "includeShadow": "true",
    }
    assert elements[0]["matchCount"] == 1


def test_python_client_serializes_advanced_actions(monkeypatch) -> None:
    client = ChromeBridgeClient(client_id="test_client")
    captured = []

    def fake_run(action, params, **kwargs):
        captured.append((action, params, kwargs))
        return {"data": {"response": {}}}

    monkeypatch.setattr(client, "_run_with_params", fake_run)

    client.wait_selector(
        "#ready",
        state="attached",
        timeout_ms=2500,
        frame_id=7,
        shadow_path=["#host"],
    )
    client.scroll(selector="#bottom", frame_id=7, shadow_path=["#host"])
    client.press_key("Enter", selector="#search", ctrl=True)
    client.select_option("#country", value="uk")
    client.double_click_selector("#row")
    client.context_menu_selector("#row")
    client.trusted_click_selector(
        "#external-system",
        timeout_ms=4000,
        expected_url_prefix="https://target.test/",
    )

    assert captured[0][:2] == (
        "wait_selector",
        {
            "selector": "#ready",
            "frameId": "7",
            "shadowPath": '["#host"]',
            "state": "attached",
            "timeoutMs": "2500",
            "pollMs": "100",
        },
    )
    assert captured[0][2]["timeout"] >= 3.5
    assert captured[1][0] == "scroll"
    assert captured[2][0] == "press_key"
    assert captured[2][1]["ctrl"] == "true"
    assert captured[3][0] == "select"
    assert captured[4][0] == "dblclick"
    assert captured[5][0] == "contextmenu"
    assert captured[6][0] == "trusted_click"
    assert captured[6][1]["expectedUrlPrefix"] == "https://target.test/"
    assert captured[6][2]["timeout"] >= 14


def build_page(temp_dir: str):
    from DrissionPage import ChromiumOptions, ChromiumPage

    options = ChromiumOptions()
    options.set_browser_path(str(available_browser()))
    options.set_user_data_path(str(Path(temp_dir) / "browser_profile"))
    options.headless(True)
    options.set_argument("--no-first-run")
    options.set_argument("--disable-default-apps")
    return ChromiumPage(options)


@pytest.mark.skipif(available_browser() is None, reason="Chrome or Edge is not installed")
def test_find_and_existing_actions_on_real_test_page() -> None:
    content_script = CONTENT_PATH.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        page = build_page(temp_dir)
        try:
            page.get(FIXTURE_PATH.resolve().as_uri())
            page.run_js(content_script)

            state = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "get_state",
  {}
);
"""
            )
            assert state["title"] == "Chrome Bridge Find Fixture"
            assert state["readyState"] == "complete"

            exact = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.findElements({
  text: "Export report",
  exact: true,
  role: "button",
  limit: 10
});
"""
            )
            assert len(exact) == 1
            assert exact[0]["selector"] == "#unique-export"
            assert exact[0]["matchCount"] == 1

            duplicates = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.findElements({
  text: "Duplicate action",
  exact: true,
  role: "button",
  limit: 10
});
"""
            )
            assert len(duplicates) == 2
            assert all(item["matchCount"] == 1 for item in duplicates)
            assert duplicates[0]["selector"] != duplicates[1]["selector"]

            by_role = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.findElements({
  role: "button",
  attr: {"data-testid": "custom-action"},
  limit: 10
});
"""
            )
            assert len(by_role) == 1
            assert by_role[0]["selector"] == 'div[data-testid="custom-action"]'

            by_tag = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.findElements({
  tag: "a",
  attr: {"data-cy": "reports-link"},
  limit: 10
});
"""
            )
            assert len(by_tag) == 1
            assert by_tag[0]["matchCount"] == 1

            page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "highlight_selector",
  {selector: "#search-box", duration: 5000}
);
"""
            )
            outline = page.run_js(
                'return document.querySelector("#search-box").style.outline;'
            )
            assert "solid" in outline

            page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "input_selector",
  {selector: "#search-box", text: "Beijing12345"}
);
"""
            )
            assert page.run_js(
                'return document.querySelector("#search-box").value;'
            ) == "Beijing12345"

            page.run_js(
                """
return (async () => {
  await window.__rpaChromeBridgeTestApi.executeLocalCommand(
    "hover_selector",
    {selector: "#unique-export"}
  );
  await window.__rpaChromeBridgeTestApi.executeLocalCommand(
    "click_selector",
    {selector: "#unique-export"}
  );
})();
"""
            )
            assert page.run_js("return document.body.dataset.hovered;") == "yes"
            assert page.run_js("return document.body.dataset.clicked;") == "yes"

            scan = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "scan_elements",
  {maxTop: 2000, limit: 80}
).then((result) => result.elements);
"""
            )
            assert any(item["selector"] == "#search-box" for item in scan)
            assert all(item["matchCount"] >= 1 for item in scan)
        finally:
            page.quit()


@pytest.mark.skipif(available_browser() is None, reason="Chrome or Edge is not installed")
def test_advanced_actions_full_scan_shadow_and_frame_local_execution() -> None:
    content_script = CONTENT_PATH.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        page = build_page(temp_dir)
        try:
            page.get(FIXTURE_PATH.resolve().as_uri())
            page.run_js(content_script)

            full_scan = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "scan_elements",
  {maxTop: 0, offsetTop: 0, segmentHeight: 0, limit: 200}
);
"""
            )
            assert any(
                item["selector"] == "#bottom-action"
                for item in full_scan["elements"]
            )
            assert full_scan["meta"]["documentHeight"] > 1800

            first_segment = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "scan_elements",
  {maxTop: 0, offsetTop: 0, segmentHeight: 600, limit: 200}
);
"""
            )
            assert not any(
                item["selector"] == "#bottom-action"
                for item in first_segment["elements"]
            )

            shadow = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.findElements({
  text: "Shadow action",
  exact: true,
  includeShadow: true,
  limit: 10
});
"""
            )
            assert len(shadow) == 1
            assert shadow[0]["selector"] == "#shadow-action"
            assert shadow[0]["shadowPath"] == ["#shadow-host"]
            page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "highlight_selector",
  {
    selector: "#shadow-action",
    shadowPath: ["#shadow-host"],
    duration: 5000
  }
);
"""
            )
            assert "solid" in page.run_js(
                """
return document.querySelector("#shadow-host")
  .shadowRoot.querySelector("#shadow-action").style.outline;
"""
            )

            selected = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "select_option",
  {selector: "#country-select", value: "uk"}
);
"""
            )
            assert selected["selected"]["selectedLabel"] == "United Kingdom"
            assert page.run_js("return document.body.dataset.selected;") == "uk"

            page.run_js(
                """
return (async () => {
  await window.__rpaChromeBridgeTestApi.executeLocalCommand(
    "press_key",
    {selector: "#event-target", key: "Enter", code: "Enter"}
  );
  await window.__rpaChromeBridgeTestApi.executeLocalCommand(
    "double_click_selector",
    {selector: "#event-target"}
  );
  await window.__rpaChromeBridgeTestApi.executeLocalCommand(
    "context_menu_selector",
    {selector: "#event-target"}
  );
})();
"""
            )
            assert page.run_js("return document.body.dataset.key;") == "Enter"
            assert page.run_js(
                "return document.body.dataset.doubleClicked;"
            ) == "yes"
            assert page.run_js(
                "return document.body.dataset.contextMenu;"
            ) == "yes"

            click_point = page.run_js(
                """
const rect = document.querySelector("#event-target").getBoundingClientRect();
return {
  x: rect.left + rect.width / 2,
  y: rect.top + rect.height / 2
};
"""
            )
            page._run_cdp(
                "Input.dispatchMouseEvent",
                type="mousePressed",
                x=click_point["x"],
                y=click_point["y"],
                button="left",
                buttons=1,
                clickCount=1,
            )
            page._run_cdp(
                "Input.dispatchMouseEvent",
                type="mouseReleased",
                x=click_point["x"],
                y=click_point["y"],
                button="left",
                buttons=0,
                clickCount=1,
            )
            assert page.run_js(
                "return document.body.dataset.trustedClick;"
            ) == "true"

            waited = page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "wait_selector",
  {selector: "#delayed-action", state: "visible", timeoutMs: 3000, pollMs: 25}
);
"""
            )
            assert waited["waited"]["selector"] == "#delayed-action"

            page.run_js(
                """
return window.__rpaChromeBridgeTestApi.executeLocalCommand(
  "scroll",
  {selector: "#bottom-action", behavior: "auto", block: "center"}
);
"""
            )
            assert page.run_js("return window.scrollY;") > 0

            frame_ready = page.run_js(
                """
return Boolean(
  document.querySelector("#child-frame").contentDocument &&
  document.querySelector("#child-frame").contentDocument.querySelector("#frame-button")
);
"""
            )
            assert frame_ready is True
            page.run_js(
                f"""
const frameWindow = document.querySelector("#child-frame").contentWindow;
frameWindow.eval({json.dumps(content_script)});
return true;
"""
            )
            frame_scan = page.run_js(
                """
const frameWindow = document.querySelector("#child-frame").contentWindow;
return frameWindow.__rpaChromeBridgeTestApi.scanElements({
  maxTop: 0,
  limit: 20
});
"""
            )
            assert any(item["selector"] == "#frame-button" for item in frame_scan)
        finally:
            page.quit()

