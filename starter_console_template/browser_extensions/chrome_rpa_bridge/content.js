(function () {
  if (window.__rpaChromeBridgeInstalled) return;
  window.__rpaChromeBridgeInstalled = true;

  const BRIDGE_BASE = "http://127.0.0.1:16880";
  const POLL_INTERVAL_MS = 800;
  const CLIENT_ID_KEY = "__rpaChromeBridgeClientId";
  const IS_TOP_FRAME = window === window.top;

  const ELEMENT_SELECTOR = [
    "button",
    "a",
    "input",
    "textarea",
    "select",
    "[contenteditable='true']",
    "[placeholder]",
    "[role='button']",
    "[aria-label]",
    "[data-testid]",
    "[data-cy]",
    "[data-test-tag]"
  ].join(",");
  const STABLE_SELECTOR_ATTRIBUTES = [
    "name",
    "aria-label",
    "title",
    "type",
    "placeholder",
    "href"
  ];
  const FINDABLE_ATTRIBUTES = new Set([
    "id",
    "name",
    "aria-label",
    "title",
    "type",
    "placeholder",
    "data-testid",
    "data-cy",
    "data-test-tag",
    "href"
  ]);
  const IMPLICIT_ROLES = {
    a: "link",
    button: "button",
    select: "combobox",
    textarea: "textbox"
  };

  function normalizedText(value) {
    return String(value || "").trim().replace(/\s+/g, " ");
  }

  function cssEscape(value) {
    if (window.CSS && CSS.escape) return CSS.escape(String(value));
    return String(value).replace(/["\\]/g, "\\$&");
  }

  function cssAttributeValue(value) {
    return String(value)
      .replace(/\\/g, "\\\\")
      .replace(/"/g, '\\"')
      .replace(/\r/g, "\\d ")
      .replace(/\n/g, "\\a ");
  }

  function attributeSelector(tag, name, value) {
    return `${tag}[${name}="${cssAttributeValue(value)}"]`;
  }

  function visibleRect(el) {
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const style = window.getComputedStyle(el);
    if (style.visibility === "hidden" || style.display === "none") return null;
    return rect;
  }

  function elementRole(el) {
    const explicit = normalizedText(el.getAttribute("role")).toLowerCase();
    if (explicit) return explicit;
    const tag = el.tagName.toLowerCase();
    if (tag === "input") {
      const type = (el.getAttribute("type") || "text").toLowerCase();
      if (["button", "submit", "reset"].includes(type)) return "button";
      if (type === "checkbox") return "checkbox";
      if (type === "radio") return "radio";
      return "textbox";
    }
    return IMPLICIT_ROLES[tag] || "";
  }

  function rootQueryAll(root, selector) {
    try {
      return Array.from(root.querySelectorAll(selector));
    } catch (_error) {
      return [];
    }
  }

  function selectorMatchCount(root, selector) {
    return rootQueryAll(root, selector).length;
  }

  function structuralSelector(el, root) {
    const parts = [];
    let current = el;
    while (current && current.nodeType === 1) {
      const tag = current.tagName.toLowerCase();
      if (current.id) {
        const idSelector = `#${cssEscape(current.id)}`;
        if (selectorMatchCount(root, idSelector) === 1) {
          parts.unshift(idSelector);
          break;
        }
      }
      let segment = tag;
      const parent = current.parentElement;
      if (parent) {
        const siblings = Array.from(parent.children).filter(
          (item) => item.tagName === current.tagName
        );
        if (siblings.length > 1) {
          segment += `:nth-of-type(${siblings.indexOf(current) + 1})`;
        }
      }
      parts.unshift(segment);
      if (!parent || current.parentNode === root) break;
      current = parent;
    }
    return parts.join(" > ");
  }

  function selectorInfo(el, root = document) {
    const tag = el.tagName.toLowerCase();
    const candidates = [];
    if (el.id) {
      candidates.push({ selector: `#${cssEscape(el.id)}`, strategy: "id" });
    }
    for (const name of ["data-testid", "data-cy", "data-test-tag"]) {
      const value = el.getAttribute(name);
      if (value) {
        candidates.push({
          selector: attributeSelector(tag, name, value),
          strategy: name
        });
      }
    }
    for (const name of STABLE_SELECTOR_ATTRIBUTES) {
      const value = el.getAttribute(name);
      if (value) {
        candidates.push({
          selector: attributeSelector(tag, name, value),
          strategy: name
        });
      }
    }
    const stableValues = STABLE_SELECTOR_ATTRIBUTES
      .map((name) => [name, el.getAttribute(name)])
      .filter((item) => item[1]);
    for (let left = 0; left < stableValues.length; left += 1) {
      for (let right = left + 1; right < stableValues.length; right += 1) {
        const [leftName, leftValue] = stableValues[left];
        const [rightName, rightValue] = stableValues[right];
        candidates.push({
          selector:
            `${tag}[${leftName}="${cssAttributeValue(leftValue)}"]` +
            `[${rightName}="${cssAttributeValue(rightValue)}"]`,
          strategy: `${leftName}+${rightName}`
        });
      }
    }

    let firstValid = null;
    for (const candidate of candidates) {
      const matchCount = selectorMatchCount(root, candidate.selector);
      if (!matchCount) continue;
      if (!firstValid) firstValid = { ...candidate, matchCount };
      if (matchCount === 1) return { ...candidate, matchCount };
    }

    const path = structuralSelector(el, root);
    const pathCount = selectorMatchCount(root, path);
    if (pathCount) {
      return {
        selector: path,
        strategy: "structural_path",
        matchCount: pathCount
      };
    }
    return firstValid || {
      selector: tag,
      strategy: "tag_fallback",
      matchCount: selectorMatchCount(root, tag)
    };
  }

  function collectRoots(root = document, shadowPath = [], includeShadow = true, out = []) {
    out.push({ root, shadowPath });
    if (!includeShadow) return out;
    for (const el of rootQueryAll(root, "*")) {
      if (!el.shadowRoot) continue;
      const hostInfo = selectorInfo(el, root);
      collectRoots(
        el.shadowRoot,
        [...shadowPath, hostInfo.selector],
        includeShadow,
        out
      );
    }
    return out;
  }

  function resolveRoot(shadowPath) {
    let root = document;
    for (const hostSelector of Array.isArray(shadowPath) ? shadowPath : []) {
      const host = root.querySelector(hostSelector);
      if (!host) throw new Error(`Shadow host not found: ${hostSelector}`);
      if (!host.shadowRoot) throw new Error(`Shadow root is not open: ${hostSelector}`);
      root = host.shadowRoot;
    }
    return root;
  }

  function findElement(selector, shadowPath = []) {
    if (!selector) throw new Error("Missing selector.");
    const root = resolveRoot(shadowPath);
    const el = root.querySelector(selector);
    if (!el) throw new Error(`Element not found: ${selector}`);
    return { el, root };
  }

  function frameSummary(frameId = IS_TOP_FRAME ? 0 : -1) {
    return {
      frameId,
      parentFrameId: IS_TOP_FRAME ? -1 : null,
      url: location.href
    };
  }

  function elementSummary(el, score = 0, root = document, shadowPath = []) {
    const rect = el.getBoundingClientRect();
    const selector = selectorInfo(el, root);
    return {
      tag: el.tagName.toLowerCase(),
      role: elementRole(el),
      text: normalizedText(el.innerText || el.textContent || "").slice(0, 120),
      aria: el.getAttribute("aria-label"),
      title: el.getAttribute("title"),
      id: el.id || "",
      name: el.getAttribute("name") || "",
      type: el.getAttribute("type") || "",
      testid: el.getAttribute("data-testid"),
      datacy: el.getAttribute("data-cy"),
      testtag: el.getAttribute("data-test-tag"),
      href: el.getAttribute("href"),
      x: Math.round(rect.x),
      y: Math.round(rect.y),
      pageX: Math.round(rect.left + window.scrollX),
      pageY: Math.round(rect.top + window.scrollY),
      w: Math.round(rect.width),
      h: Math.round(rect.height),
      selector: selector.selector,
      selectorHint: selector.selector,
      selectorStrategy: selector.strategy,
      matchCount: selector.matchCount,
      shadowPath: [...shadowPath],
      frame: frameSummary(),
      score,
      html: el.outerHTML.slice(0, 500)
    };
  }

  function searchableTexts(el) {
    return [
      normalizedText(el.innerText || el.textContent || ""),
      normalizedText(el.getAttribute("aria-label")),
      normalizedText(el.getAttribute("title")),
      normalizedText(el.getAttribute("placeholder")),
      normalizedText(el.getAttribute("value"))
    ].filter(Boolean);
  }

  function normalizeScanParams(params) {
    return {
      maxTop: Number(params.maxTop ?? 260),
      offsetTop: Math.max(0, Number(params.offsetTop ?? 0)),
      segmentHeight: Math.max(0, Number(params.segmentHeight ?? 0)),
      limit: Math.max(1, Math.min(1000, Number(params.limit ?? 80))),
      includeShadow: params.includeShadow !== false
    };
  }

  function scanElementsLocal(params) {
    const options = normalizeScanParams(params || {});
    const upperBound = options.segmentHeight > 0
      ? options.offsetTop + options.segmentHeight
      : options.maxTop > 0
        ? options.maxTop
        : Number.POSITIVE_INFINITY;
    const out = [];
    let matchedBeforeLimit = 0;
    for (const rootInfo of collectRoots(document, [], options.includeShadow)) {
      for (const el of rootQueryAll(rootInfo.root, ELEMENT_SELECTOR)) {
        const rect = visibleRect(el);
        if (!rect) continue;
        const pageTop = rect.top + window.scrollY;
        if (pageTop < options.offsetTop || pageTop > upperBound) continue;
        matchedBeforeLimit += 1;
        if (out.length < options.limit) {
          out.push(elementSummary(el, 0, rootInfo.root, rootInfo.shadowPath));
        }
      }
    }
    return {
      elements: out,
      meta: {
        offsetTop: options.offsetTop,
        segmentHeight: options.segmentHeight,
        maxTop: options.maxTop,
        limit: options.limit,
        returned: out.length,
        matched: matchedBeforeLimit,
        hasMore: matchedBeforeLimit > out.length,
        documentHeight: Math.max(
          document.documentElement.scrollHeight,
          document.body ? document.body.scrollHeight : 0
        )
      }
    };
  }

  function validateFindParams(params) {
    const text = normalizedText(params.text);
    const exact = params.exact === true;
    const role = normalizedText(params.role).toLowerCase();
    const tag = normalizedText(params.tag).toLowerCase();
    const attrs = params.attr && typeof params.attr === "object" ? params.attr : {};
    const limit = Math.max(1, Math.min(1000, Number(params.limit ?? 10)));
    if (tag && !/^[a-z][a-z0-9-]*$/.test(tag)) {
      throw new Error(`Invalid tag: ${tag}`);
    }
    for (const name of Object.keys(attrs)) {
      if (!FINDABLE_ATTRIBUTES.has(name)) {
        throw new Error(`Unsupported find attribute: ${name}`);
      }
    }
    if (!text && !role && !tag && !Object.keys(attrs).length) {
      throw new Error("find requires text, role, tag, or attr.");
    }
    return {
      text,
      exact,
      role,
      tag,
      attrs,
      limit,
      includeShadow: params.includeShadow !== false
    };
  }

  function findElementsLocal(params) {
    const options = validateFindParams(params || {});
    const matches = [];
    let documentOrder = 0;
    for (const rootInfo of collectRoots(document, [], options.includeShadow)) {
      const baseSelector = options.tag ||
        (options.text && !options.role && !Object.keys(options.attrs).length
          ? ELEMENT_SELECTOR
          : "*");
      for (const el of rootQueryAll(rootInfo.root, baseSelector)) {
        documentOrder += 1;
        if (!visibleRect(el)) continue;
        const actualRole = elementRole(el);
        if (options.role && actualRole !== options.role) continue;
        if (Object.entries(options.attrs).some(
          ([name, expected]) =>
            String(el.getAttribute(name) || "") !== String(expected ?? "")
        )) {
          continue;
        }

        const texts = searchableTexts(el);
        const exactTextMatch = options.text && texts.some((value) => value === options.text);
        const containsTextMatch = options.text && texts.some(
          (value) => value.includes(options.text)
        );
        if (
          options.text &&
          ((options.exact && !exactTextMatch) || (!options.exact && !containsTextMatch))
        ) {
          continue;
        }

        const selector = selectorInfo(el, rootInfo.root);
        let score = 0;
        if (exactTextMatch) score += 50;
        else if (containsTextMatch) score += 30;
        if (options.role) score += 25;
        if (options.tag) score += 15;
        score += Object.keys(options.attrs).length * 20;
        if (selector.matchCount === 1) score += 15;
        if (["id", "data-testid", "data-cy", "data-test-tag"].includes(selector.strategy)) {
          score += 10;
        }
        matches.push({
          summary: elementSummary(
            el,
            score,
            rootInfo.root,
            rootInfo.shadowPath
          ),
          order: documentOrder
        });
      }
    }
    matches.sort(
      (left, right) =>
        right.summary.score - left.summary.score ||
        left.order - right.order
    );
    return {
      elements: matches.slice(0, options.limit).map((item) => item.summary),
      meta: {
        limit: options.limit,
        matched: matches.length,
        hasMore: matches.length > options.limit
      }
    };
  }

  function attachFrameToResponse(response, frame) {
    if (!response || typeof response !== "object") return response;
    const cloned = { ...response };
    if (Array.isArray(cloned.elements)) {
      cloned.elements = cloned.elements.map((item) => ({ ...item, frame }));
    }
    for (const key of [
      "clicked",
      "hovered",
      "input",
      "highlighted",
      "selected",
      "doubleClicked",
      "contextMenu",
      "waited",
      "keyPressed",
      "scrolled"
    ]) {
      if (cloned[key] && typeof cloned[key] === "object") {
        cloned[key] = { ...cloned[key], frame };
      }
    }
    return cloned;
  }

  function mergeFrameResponses(payload, limit, sortByScore = false) {
    const frames = Array.isArray(payload && payload.frames) ? payload.frames : [];
    const elements = [];
    const frameResults = [];
    let matched = 0;
    let hasMore = false;
    for (const item of frames) {
      if (!item.ok || !item.response) {
        frameResults.push(item);
        continue;
      }
      const response = attachFrameToResponse(item.response, item.frame);
      if (Array.isArray(response.elements)) elements.push(...response.elements);
      if (response.meta) {
        matched += Number(response.meta.matched || 0);
        hasMore = hasMore || Boolean(response.meta.hasMore);
      }
      frameResults.push({ ...item, response });
    }
    if (sortByScore) {
      elements.sort((left, right) => Number(right.score || 0) - Number(left.score || 0));
    }
    const requestedLimit = Math.max(1, Math.min(1000, Number(limit || elements.length || 1)));
    const returnedElements = elements.slice(0, requestedLimit);
    return {
      elements: returnedElements,
      frames: frameResults,
      meta: {
        frameCount: frames.length,
        returned: returnedElements.length,
        matched,
        hasMore: hasMore || elements.length > returnedElements.length
      }
    };
  }

  function runtimeMessage(message) {
    if (
      typeof chrome === "undefined" ||
      !chrome.runtime ||
      !chrome.runtime.sendMessage
    ) {
      return Promise.reject(new Error("Chrome extension runtime is unavailable."));
    }
    return chrome.runtime.sendMessage(message).then((response) => {
      if (response && response.error) throw new Error(response.error);
      return response;
    });
  }

  async function routeAction(action, params, localHandler, allowAllFrames = false) {
    if (params.__localOnly || !IS_TOP_FRAME) return localHandler(params);
    if (allowAllFrames && params.allFrames === true) {
      const payload = await runtimeMessage({
        action: "execute_all_frames",
        commandAction: action,
        params: { ...params, allFrames: false }
      });
      return mergeFrameResponses(
        payload,
        params.limit,
        action === "find_elements"
      );
    }
    const frameId = Number(params.frameId || 0);
    if (frameId > 0) {
      const payload = await runtimeMessage({
        action: "route_frame",
        frameId,
        commandAction: action,
        params
      });
      return attachFrameToResponse(payload.response, payload.frame);
    }
    return localHandler(params);
  }

  function dispatchHover(el) {
    el.scrollIntoView({ block: "center", inline: "center" });
    const rect = el.getBoundingClientRect();
    const eventParams = {
      bubbles: true,
      cancelable: true,
      view: window,
      clientX: Math.round(rect.left + rect.width / 2),
      clientY: Math.round(rect.top + rect.height / 2)
    };
    for (const target of [el, el.parentElement].filter(Boolean)) {
      for (const type of [
        "pointerover",
        "pointerenter",
        "mouseover",
        "mouseenter",
        "mousemove"
      ]) {
        const EventClass =
          type.startsWith("pointer") && window.PointerEvent
            ? PointerEvent
            : MouseEvent;
        target.dispatchEvent(new EventClass(type, eventParams));
      }
    }
  }

  function pointerEventParams(el, extras = {}) {
    const rect = el.getBoundingClientRect();
    return {
      bubbles: true,
      cancelable: true,
      view: window,
      clientX: Math.round(rect.left + rect.width / 2),
      clientY: Math.round(rect.top + rect.height / 2),
      ...extras
    };
  }

  function clickSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    el.scrollIntoView({ block: "center", inline: "center" });
    el.dispatchEvent(new MouseEvent("mouseover", pointerEventParams(el)));
    el.dispatchEvent(new MouseEvent("mousedown", pointerEventParams(el, { button: 0 })));
    el.click();
    el.dispatchEvent(new MouseEvent("mouseup", pointerEventParams(el, { button: 0 })));
    return { clicked: elementSummary(el, 0, root, params.shadowPath) };
  }

  function hoverSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    dispatchHover(el);
    return { hovered: elementSummary(el, 0, root, params.shadowPath) };
  }

  function inputSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    const text = String(params.text ?? "");
    el.scrollIntoView({ block: "center", inline: "center" });
    el.focus();
    const prototype = Object.getPrototypeOf(el);
    const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
    if (descriptor && descriptor.set) descriptor.set.call(el, text);
    else el.value = text;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return { input: elementSummary(el, 0, root, params.shadowPath) };
  }

  function highlightSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    const previous = el.style.outline;
    el.scrollIntoView({ block: "center", inline: "center" });
    el.style.outline = "3px solid #ff3b30";
    setTimeout(() => {
      el.style.outline = previous;
    }, Number(params.duration || 1600));
    return { highlighted: elementSummary(el, 0, root, params.shadowPath) };
  }

  function clickPointLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    el.scrollIntoView({ block: "center", inline: "center" });
    const rect = visibleRect(el);
    if (!rect) throw new Error(`Element is not visible: ${params.selector}`);
    return {
      point: {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
        width: rect.width,
        height: rect.height,
        selector: params.selector,
        shadowPath: Array.isArray(params.shadowPath) ? params.shadowPath : [],
        element: elementSummary(el, 0, root, params.shadowPath)
      }
    };
  }

  async function trustedClickSelector(params) {
    if (!IS_TOP_FRAME) {
      throw new Error("Trusted click must be initiated by the top frame.");
    }
    return runtimeMessage({
      action: "trusted_click",
      selector: params.selector,
      frameId: Number(params.frameId || 0),
      shadowPath: Array.isArray(params.shadowPath) ? params.shadowPath : [],
      timeoutMs: Math.max(0, Number(params.timeoutMs ?? 5000)),
      expectedUrlPrefix: String(params.expectedUrlPrefix || ""),
      clientId: getClientId()
    });
  }

  function scrollLocal(params) {
    const behavior = ["auto", "smooth"].includes(params.behavior)
      ? params.behavior
      : "auto";
    if (params.selector) {
      const { el, root } = findElement(params.selector, params.shadowPath);
      const block = ["start", "center", "end", "nearest"].includes(params.block)
        ? params.block
        : "center";
      el.scrollIntoView({ behavior, block, inline: "nearest" });
      return {
        scrolled: {
          ...elementSummary(el, 0, root, params.shadowPath),
          scrollX: window.scrollX,
          scrollY: window.scrollY
        }
      };
    }
    window.scrollTo({
      left: Number(params.x || 0),
      top: Number(params.y || 0),
      behavior
    });
    return {
      scrolled: {
        scrollX: window.scrollX,
        scrollY: window.scrollY,
        frame: frameSummary()
      }
    };
  }

  function pressKeyLocal(params) {
    const key = String(params.key || "");
    if (!key) throw new Error("Missing key.");
    const target = params.selector
      ? findElement(params.selector, params.shadowPath).el
      : document.activeElement || document.body;
    if (!target) throw new Error("No keyboard target is available.");
    target.focus();
    const eventParams = {
      key,
      code: String(params.code || key),
      bubbles: true,
      cancelable: true,
      ctrlKey: params.ctrl === true,
      altKey: params.alt === true,
      shiftKey: params.shift === true,
      metaKey: params.meta === true
    };
    const accepted = target.dispatchEvent(new KeyboardEvent("keydown", eventParams));
    target.dispatchEvent(new KeyboardEvent("keypress", eventParams));
    target.dispatchEvent(new KeyboardEvent("keyup", eventParams));
    return {
      keyPressed: {
        key,
        code: eventParams.code,
        accepted,
        selector: params.selector || "",
        shadowPath: Array.isArray(params.shadowPath) ? params.shadowPath : [],
        frame: frameSummary()
      }
    };
  }

  function selectOptionLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    if (el.tagName.toLowerCase() !== "select") {
      throw new Error(`Element is not a select: ${params.selector}`);
    }
    const options = Array.from(el.options || []);
    let option = null;
    if (String(params.value || "")) {
      option = options.find((item) => item.value === String(params.value));
    } else if (String(params.label || "")) {
      option = options.find(
        (item) => normalizedText(item.textContent) === normalizedText(params.label)
      );
    } else if (Number(params.index) >= 0) {
      option = options[Number(params.index)] || null;
    }
    if (!option) throw new Error("Select option not found.");
    el.value = option.value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return {
      selected: {
        ...elementSummary(el, 0, root, params.shadowPath),
        selectedValue: option.value,
        selectedLabel: normalizedText(option.textContent),
        selectedIndex: option.index
      }
    };
  }

  function doubleClickSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    el.scrollIntoView({ block: "center", inline: "center" });
    for (let detail = 1; detail <= 2; detail += 1) {
      el.dispatchEvent(new MouseEvent("mousedown", pointerEventParams(el, {
        button: 0,
        buttons: 1,
        detail
      })));
      el.dispatchEvent(new MouseEvent("mouseup", pointerEventParams(el, {
        button: 0,
        buttons: 0,
        detail
      })));
      el.dispatchEvent(new MouseEvent("click", pointerEventParams(el, {
        button: 0,
        buttons: 0,
        detail
      })));
    }
    el.dispatchEvent(new MouseEvent("dblclick", pointerEventParams(el, {
      button: 0,
      buttons: 1,
      detail: 2
    })));
    return { doubleClicked: elementSummary(el, 0, root, params.shadowPath) };
  }

  function contextMenuSelectorLocal(params) {
    const { el, root } = findElement(params.selector, params.shadowPath);
    el.scrollIntoView({ block: "center", inline: "center" });
    el.dispatchEvent(new MouseEvent("contextmenu", pointerEventParams(el, {
      button: 2,
      buttons: 2
    })));
    return { contextMenu: elementSummary(el, 0, root, params.shadowPath) };
  }

  async function waitSelectorLocal(params) {
    const state = String(params.state || "visible").toLowerCase();
    if (!["attached", "visible", "hidden", "detached"].includes(state)) {
      throw new Error(`Unsupported wait state: ${state}`);
    }
    const timeoutMs = Math.max(0, Number(params.timeoutMs ?? 10000));
    const pollMs = Math.max(20, Number(params.pollMs ?? 100));
    const deadline = Date.now() + timeoutMs;
    while (true) {
      let found = null;
      try {
        found = findElement(params.selector, params.shadowPath);
      } catch (_error) {
        found = null;
      }
      const visible = found ? Boolean(visibleRect(found.el)) : false;
      const satisfied =
        (state === "attached" && found) ||
        (state === "visible" && visible) ||
        (state === "hidden" && (!found || !visible)) ||
        (state === "detached" && !found);
      if (satisfied) {
        return {
          waited: found
            ? {
                ...elementSummary(found.el, 0, found.root, params.shadowPath),
                state
              }
            : {
                selector: params.selector,
                shadowPath: Array.isArray(params.shadowPath) ? params.shadowPath : [],
                state,
                frame: frameSummary()
              }
        };
      }
      if (Date.now() >= deadline) {
        throw new Error(`Timeout waiting for ${params.selector} to be ${state}.`);
      }
      await new Promise((resolve) => setTimeout(resolve, pollMs));
    }
  }

  function findElementByText(params) {
    const text = normalizedText(params.text);
    if (!text) throw new Error("Missing text.");
    const selector = params.selector || [
      "button",
      "a",
      "li",
      "span",
      "div",
      "[role='button']",
      "[class*='menu']",
      "[class*='dropdown']"
    ].join(",");
    const exact = params.exact !== false;
    const matches = [];
    for (const el of document.querySelectorAll(selector)) {
      const rect = visibleRect(el);
      if (!rect) continue;
      const value = normalizedText(el.innerText || el.textContent || "");
      if ((exact && value === text) || (!exact && value.includes(text))) {
        matches.push({ el, area: rect.width * rect.height });
      }
    }
    if (!matches.length) throw new Error(`Element text not found: ${text}`);
    matches.sort((left, right) => left.area - right.area);
    return matches[0].el;
  }

  function hoverTextLocal(params) {
    const el = findElementByText(params);
    dispatchHover(el);
    return { hovered: elementSummary(el) };
  }

  function clickTextLocal(params) {
    const el = findElementByText(params);
    dispatchHover(el);
    el.dispatchEvent(new MouseEvent("mousedown", pointerEventParams(el, { button: 0 })));
    el.click();
    el.dispatchEvent(new MouseEvent("mouseup", pointerEventParams(el, { button: 0 })));
    return { clicked: elementSummary(el) };
  }

  const COMMAND_HANDLERS = {
    get_state: () => ({
      url: location.href,
      title: document.title,
      readyState: document.readyState,
      frame: frameSummary()
    }),
    scan_elements: (params) => routeAction(
      "scan_elements",
      params,
      scanElementsLocal,
      true
    ),
    find_elements: (params) => routeAction(
      "find_elements",
      params,
      findElementsLocal,
      true
    ),
    click_selector: (params) => routeAction(
      "click_selector",
      params,
      clickSelectorLocal
    ),
    trusted_click_selector: (params) => trustedClickSelector(params),
    hover_selector: (params) => routeAction(
      "hover_selector",
      params,
      hoverSelectorLocal
    ),
    hover_text: (params) => hoverTextLocal(params),
    click_text: (params) => clickTextLocal(params),
    input_selector: (params) => routeAction(
      "input_selector",
      params,
      inputSelectorLocal
    ),
    highlight_selector: (params) => routeAction(
      "highlight_selector",
      params,
      highlightSelectorLocal
    ),
    wait_selector: (params) => routeAction(
      "wait_selector",
      params,
      waitSelectorLocal
    ),
    scroll: (params) => routeAction("scroll", params, scrollLocal),
    press_key: (params) => routeAction("press_key", params, pressKeyLocal),
    select_option: (params) => routeAction(
      "select_option",
      params,
      selectOptionLocal
    ),
    double_click_selector: (params) => routeAction(
      "double_click_selector",
      params,
      doubleClickSelectorLocal
    ),
    context_menu_selector: (params) => routeAction(
      "context_menu_selector",
      params,
      contextMenuSelectorLocal
    ),
    get_click_point: (params) => clickPointLocal(params)
  };

  function executeLocalCommand(action, params) {
    const handler = COMMAND_HANDLERS[action];
    if (!handler) throw new Error(`Unsupported action: ${action}`);
    return handler(params || {});
  }

  window.__rpaChromeBridgeTestApi = {
    collectRoots,
    elementRole,
    elementSummary,
    findElements: (params) => findElementsLocal(params).elements,
    findElementsLocal,
    resolveRoot,
    scanElements: (params) => scanElementsLocal(params).elements,
    scanElementsLocal,
    selectorInfo,
    executeLocalCommand
  };

  async function postBridgeResult(result) {
    await fetch(`${BRIDGE_BASE}/api/results`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(result)
    });
  }

  function getClientId() {
    let id = localStorage.getItem(CLIENT_ID_KEY);
    if (!id) {
      id = `content_bridge_${crypto.randomUUID()}`;
      localStorage.setItem(CLIENT_ID_KEY, id);
    }
    return id;
  }

  let polling = false;
  async function pollBridge() {
    if (!IS_TOP_FRAME || polling) return;
    if (location.protocol === "chrome:" || location.protocol === "edge:") return;
    polling = true;
    const clientId = getClientId();
    try {
      const response = await fetch(
        `${BRIDGE_BASE}/api/commands?client_id=${encodeURIComponent(clientId)}` +
        `&url=${encodeURIComponent(location.href)}` +
        `&title=${encodeURIComponent(document.title)}`
      );
      if (!response.ok) return;
      const payload = await response.json();
      const commands = Array.isArray(payload.commands) ? payload.commands : [];
      for (const command of commands) {
        if (command.action === "trusted_click_selector") {
          runtimeMessage({
            action: "trusted_click",
            ...(command.params || {}),
            commandId: command.id,
            clientId
          }).catch(() => {
            // The background reports success or failure directly to the bridge.
          });
          continue;
        }
        const result = {
          client_id: clientId,
          command_id: command.id,
          ok: false,
          data: null,
          error: "",
          source: "content_script"
        };
        try {
          result.data = {
            tabUrl: location.href,
            tabTitle: document.title,
            response: await Promise.resolve(
              executeLocalCommand(command.action, command.params || {})
            )
          };
          result.ok = true;
        } catch (error) {
          result.error = String(error && error.message ? error.message : error);
        }
        await postBridgeResult(result);
      }
    } catch (_error) {
      // The local bridge may be offline. Keep polling quietly.
    } finally {
      polling = false;
    }
  }

  if (IS_TOP_FRAME) {
    setInterval(pollBridge, POLL_INTERVAL_MS);
    pollBridge();
  }

  if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
    chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
      if (message.action === "ping") {
        sendResponse({ ok: true });
        return;
      }
      if (message.action === "execute_frame_command") {
        Promise.resolve(
          executeLocalCommand(message.commandAction, message.params || {})
        )
          .then((response) => sendResponse(response))
          .catch((error) => sendResponse({
            error: String(error && error.message ? error.message : error)
          }));
        return true;
      }
      Promise.resolve(executeLocalCommand(message.action, message.params || {}))
        .then((response) => sendResponse(response))
        .catch((error) => sendResponse({
          error: String(error && error.message ? error.message : error)
        }));
      return true;
    });
  }
})();
