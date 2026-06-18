"""Reusable Seller Central marketplace switching page object."""

from __future__ import annotations

import random
import time


SITE_OPTIONS = {
    "US": {"name": "United States", "aliases": ["United States", "美国", "美國"]},
    "UK": {"name": "United Kingdom", "aliases": ["United Kingdom", "UK", "英国", "英國"]},
    "DE": {"name": "Germany", "aliases": ["Germany", "Deutschland", "德国", "德國"]},
    "FR": {"name": "France", "aliases": ["France", "法国", "法國"]},
    "IT": {"name": "Italy", "aliases": ["Italy", "Italia", "意大利"]},
    "ES": {"name": "Spain", "aliases": ["Spain", "España", "西班牙"]},
    "NL": {"name": "Netherlands", "aliases": ["Netherlands", "Nederland", "荷兰", "荷蘭"]},
    "SE": {"name": "Sweden", "aliases": ["Sweden", "Sverige", "瑞典"]},
    "PL": {"name": "Poland", "aliases": ["Poland", "Polska", "波兰", "波蘭"]},
    "BE": {"name": "Belgium", "aliases": ["Belgium", "België", "Belgique", "比利时", "比利時"]},
    "BR": {"name": "Brazil", "aliases": ["Brazil", "Brasil", "巴西"]},
    "MX": {"name": "Mexico", "aliases": ["Mexico", "México", "墨西哥"]},
    "CA": {"name": "Canada", "aliases": ["Canada", "加拿大"]},
    "JP": {"name": "Japan", "aliases": ["Japan", "日本"]},
    "AU": {"name": "Australia", "aliases": ["Australia", "澳大利亚", "澳大利亞", "澳洲"]},
}


class SiteSwitcherPage:
    """Page object for Seller Central language and marketplace switching."""

    _LANG_TRIGGER = ".flyoutTriggerWrap"
    _LANG_ICON = ".locale-icon-wrapper"
    _LANG_LIST_BODY = ".locale-list-body"
    _LANG_ITEM = ".locale-list-item"
    _LANG_EN = '[data-test-tag="locale-list-item-en_US"]'

    _SITE_HEADER = ".dropdown-account-switcher-header"
    _SITE_CURRENT = ".dropdown-account-switcher-header-label-regional-child"
    _SITE_SEE_ALL = ".dropdown-account-switcher-list-see-all"

    _ACCOUNT_LABEL = ".full-page-account-switcher-account-label"
    _CONFIRM_SELECTION = 'kat-button[data-test="confirm-selection"]'

    _AUTH_CONTINUE = "input#continue"
    _AUTH_SIGN_IN = "input#signInSubmit"
    _AUTH_MFA = 'input[name="mfaSubmit"]'
    _AUTH_MFA_ALT = "input#auth-signin-button"

    _T_SHORT = 5
    _T_NORMAL = 15

    def __init__(self, tab, stop_event=None):
        self._tab = tab
        self._stop_event = stop_event

    def switch_to_site(
        self,
        target_site: str,
        home_url: str = "",
        ensure_english: bool = False,
        timeout: float = 150,
    ) -> str:
        """Switch to target marketplace and return final URL."""
        target_code = normalize_site_code(target_site)
        if home_url:
            self.go_to_home(home_url)

        if ensure_english:
            self.ensure_english()

        current_code = self.get_current_site_code()
        if current_code == target_code:
            return self._tab.url

        self.open_site_switch_page()
        self.choose_site(target_code)
        self.confirm_selection()

        done = self.wait_for_site_switch_result(target_code, timeout=timeout)
        if not done:
            raise TimeoutError(f"站点切换超时，未确认切换到 {target_code}")

        if ensure_english:
            try:
                self.ensure_english()
            except Exception:
                pass
        return self._tab.url

    def go_to_home(self, home_url: str) -> None:
        """Open Seller Central home page before switching marketplace."""
        try:
            self._tab.set.auto_handle_alert(True, accept=True)
        except Exception:
            pass
        try:
            self._run_js_retry(
                "window.onbeforeunload = null;"
                "window.onunload = null;"
                "window.onpagehide = null;"
            )
        except Exception:
            pass
        self._tab.get(home_url)
        self._sleep(3)
        try:
            self._tab.handle_alert(accept=True, timeout=0.5)
        except Exception:
            pass

    def get_current_language(self) -> str:
        icon = self._tab.ele(f"css:{self._LANG_ICON}", timeout=self._T_SHORT)
        return (icon.text or "").strip()

    def ensure_english(self) -> bool:
        language = self.get_current_language()
        if language.upper().startswith("EN"):
            return False

        trigger = self._find_language_trigger()
        trigger.hover()
        try:
            trigger.run_js(
                "this.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));"
                "this.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));"
            )
        except Exception:
            pass
        trigger.click()
        self._sleep(2)

        english = self._find_english_language_option()
        english.click()
        self._sleep(3)
        return True

    def get_current_site_text(self) -> str:
        elem = self._tab.ele(f"css:{self._SITE_CURRENT}", timeout=self._T_NORMAL)
        return (elem.text or "").strip()

    def get_current_site_code(self) -> str:
        return site_text_to_code(self.get_current_site_text())

    def open_site_switch_page(self) -> None:
        header = self._tab.ele(f"css:{self._SITE_HEADER}", timeout=self._T_NORMAL)
        header.click()
        self._sleep(2)

        see_all = self._tab.ele(f"css:{self._SITE_SEE_ALL}", timeout=self._T_NORMAL)
        see_all.click()
        self._sleep(4)

    def choose_site(self, target_code: str) -> None:
        code = normalize_site_code(target_code)
        aliases = SITE_OPTIONS[code]["aliases"]
        labels = self._tab.eles(f"css:{self._ACCOUNT_LABEL}", timeout=self._T_NORMAL)
        if not labels:
            raise RuntimeError(f"未找到站点选项，selector={self._ACCOUNT_LABEL}")

        for label in labels:
            text = (label.text or "").strip()
            if any(text.casefold() == alias.casefold() for alias in aliases):
                self._click_account_label(label)
                self._sleep(1)
                return

        visible = [(label.text or "").strip() for label in labels]
        raise RuntimeError(f"未找到目标站点 {code}，当前可见站点={visible[:20]}")

    def confirm_selection(self) -> None:
        btn = self._tab.ele(f"css:{self._CONFIRM_SELECTION}", timeout=self._T_NORMAL)
        btn.click()
        self._sleep(5)

    def wait_for_site_switch_result(self, target_code: str, timeout: float = 150) -> bool:
        code = normalize_site_code(target_code)
        deadline = time.time() + timeout
        verification_steps = (
            (self._AUTH_CONTINUE, 1.5),
            (self._AUTH_SIGN_IN, 1.5),
            (self._AUTH_MFA, 2),
            (self._AUTH_MFA_ALT, 2),
        )

        while time.time() < deadline:
            if self._is_current_site(code, timeout=0.5):
                return True

            for selector, wait_after in verification_steps:
                if self._click_if_present(selector, wait_after=wait_after, timeout=0.2):
                    break

            self._sleep(0.5)
        return False

    def _find_language_trigger(self):
        deadline = time.time() + self._T_SHORT
        while time.time() < deadline:
            try:
                icons = self._tab.eles(f"css:{self._LANG_ICON}")
            except Exception:
                icons = []
            for icon in icons:
                trigger = self._ancestor_by_class(icon, "flyoutTriggerWrap", max_depth=5)
                if trigger is not None:
                    return trigger
            self._sleep(0.3)
        raise RuntimeError(f"定位语言入口失败: {self._LANG_ICON} -> {self._LANG_TRIGGER}")

    def _find_english_language_option(self):
        deadline = time.time() + self._T_NORMAL
        while time.time() < deadline:
            try:
                bodies = self._tab.eles(f"css:{self._LANG_LIST_BODY}")
            except Exception:
                bodies = []
            if bodies:
                break
            self._sleep(0.3)
        else:
            raise RuntimeError(f"等待语言选择弹窗失败: {self._LANG_LIST_BODY}")

        deadline = time.time() + 3
        while time.time() < deadline:
            try:
                english_options = self._tab.eles(f"css:{self._LANG_EN}")
            except Exception:
                english_options = []
            if english_options:
                return english_options[0]
            self._sleep(0.3)

        items = self._tab.eles(f"css:{self._LANG_ITEM}")
        for item in items:
            text = (item.text or "").strip()
            if "English" in text or "United States (en-US)" in text:
                return item
        visible = [(item.text or "").strip() for item in items]
        raise RuntimeError(f"定位英文语言选项失败，当前可见语言={visible[:10]}")

    def _click_if_present(self, selector: str, wait_after: float, timeout: float = 1) -> bool:
        deadline = time.time() + timeout
        elem = None
        while time.time() < deadline:
            try:
                candidate = self._tab.ele(f"css:{selector}", timeout=0.1)
            except Exception:
                candidate = None
            if candidate:
                elem = candidate
                break
            self._sleep(0.1)
        if elem is None:
            return False
        elem.click()
        self._sleep(wait_after)
        return True

    def _is_current_site(self, code: str, timeout: float) -> bool:
        try:
            elem = self._tab.ele(f"css:{self._SITE_CURRENT}", timeout=timeout)
            return site_text_to_code((elem.text or "").strip()) == code
        except Exception:
            return False

    def _click_account_label(self, label) -> None:
        current = label
        for _ in range(6):
            current = current.parent()
            tag = (current.tag or "").lower()
            if tag == "button":
                current.click()
                return
        label.click()

    @staticmethod
    def _ancestor_by_class(elem, class_name: str, max_depth: int = 5):
        current = elem
        for _ in range(max_depth):
            try:
                current = current.parent()
            except Exception:
                return None
            classes = (current.attr("class") or "").split()
            if class_name in classes:
                return current
        return None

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
                self._sleep(0.5)
        raise last_exc

    def _sleep(self, seconds: float) -> None:
        if self._stop_event is not None and self._stop_event.wait(timeout=seconds):
            raise RuntimeError("任务已停止")
        if self._stop_event is None:
            time.sleep(seconds)

    @staticmethod
    def _is_refresh_error(exc: Exception) -> bool:
        text = str(exc)
        return (
            "ContextLostError" in text
            or "页面被刷新" in text
            or "page has been refreshed" in text.lower()
            or "Cannot find context" in text
        )


def normalize_site_code(code: str) -> str:
    normalized = (code or "").strip().upper()
    if normalized not in SITE_OPTIONS:
        raise ValueError(f"不支持的站点缩写: {code}")
    return normalized


def parse_site_codes(value: str) -> list[str]:
    out = []
    for item in str(value or "").replace("，", ",").split(","):
        clean = item.strip().upper()
        if clean:
            out.append(normalize_site_code(clean))
    return out


def site_text_to_code(text: str) -> str:
    value = (text or "").strip()
    for code, data in SITE_OPTIONS.items():
        for alias in data["aliases"]:
            if value.casefold() == alias.casefold():
                return code
    return ""
