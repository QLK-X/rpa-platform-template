"""Shared Amazon Seller Central top navigation and hamburger menu helpers."""

import time


class SellerCentralNavigation:
    """Reusable navigation helpers for Seller Central pages."""

    _NAV_HAMBURGER = '[data-test-tag="hamburger-menu"]'
    _NAV_ACCOUNT_SWITCHER = '[data-test-tag="dropdown-account-switcher-container"]'
    _MENU_SIDEBAR_OPEN = '[data-test-tag="menu__sidebar"].menu__sidebar--open'
    _HAMBURGER_BUTTON = ".menu__hamburger-button"

    def __init__(self, tab):
        self._tab = tab

    def open_hamburger_menu(self) -> None:
        """Open the left hamburger navigation menu."""
        self._run_js_retry(
            f"""
            const host = document.querySelector({self._js_str(self._NAV_HAMBURGER)});
            if (!host) throw new Error("hamburger menu not found");
            const sr = host.shadowRoot;
            if (sr && sr.querySelector({self._js_str(self._MENU_SIDEBAR_OPEN)})) return;
            const button = sr && sr.querySelector({self._js_str(self._HAMBURGER_BUTTON)});
            const target = button || host;
            for (const type of ["pointerdown", "mousedown", "mouseup", "click"]) {{
              target.dispatchEvent(new MouseEvent(type, {{
                bubbles: true,
                composed: true,
                view: window,
                clientX: 24,
                clientY: 24,
              }}));
            }}
            """
        )
        self.wait_until_menu_open()

    def get_menu_link_info(self, section_test_tag: str, link_test_tag: str) -> dict:
        """Return evidence for a second-level hamburger menu link."""
        self.wait_for_menu_link(section_test_tag, link_test_tag)
        return self._run_js_retry(
            f"""
            const sr = getSellerCentralMenuShadowRoot();
            if (!sr) return {{}};
            activateSellerCentralMenuSection(sr, {self._js_str(section_test_tag)});
            const link = sr.querySelector({self._data_test_tag_selector(link_test_tag)});
            if (!link) return {{}};
            return {{
              href: link.href || link.getAttribute("href") || "",
              text: (link.innerText || link.textContent || "").replace(/\\s+/g, " ").trim(),
              testTag: link.getAttribute("data-test-tag") || "",
              html: link.outerHTML.replace(/\\s+/g, " ").slice(0, 1000),
            }};

            function getSellerCentralMenuShadowRoot() {{
              const host = document.querySelector({self._js_str(self._NAV_HAMBURGER)});
              return host && host.shadowRoot;
            }}
            function activateSellerCentralMenuSection(sr, testTag) {{
              const section = sr.querySelector(`[data-test-tag="${{testTag}}"]`);
              if (!section) return;
              section.dispatchEvent(new MouseEvent("mouseover", {{bubbles: true, composed: true, view: window}}));
              section.dispatchEvent(new MouseEvent("mouseenter", {{bubbles: true, composed: true, view: window}}));
              section.click();
            }}
            """
        ) or {}

    def click_menu_link(self, section_test_tag: str, link_test_tag: str) -> None:
        """Click a second-level hamburger menu link by stable data-test-tag values."""
        self.open_hamburger_menu()
        self.wait_for_menu_link(section_test_tag, link_test_tag)
        self._run_js_retry(
            f"""
            const sr = getSellerCentralMenuShadowRoot();
            if (!sr) throw new Error("hamburger shadow root not found");
            activateSellerCentralMenuSection(sr, {self._js_str(section_test_tag)});
            const link = sr.querySelector({self._data_test_tag_selector(link_test_tag)});
            if (!link) throw new Error("menu link not found: {link_test_tag}");
            link.click();

            function getSellerCentralMenuShadowRoot() {{
              const host = document.querySelector({self._js_str(self._NAV_HAMBURGER)});
              return host && host.shadowRoot;
            }}
            function activateSellerCentralMenuSection(sr, testTag) {{
              const section = sr.querySelector(`[data-test-tag="${{testTag}}"]`);
              if (!section) return;
              section.dispatchEvent(new MouseEvent("mouseover", {{bubbles: true, composed: true, view: window}}));
              section.dispatchEvent(new MouseEvent("mouseenter", {{bubbles: true, composed: true, view: window}}));
              section.click();
            }}
            """
        )

    def wait_for_menu_link(
        self, section_test_tag: str, link_test_tag: str, timeout: float = 8.0
    ) -> None:
        """Wait until a second-level menu link has been lazy-loaded."""
        end_at = time.time() + timeout
        while time.time() < end_at:
            try:
                found = self._run_js_retry(
                    f"""
                    const host = document.querySelector({self._js_str(self._NAV_HAMBURGER)});
                    const sr = host && host.shadowRoot;
                    if (!sr) return false;
                    const section = sr.querySelector({self._data_test_tag_selector(section_test_tag)});
                    if (section) {{
                      section.dispatchEvent(new MouseEvent("mouseover", {{bubbles: true, composed: true, view: window}}));
                      section.dispatchEvent(new MouseEvent("mouseenter", {{bubbles: true, composed: true, view: window}}));
                      section.click();
                    }}
                    return !!sr.querySelector({self._data_test_tag_selector(link_test_tag)});
                    """,
                    timeout=2.0,
                )
            except Exception as exc:
                if not self._is_refresh_error(exc):
                    raise
                found = False
            if found:
                return
            time.sleep(0.2)
        raise RuntimeError(f"未等到菜单入口: {section_test_tag} > {link_test_tag}")

    def wait_until_menu_open(self, timeout: float = 5.0) -> None:
        end_at = time.time() + timeout
        while time.time() < end_at:
            try:
                opened = self._run_js_retry(
                    f"""
                    const host = document.querySelector({self._js_str(self._NAV_HAMBURGER)});
                    const sr = host && host.shadowRoot;
                    return !!(sr && sr.querySelector({self._js_str(self._MENU_SIDEBAR_OPEN)}));
                    """,
                    timeout=2.0,
                )
            except Exception as exc:
                if not self._is_refresh_error(exc):
                    raise
                opened = False
            if opened:
                return
            time.sleep(0.2)
        raise RuntimeError("左侧菜单未能打开")

    def get_header_state(self) -> dict:
        """Read store/site text from the stable account switcher container."""
        return self._run_js_retry(
            f"""
            const el = document.querySelector({self._js_str(self._NAV_ACCOUNT_SWITCHER)});
            const storeEl = el && el.querySelector(".dropdown-account-switcher-header-label-global");
            const siteEl = el && el.querySelector(".dropdown-account-switcher-header-label-regional");
            const store = (storeEl && (storeEl.innerText || storeEl.textContent) || "").replace(/\\s+/g, " ").trim();
            const site = (siteEl && (siteEl.innerText || siteEl.textContent) || "").replace(/\\s+/g, " ").trim();
            const raw = (el && (el.innerText || el.textContent) || "").trim();
            const lines = raw.split("\\n").map(v => v.trim()).filter(Boolean);
            return {{
              store: store || lines[0] || "",
              site: site || lines[1] || "",
              raw: raw,
            }};
            """
        ) or {}

    def _run_js_retry(self, script: str, *args, timeout: float = 10.0):
        end_at = time.time() + timeout
        last_exc = None
        while time.time() < end_at:
            try:
                return self._tab.run_js(script, *args)
            except Exception as exc:
                last_exc = exc
                if not self._is_refresh_error(exc):
                    raise
                time.sleep(0.5)
        raise last_exc

    @staticmethod
    def _is_refresh_error(exc: Exception) -> bool:
        text = str(exc)
        return (
            "ContextLostError" in text
            or "页面被刷新" in text
            or "page has been refreshed" in text.lower()
            or "Cannot find context" in text
        )

    @staticmethod
    def _data_test_tag_selector(value: str) -> str:
        return repr(f'[data-test-tag="{value}"]')

    @staticmethod
    def _js_str(value: str) -> str:
        return repr(value)
