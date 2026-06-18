# 紫鸟与 Amazon 后台开发经验手册

本文档用于让 AI 快速理解紫鸟浏览器、Amazon Seller Central 后台和本项目运行上下文的常见特性。它不是元素库，也不是具体模块说明；它负责回答“进入页面前要先确认什么”“哪些状态不能硬编码”“为什么同一个页面在不同店铺/站点会不同”。

开发、修复或验收任何紫鸟店铺浏览器 + Amazon 后台相关模块时，应先读本文档，再按场景阅读：

- `docs/INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md`
- `docs/BROWSER_STATE_VERIFICATION_RULES.md`
- `docs/HTML_SAMPLE_GUIDE.md`
- `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`
- `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md`

紫鸟 HTTP API 调用示例可参考项目根目录：

```text
ziniao_playwright_http_py3.py
```

该脚本展示了启动紫鸟客户端、调用 `updateCore`、`getBrowserList`、`startBrowser`、读取 `debuggingPort`、连接 CDP/Playwright、打开 `launcherPage`、关闭店铺等基础流程。它是 API 行为参考，不是模块代码模板；正式模块仍应遵守本项目 runner、context、reporter、stop_event 和导出兼容规范。

## 1. 文档模块

本文档按经验领域分成三块：

- 紫鸟浏览器经验模块：说明紫鸟客户端、店铺浏览器、API、调试端口和启动流程。
- Amazon 后台经验模块：说明 Seller Central URL、站点、语言、页面结构和 selector 风险。
- 跨模块运行上下文：说明紫鸟和 Amazon 信息如何在任务、模块和导出包之间传递。

如果只开发纯数据处理模块，不操作紫鸟或 Amazon 页面，可以不读本文档。

## 2. 紫鸟浏览器经验模块

### 2.1 核心认知

紫鸟客户端本身不是可操作的 Amazon web 页面。要进入可自动化的 Seller Central 页面，通常必须先启动具体店铺浏览器。

常见路径有两种：

1. 用户已经打开店铺浏览器，并提供调试端口。适合交互式采集、单步验证和快速修复。
2. 平台或脚本通过紫鸟 API 启动店铺，拿到 `debuggingPort`、`launcherPage`、`ipDetectionPage` 等信息。适合正式任务流程。

AI 不应假设“紫鸟客户端已打开 = Amazon 页面可操作”。每次操作前先确认：

- 是否已经启动具体店铺。
- 是否拿到了当前店铺的 `debugging_port`。
- 当前 tab 是否是 Seller Central 页面，而不是紫鸟启动页、IP 检测页、空白页或登录异常页。
- 当前店铺、站点、语言是否与任务目标一致。

### 2.2 紫鸟 API 调用经验

项目根目录 `ziniao_playwright_http_py3.py` 中可参考的关键动作：

- `start_browser()`：以 `--run_type=web_driver --ipc_type=http --port=<port>` 启动客户端。
- `update_core()`：打开店铺前更新内核，部分版本需要循环等待成功。
- `get_browser_list()`：获取店铺列表。
- `open_store()`：调用 `startBrowser` 打开店铺，成功后读取 `debuggingPort`。
- `get_browser_context()`：通过 CDP 连接调试端口。
- `open_ip_check()`：打开 IP 检测页并判断代理/IP 是否正常。
- `open_launcher_page()`：打开店铺平台主页。
- `close_store()`：关闭指定店铺浏览器。

使用 API 时的经验规则：

- API 端口、客户端路径、登录信息、店铺 ID/OAuth 都属于环境配置，不应硬编码进业务模块。
- 打开店铺成功后，应把 `debuggingPort`、店铺标识、店铺名、`launcherPage`、当前站点和当前首页 URL 写入运行上下文或配置。
- API 调用失败时，先排查客户端是否登录、端口是否监听、启动参数是否匹配当前紫鸟版本、旧进程是否残留。
- 不要在模块导入阶段启动紫鸟客户端或打开店铺；启动动作应由平台 provider、任务前置步骤或明确的启动模块执行。
- 关闭店铺、杀进程、清缓存属于影响真实运行环境的动作，执行前必须确认任务目标和影响范围。

### 2.3 店铺浏览器调试端口经验

- `debugging_port` 只代表当前已启动店铺浏览器的调试入口，不是永久配置。
- 用户手动打开店铺后提供的端口适合采集和验证；正式任务应由启动步骤写入 context。
- 浏览器保持打开时，可以复用端口做单模块测试，但模块仍要先验证端口是否可连接。
- 店铺关闭、紫鸟客户端重启、店铺重新打开后，旧端口可能失效。

### 2.4 CDP 直连经验：DrissionPage 卡死与 websocket-client 替代方案

`core/browser_session.py` 的 `BrowserSession.connect()` 默认用 `DrissionPage` 连接 `debugging_port`。在部分紫鸟内核/环境下，`Chromium(ChromiumOptions().set_address(...))` 会**卡死且不报错**（不是连接失败，而是一直挂起），即使 `GET /json/version` 已经能正常返回 `webSocketDebuggerUrl`。

现象上的判断依据：

- `curl http://127.0.0.1:<port>/json/version` 能正常返回 JSON，说明 DevTools 端口本身正常。
- 但用 DrissionPage（或其他默认带 `Origin` 头的 CDP 客户端）建立会话时长时间无响应。
- 大概率原因：CDP WebSocket 握手的 `Origin` 头校验导致连接被拒绝/挂起。

可用的诊断/替代方案（已验证可行）：

1. `GET http://127.0.0.1:<port>/json` 列出所有 target，按 `type == "page"` 且 `url` 匹配目标站点（如包含 `sellercentral.amazon.com`）筛选出目标页面，取其 `webSocketDebuggerUrl`。
2. 用 `websocket-client` 的 `websocket.create_connection(ws_url, suppress_origin=True, timeout=10)` 直连，绕过 Origin 校验。
3. 发送 CDP 命令读取页面状态/元素，例如：
   - `{"id": 1, "method": "Runtime.enable"}`
   - `{"id": 2, "method": "Runtime.evaluate", "params": {"expression": "<JS 表达式，返回 JSON.stringify({...})>", "returnByValue": true}}`
   - 复用 `BrowserSession.scan_top_elements()` 里的同一段元素扫描 JS，包一层 IIFE 并 `JSON.stringify` 后作为 `expression`，即可拿到 `url`、`title` 和可见交互元素列表（tag/text/aria/id/class/testid/href/坐标/outerHTML 片段）。

适用场景：

- 当 `tools/browser_probe.py` 或其他依赖 `BrowserSession.connect()` 的脚本卡住不动（无报错、无超时）时，优先怀疑是 DrissionPage 的 CDP 握手被挂起，而不是端口/网络问题。
- 临时排障时可直接用上述 `websocket-client` 方式连接验证页面状态和元素，不依赖 `BrowserSession`。
- 如果该问题在当前环境稳定复现，`core/browser_session.py` 的连接方式可能需要平台 AI 评估是否切换为 `websocket-client + suppress_origin=True`，但这属于平台 `core/` 改动，需用户授权后由平台维护 AI 处理。

### 2.5 紫鸟相关禁止事项

- 不硬编码本机紫鸟客户端路径、API 端口、店铺 ID、调试端口。
- 不默认关闭店铺浏览器；调试和模块化测试时浏览器应尽量保持打开。
- 不把紫鸟 API 示例脚本直接复制进业务模块绕过平台 provider。
- 不在未确认影响范围时执行杀进程、清缓存、关闭全部店铺等动作。

## 3. Amazon 后台经验模块

### 3.1 URL 与站点特性

Amazon Seller Central 的 URL 会随站点、区域和页面入口变化。不要把某一个站点的首页 URL 当作全局固定值。

经验规则：

- `sellercentral.amazon.com` 通常对应 US，但不同站点可能使用不同域名或路径。
- 首页、业务页、下载页、站点切换后的 URL 都应从当前页面或上下文读取。
- 模块需要进入首页时，应优先使用上下文中的 `current_home_url` 或店铺启动返回的入口，而不是硬编码固定 URL。
- 站点切换成功后，应更新 `current_site`、`current_language`、`current_home_url`、`current_business_url`。
- 后续模块进入业务页前，应重新读取 context，不依赖页面对象创建时的旧 URL 快照。

### 3.2 页面结构经验

Amazon 后台常见复杂结构：

- Web Component，例如 `kat-button`、`kat-dropdown`、`kat-input`。
- shadow root 内部可操作节点。
- iframe 或嵌入页面。
- 弹窗、抽屉、toast、加载遮罩。
- 异步刷新和延迟渲染。
- 多语言文本和站点差异。

### 3.3 selector 经验

- 优先使用 `data-testid`、`data-cy`、稳定 `id`、稳定业务属性。
- 可翻译文本、按钮文案、`aria-label` 只有在确认语言稳定时才作为主 selector。
- 不要优先使用随机 class、绝对 XPath、长 DOM 层级或纯索引。
- selector 只能写在 `page_elements/` 页面对象里，不写在 runner、任务 JSON 或 UI 中。
- 采集证据按“最小充分证据”保存，详见 `docs/HTML_SAMPLE_GUIDE.md`。

### 3.4 Amazon 页面动作验收经验

点击、切换、下载、输入后，不应只以“动作没有报错”作为成功。

优先验收信号：

1. URL 或域名/路径变化符合预期。
2. 页面出现稳定业务元素。
3. 弹窗出现或消失。
4. 当前站点/语言状态变化。
5. 下载文件或输出目录出现预期结果。
6. 页面标题、关键文本或表单值变化。

如果验收失败，记录失败证据：

- 当前 URL。
- 页面标题。
- 当前站点/语言。
- 可见关键元素摘要。
- 弹窗或错误提示。
- 目标元素关键 HTML 片段。

### 3.5 Amazon 相关禁止事项

- 不硬编码 Seller Central 首页 URL、站点域名或业务页路径。
- 不在未确认时执行提交、发布、删除、付款、广告预算、库存、价格等高风险动作。
- 不用翻译文本作为唯一 selector，除非已确认站点和语言不会变化。
- 不让模块依赖 `starter_console_template/` 绝对路径，否则会破坏导出子任务包兼容性。

## 4. 跨模块运行上下文

紫鸟和 Amazon 后台自动化通常依赖前序步骤产生的运行上下文。模块运行前应重新读取 context，不依赖旧页面对象或旧配置快照。

推荐上下文字段：

```json
{
  "browser_provider": "ziniao_api",
  "debugging_port": "",
  "current_store": "",
  "current_site": "",
  "current_language": "",
  "current_home_url": "",
  "current_business_url": "",
  "launcher_page": ""
}
```

字段经验：

- `browser_provider`：区分紫鸟 API/CDP、普通 Chrome 插件桥接等连接方式。
- `debugging_port`：当前店铺浏览器可连接端口。
- `current_store`：当前店铺标识或名称。
- `current_site`：当前 Amazon 站点。
- `current_language`：当前页面语言。
- `current_home_url`：当前站点 Seller Central 首页。
- `current_business_url`：当前业务页面入口或最近业务页。
- `launcher_page`：紫鸟打开店铺后返回的平台入口。

字段命名应与平台现有 context 保持一致；如果需要新增公共字段，应由平台维护 AI 更新规范和公共接口。

涉及 Amazon 页面动作的模块，运行前至少检查：

- `debugging_port` 是否存在且可连接。
- 当前 URL 和标题是否可读取。
- 当前页面是否属于目标店铺/目标站点。
- 如需要站点上下文，`current_site` 是否存在。
- 如需要首页或业务入口，`current_home_url` 或 `current_business_url` 是否存在。
- 当前页面是否处于登录、验证、IP 检测、异常弹窗或加载遮罩状态。

缺少配置和缺少环境要分开提示：

- 缺配置：提示用户填写模块参数。
- 缺环境：提示用户先启动/连接紫鸟店铺浏览器，或先运行店铺启动/站点切换步骤。

## 5. AI 接手速读

当用户说“紫鸟”“Amazon 后台”“Seller Central”“店铺浏览器”“站点切换”“调试端口”“下载后台数据”时，AI 应先确认：

1. 当前是交互式采集、单模块调试、完整任务运行，还是导出包运行。
2. 店铺浏览器是否已经启动。
3. 当前使用普通 Chrome 插件桥接，还是紫鸟 API / CDP 调试端口。
4. 是否已有 `debugging_port`。
5. 当前站点、语言、首页 URL 和业务 URL 是否已知。
6. 是否涉及高风险真实动作。

确认后再进入元素采集、代码开发或浏览器状态验收。
