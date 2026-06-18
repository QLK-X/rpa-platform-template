# 浏览器状态验收规范

本文档用于定义紫鸟浏览器自动化开发中的【执行后验收】规则。

目标是让 AI 不只负责写代码，还要在可行时连接浏览器读取页面状态，判断自动化动作是否真的完成，减少用户人工观察和反复描述。

## 1. 核心理念

自动化开发应形成闭环：

```text
采集元素 -> 编写代码 -> 运行模块 -> 读取浏览器状态 -> 判断是否成功 -> 记录证据 -> 必要时修复
```

旧模式中，AI 写完代码后通常需要用户手动测试并反馈。新模式中，只要浏览器可连接、动作可验证，AI 应主动完成第一轮验收。

## 2. 适用范围

适用于：

- 点击导航入口。
- 打开菜单或弹窗。
- 切换页面。
- 输入内容。
- 选择下拉项。
- 切换站点。
- 打开添加商品页。
- 进入业务操作页。
- 检测成功/失败弹窗。
- 读取表格或页面状态。

不适合完全自动验收的场景：

- 需要人工验证码。
- 需要用户业务判断。
- 涉及真实提交、发布、删除、付款、广告预算、库存、价格等高风险动作。
- 页面状态必须由用户视觉判断且无法通过 DOM/URL/文本确认。

## 3. 每个动作的验收结构

每个可自动验证的动作都应定义：

```text
操作前状态
操作动作
操作后状态
成功条件
失败证据
```

示例：

```text
操作前状态：
URL = https://sellercentral.amazon.com/home

操作动作：
点击顶部消息入口

操作后状态：
读取 tab.url 和 tab.title

成功条件：
URL 包含 /messaging/inbox

失败证据：
当前 URL
页面标题
可见弹窗
可见按钮清单
目标元素 HTML
```

## 4. 验收信号优先级

优先使用稳定、可重复的状态判断。

优先级：

1. URL 变化。
2. 页面出现稳定元素。
3. 弹窗出现或消失。
4. 页面标题变化。
5. 表单字段值变化。
6. 当前站点/语言/店铺状态文本变化。
7. 表格结果写入。
8. HTML 局部结构变化。

不建议只依赖：

- 固定等待时间。
- 截图肉眼观察。
- 随机 class。
- 纯坐标位置。

## 5. 验收脚本要求

新项目中，每个可独立运行的模块应尽量提供对应验收脚本。

推荐目录：

```text
tools/
  verify_store_launch.py
  verify_site_switch.py
  verify_add_product_entry.py
  verify_xxx_action.py
```

验收脚本应支持：

- 输入调试端口。
- 连接当前浏览器。
- 执行指定模块或单步动作。
- 读取操作前状态。
- 执行后读取操作后状态。
- 输出 PASS / FAIL。
- 失败时输出证据。

## 6. 验收输出格式

成功示例：

```text
[OK] 已连接浏览器 port=19954
[OK] 操作前 URL: https://sellercentral.amazon.com/home
[OK] 找到目标元素: a[aria-label="Messages"]
[OK] 已点击目标元素
[OK] 操作后 URL: https://sellercentral.amazon.com/messaging/inbox
[PASS] 消息入口跳转成功
```

失败示例：

```text
[OK] 已连接浏览器 port=19954
[OK] 操作前 URL: https://sellercentral.amazon.com/home
[OK] 找到目标元素: a[aria-label="Messages"]
[FAIL] 点击后 URL 未进入 /messaging/inbox
before_url: https://sellercentral.amazon.com/home
after_url: https://sellercentral.amazon.com/home
title: Amazon
visible_modals: []
candidate_buttons: [...]
```

## 7. 代码示例

```python
from DrissionPage import Chromium


def verify_click_messages(port: int) -> bool:
    browser = Chromium(port)
    tab = browser.latest_tab

    before_url = tab.url
    print(f"[OK] 操作前 URL: {before_url}")

    selector = 'a[aria-label="Messages"]'
    element = tab.ele(f"css:{selector}", timeout=5)
    print(f"[OK] 找到目标元素: {selector}")

    element.click()

    tab.wait.url_change(before_url, timeout=10)
    after_url = tab.url
    print(f"[OK] 操作后 URL: {after_url}")

    if "/messaging/inbox" in after_url:
        print("[PASS] 消息入口跳转成功")
        return True

    print("[FAIL] 点击后 URL 未进入 /messaging/inbox")
    print(f"before_url: {before_url}")
    print(f"after_url: {after_url}")
    print(f"title: {tab.title}")
    return False
```

正式项目代码中，运行日志不要使用 `print()`；验收脚本可以输出控制台结果，但模块 runner 仍应使用 logger 或 UI 日志信号。

## 8. 页面对象中的验收方法

页面对象可以提供轻量状态判断：

```python
class SellerHomePage:
    _NAV_MESSAGES = 'a[aria-label="Messages"]'

    def click_messages(self) -> None:
        self._tab.ele(f"css:{self._NAV_MESSAGES}", timeout=5).click()

    def is_messages_page(self) -> bool:
        return "/messaging/inbox" in (self._tab.url or "")
```

runner 或验收脚本负责组合：

```python
page.click_messages()
if not page.is_messages_page():
    raise RuntimeError("消息入口跳转失败")
```

## 9. 失败证据采集

验收失败时，AI 应尽量自动采集：

- 当前 URL。
- 页面标题。
- 当前可见弹窗。
- 当前可见按钮和链接。
- 目标元素是否仍存在。
- 相关区域 HTML。
- iframe 列表。
- shadow root 宿主列表。

只有当自动证据不足时，才让用户补充截图或 HTML。

## 10. 与交互式采集的关系

交互式采集解决：

```text
怎么找到元素，怎么执行动作。
```

浏览器状态验收解决：

```text
执行后怎么证明动作真的成功。
```

两个流程应连在一起：

```text
用户说一步 -> AI 探测并执行 -> AI 读取浏览器状态验收 -> AI 记录 selector 和成功条件
```

## 11. 高风险动作处理

对于高风险动作，不允许 AI 自动完成提交后验收，必须先取得用户确认。

高风险动作包括：

- Submit。
- Confirm。
- Delete。
- Publish。
- Save changes。
- 修改价格。
- 修改库存。
- 修改广告预算。
- 修改账号、店铺、站点关键状态。

确认后，AI 可以执行，并读取浏览器状态辅助判断结果。

## 12. 新项目要求

新项目搭建时，应把【浏览器状态验收】纳入模块开发标准。

每个模块至少定义：

- 输入配置。
- 操作动作。
- 成功条件。
- 可自动采集的失败证据。
- 是否需要人工确认。

模块完成后，优先运行验收脚本，而不是直接让用户手动测试。
