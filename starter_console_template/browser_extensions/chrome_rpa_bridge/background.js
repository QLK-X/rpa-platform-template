const BRIDGE_BASE = "http://127.0.0.1:16880";
let clientId = null;

async function getClientId() {
  if (clientId) return clientId;
  const saved = await chrome.storage.local.get(["clientId"]);
  if (saved.clientId) {
    clientId = saved.clientId;
    return clientId;
  }
  clientId = `chrome_bridge_${crypto.randomUUID()}`;
  await chrome.storage.local.set({ clientId });
  return clientId;
}

chrome.runtime.onInstalled.addListener(() => {
  getClientId();
});

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function postBridgeResult(result) {
  const response = await fetch(`${BRIDGE_BASE}/api/results`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(result)
  });
  if (!response.ok) {
    throw new Error(`Bridge result upload failed: HTTP ${response.status}`);
  }
}

function sendToFrame(tabId, frameId, action, params) {
  return chrome.tabs.sendMessage(
    tabId,
    {
      action: "execute_frame_command",
      commandAction: action,
      params: { ...(params || {}), __localOnly: true }
    },
    { frameId }
  ).then((response) => {
    if (response && response.error) throw new Error(response.error);
    return response;
  });
}

function getAllFrames(tabId) {
  return new Promise((resolve) => {
    chrome.webNavigation.getAllFrames({ tabId }, (frames) => resolve(frames || []));
  });
}

function debuggerAttach(target) {
  return new Promise((resolve, reject) => {
    chrome.debugger.attach(target, "1.3", () => {
      const error = chrome.runtime.lastError;
      if (error) reject(new Error(error.message));
      else resolve();
    });
  });
}

function debuggerDetach(target) {
  return new Promise((resolve) => {
    chrome.debugger.detach(target, () => resolve());
  });
}

function debuggerCommand(target, method, params = {}) {
  return new Promise((resolve, reject) => {
    chrome.debugger.sendCommand(target, method, params, (response) => {
      const error = chrome.runtime.lastError;
      if (error) reject(new Error(`${method}: ${error.message}`));
      else resolve(response || {});
    });
  });
}

function flattenCdpFrameTree(node, parentId = null, out = []) {
  if (!node || !node.frame) return out;
  out.push({
    id: node.frame.id,
    parentId,
    url: node.frame.url || ""
  });
  for (const child of node.childFrames || []) {
    flattenCdpFrameTree(child, node.frame.id, out);
  }
  return out;
}

function normalizedFrameUrl(url) {
  return String(url || "").replace(/#.*$/, "");
}

function extensionFrameChain(frames, targetFrameId) {
  const byId = new Map(frames.map((frame) => [Number(frame.frameId), frame]));
  const chain = [];
  let current = byId.get(Number(targetFrameId));
  while (current) {
    chain.unshift(current);
    if (Number(current.parentFrameId) < 0) break;
    current = byId.get(Number(current.parentFrameId));
  }
  if (!chain.length || Number(chain[0].frameId) !== 0) {
    throw new Error(`Unable to build frame chain for frameId=${targetFrameId}`);
  }
  return chain;
}

function resolveCdpFrameChain(extensionChain, cdpFrames) {
  const cdpByParent = new Map();
  for (const frame of cdpFrames) {
    const key = frame.parentId || "__root__";
    if (!cdpByParent.has(key)) cdpByParent.set(key, []);
    cdpByParent.get(key).push(frame);
  }
  const roots = cdpByParent.get("__root__") || [];
  if (roots.length !== 1) throw new Error("Unable to resolve the top CDP frame.");
  const resolved = [roots[0]];
  for (const extensionFrame of extensionChain.slice(1)) {
    const parent = resolved[resolved.length - 1];
    const children = cdpByParent.get(parent.id) || [];
    const expectedUrl = normalizedFrameUrl(extensionFrame.url);
    const matches = children.filter(
      (frame) => normalizedFrameUrl(frame.url) === expectedUrl
    );
    if (matches.length !== 1) {
      throw new Error(
        `Unable to uniquely map frameId=${extensionFrame.frameId} to CDP ` +
        `(url=${extensionFrame.url}, candidates=${matches.length}).`
      );
    }
    resolved.push(matches[0]);
  }
  return resolved;
}

async function frameViewportOffset(target, tabId, frameId) {
  if (!frameId) return { x: 0, y: 0, frameChain: [0] };
  const extensionFrames = await getAllFrames(tabId);
  const extensionChain = extensionFrameChain(extensionFrames, frameId);
  const frameTree = await debuggerCommand(target, "Page.getFrameTree");
  const cdpFrames = flattenCdpFrameTree(frameTree.frameTree);
  const cdpChain = resolveCdpFrameChain(extensionChain, cdpFrames);
  let x = 0;
  let y = 0;
  for (const frame of cdpChain.slice(1)) {
    const owner = await debuggerCommand(target, "DOM.getFrameOwner", {
      frameId: frame.id
    });
    const box = await debuggerCommand(target, "DOM.getBoxModel", {
      backendNodeId: owner.backendNodeId
    });
    const content = box.model && box.model.content;
    if (!Array.isArray(content) || content.length < 2) {
      throw new Error(`Unable to read iframe box model for CDP frame ${frame.id}`);
    }
    x += Number(content[0] || 0);
    y += Number(content[1] || 0);
  }
  return {
    x,
    y,
    frameChain: extensionChain.map((frame) => Number(frame.frameId))
  };
}

async function tabSnapshot() {
  const tabs = await chrome.tabs.query({});
  return tabs.map((tab) => ({
    id: tab.id,
    windowId: tab.windowId,
    active: Boolean(tab.active),
    url: tab.url || "",
    title: tab.title || ""
  }));
}

async function bridgeClientForUrls(
  urls,
  excludedClientId = "",
  expectedUrlPrefix = "",
  clientsBeforeClick = []
) {
  try {
    const response = await fetch(`${BRIDGE_BASE}/api/status`);
    if (!response.ok) return null;
    const payload = await response.json();
    const active = payload.active_clients || {};
    const metadata = payload.client_meta || {};
    const previousClients = new Set(clientsBeforeClick || []);
    const normalizedUrls = new Set(
      urls.filter(Boolean).map((url) => normalizedFrameUrl(url))
    );
    const matches = Object.entries(metadata)
      .map(([id, meta]) => {
        const url = String((meta && meta.url) || "");
        const exactUrl = normalizedUrls.has(normalizedFrameUrl(url));
        const expectedPrefix = Boolean(
          expectedUrlPrefix && url.startsWith(expectedUrlPrefix)
        );
        return {
          id,
          url,
          title: String((meta && meta.title) || ""),
          seenAt: Number((meta && meta.seen_at) || active[id] || 0),
          exactUrl,
          expectedPrefix,
          newlyRegistered: !previousClients.has(id)
        };
      })
      .filter((candidate) =>
        candidate.id !== excludedClientId &&
        Object.prototype.hasOwnProperty.call(active, candidate.id) &&
        (candidate.exactUrl || candidate.expectedPrefix)
      )
      .sort((left, right) =>
        Number(right.expectedPrefix) - Number(left.expectedPrefix) ||
        Number(right.newlyRegistered) - Number(left.newlyRegistered) ||
        Number(right.exactUrl) - Number(left.exactUrl) ||
        right.seenAt - left.seenAt
      );
    if (!matches.length) return null;
    const match = matches[0];
    return {
      clientId: match.id,
      url: match.url,
      title: match.title,
      strategy: match.expectedPrefix
        ? "expected_url_prefix"
        : "tab_url",
      newlyRegistered: match.newlyRegistered
    };
  } catch (_error) {
    return null;
  }
}

function tabStateChanged(beforeTab, afterTab, newTabs) {
  return Boolean(
    !afterTab ||
    afterTab.url !== beforeTab.url ||
    afterTab.title !== beforeTab.title ||
    newTabs.length
  );
}

function expectedUrlReached(expectedPrefix, afterTab, newTabs) {
  if (!expectedPrefix) return false;
  return [afterTab, ...newTabs]
    .filter(Boolean)
    .some((tab) => String(tab.url || "").startsWith(expectedPrefix));
}

async function trustedClick(tabId, message) {
  const frameId = Math.max(0, Number(message.frameId || 0));
  const timeoutMs = Math.max(0, Number(message.timeoutMs ?? 5000));
  const beforeTabs = await tabSnapshot();
  const beforeTab = beforeTabs.find((tab) => tab.id === tabId);
  if (!beforeTab) throw new Error(`Chrome tab not found: ${tabId}`);
  let clientsBeforeClick = [];
  try {
    const response = await fetch(`${BRIDGE_BASE}/api/status`);
    if (response.ok) {
      const payload = await response.json();
      clientsBeforeClick = Object.keys(payload.clients || {});
    }
  } catch (_error) {
    clientsBeforeClick = [];
  }

  const pointResponse = await sendToFrame(tabId, frameId, "get_click_point", {
    selector: message.selector,
    shadowPath: message.shadowPath || []
  });
  const localPoint = pointResponse && pointResponse.point;
  if (!localPoint) throw new Error("Target frame did not return a click point.");

  const target = { tabId };
  let attached = false;
  let viewportOffset = { x: 0, y: 0, frameChain: [0] };
  const clickPoint = {
    x: Number(localPoint.x || 0),
    y: Number(localPoint.y || 0)
  };
  try {
    await debuggerAttach(target);
    attached = true;
    await debuggerCommand(target, "Page.enable");
    await debuggerCommand(target, "DOM.enable");
    viewportOffset = await frameViewportOffset(target, tabId, frameId);
    clickPoint.x += viewportOffset.x;
    clickPoint.y += viewportOffset.y;
    await debuggerCommand(target, "Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x: clickPoint.x,
      y: clickPoint.y
    });
    await debuggerCommand(target, "Input.dispatchMouseEvent", {
      type: "mousePressed",
      x: clickPoint.x,
      y: clickPoint.y,
      button: "left",
      buttons: 1,
      clickCount: 1
    });
    await debuggerCommand(target, "Input.dispatchMouseEvent", {
      type: "mouseReleased",
      x: clickPoint.x,
      y: clickPoint.y,
      button: "left",
      buttons: 0,
      clickCount: 1
    });
  } finally {
    if (attached) await debuggerDetach(target);
  }

  const deadline = Date.now() + timeoutMs;
  let afterTabs = await tabSnapshot();
  let afterTab = afterTabs.find((tab) => tab.id === tabId) || null;
  let newTabs = afterTabs.filter(
    (tab) => !beforeTabs.some((before) => before.id === tab.id)
  );
  let changedTabs = [];
  while (
    Date.now() < deadline &&
    !tabStateChanged(beforeTab, afterTab, newTabs) &&
    !expectedUrlReached(message.expectedUrlPrefix, afterTab, newTabs)
  ) {
    await delay(100);
    afterTabs = await tabSnapshot();
    afterTab = afterTabs.find((tab) => tab.id === tabId) || null;
    newTabs = afterTabs.filter(
      (tab) => !beforeTabs.some((before) => before.id === tab.id)
    );
  }

  let clientMatch = null;
  const clientRegistrationTimeoutMs = Math.max(
    8000,
    Math.min(15000, timeoutMs)
  );
  const clientDeadline = Date.now() + clientRegistrationTimeoutMs;
  while (!clientMatch && Date.now() < clientDeadline) {
    afterTabs = await tabSnapshot();
    afterTab = afterTabs.find((tab) => tab.id === tabId) || null;
    newTabs = afterTabs.filter(
      (tab) => !beforeTabs.some((before) => before.id === tab.id)
    );
    const beforeById = new Map(beforeTabs.map((tab) => [tab.id, tab]));
    changedTabs = afterTabs.filter((tab) => {
      const before = beforeById.get(tab.id);
      return before && (tab.url !== before.url || tab.title !== before.title);
    });
    const expectedTabs = String(message.expectedUrlPrefix || "")
      ? afterTabs.filter((tab) =>
          String(tab.url || "").startsWith(String(message.expectedUrlPrefix))
        )
      : [];
    const candidateUrls = Array.from(
      new Set(
        [...expectedTabs, ...newTabs, ...changedTabs]
          .map((tab) => String(tab.url || ""))
          .filter(Boolean)
      )
    );
    if (!candidateUrls.length && !String(message.expectedUrlPrefix || "")) {
      break;
    }
    clientMatch = await bridgeClientForUrls(
      candidateUrls,
      String(message.clientId || ""),
      String(message.expectedUrlPrefix || ""),
      clientsBeforeClick
    );
    if (!clientMatch) await delay(100);
  }

  const stateChanged =
    tabStateChanged(beforeTab, afterTab, newTabs) ||
    changedTabs.length > 0;
  const reachedExpectedUrl =
    expectedUrlReached(
      String(message.expectedUrlPrefix || ""),
      afterTab,
      [...newTabs, ...changedTabs]
    ) ||
    Boolean(
      clientMatch &&
      message.expectedUrlPrefix &&
      String(clientMatch.url || "").startsWith(
        String(message.expectedUrlPrefix)
      )
    );
  return {
    dispatched: true,
    stateChanged,
    expectedUrlReached: reachedExpectedUrl,
    before: beforeTab,
    after: afterTab,
    newTabs,
    changedTabs,
    newClientId: clientMatch ? clientMatch.clientId : "",
    newClientUrl: clientMatch ? clientMatch.url : "",
    newClientTitle: clientMatch ? clientMatch.title : "",
    clientMatchStrategy: clientMatch ? clientMatch.strategy : "",
    clientNewlyRegistered: clientMatch
      ? clientMatch.newlyRegistered
      : false,
    clientRegistrationWaitMs:
      clientRegistrationTimeoutMs -
      Math.max(0, clientDeadline - Date.now()),
    point: {
      localX: Number(localPoint.x || 0),
      localY: Number(localPoint.y || 0),
      topX: clickPoint.x,
      topY: clickPoint.y,
      frameId,
      frameChain: viewportOffset.frameChain,
      shadowPath: message.shadowPath || []
    },
    element: localPoint.element || null
  };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (
    !message ||
    !["route_frame", "execute_all_frames", "trusted_click"].includes(message.action)
  ) {
    return;
  }
  const tabId = sender.tab && sender.tab.id;
  if (typeof tabId !== "number") {
    sendResponse({ error: "Unable to resolve the current Chrome tab." });
    return;
  }

  if (message.action === "trusted_click") {
    trustedClick(tabId, message)
      .then(async (response) => {
        if (message.commandId) {
          await postBridgeResult({
            client_id: String(message.clientId || ""),
            command_id: String(message.commandId),
            ok: true,
            data: {
              tabUrl: response.after ? response.after.url : "",
              tabTitle: response.after ? response.after.title : "",
              response
            },
            error: "",
            source: "extension_background"
          });
        }
        sendResponse(response);
      })
      .catch(async (error) => {
        const errorText = String(error && error.message ? error.message : error);
        if (message.commandId) {
          try {
            await postBridgeResult({
              client_id: String(message.clientId || ""),
              command_id: String(message.commandId),
              ok: false,
              data: null,
              error: errorText,
              source: "extension_background"
            });
          } catch (_uploadError) {
            // The bridge may have stopped while the browser action was running.
          }
        }
        sendResponse({ error: errorText });
      });
    return true;
  }

  if (message.action === "route_frame") {
    const frameId = Number(message.frameId);
    Promise.all([
      sendToFrame(tabId, frameId, message.commandAction, message.params),
      chrome.webNavigation.getFrame({ tabId, frameId })
    ])
      .then(([response, frame]) => sendResponse({
        frame: {
          frameId,
          parentFrameId: frame ? frame.parentFrameId : null,
          url: frame ? frame.url || "" : ""
        },
        response
      }))
      .catch((error) => sendResponse({
        error: String(error && error.message ? error.message : error)
      }));
    return true;
  }

  chrome.webNavigation.getAllFrames({ tabId }, async (frames) => {
    const results = await Promise.all((frames || []).map(async (frame) => {
      try {
        const response = await sendToFrame(
          tabId,
          frame.frameId,
          message.commandAction,
          message.params
        );
        return {
          ok: true,
          frame: {
            frameId: frame.frameId,
            parentFrameId: frame.parentFrameId,
            url: frame.url || ""
          },
          response
        };
      } catch (error) {
        return {
          ok: false,
          frame: {
            frameId: frame.frameId,
            parentFrameId: frame.parentFrameId,
            url: frame.url || ""
          },
          error: String(error && error.message ? error.message : error)
        };
      }
    }));
    sendResponse({ frames: results });
  });
  return true;
});
