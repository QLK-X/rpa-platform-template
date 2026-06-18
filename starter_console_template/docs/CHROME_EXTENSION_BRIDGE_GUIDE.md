# Chrome 插件桥接操作规范

本文档用于交接 `Google Chrome（插件桥接）` 能力。其他 AI Agent 接手项目时，应先阅读本文，确认普通 Chrome 已有登录态页面如何被平台读取、扫描和操作。

## 1. 适用场景

插件桥接用于普通 Chrome 页面，尤其是以下情况：

- 需要使用用户已有 Chrome 登录态。
- Chrome 默认用户数据目录无法稳定开启 `--remote-debugging-port`。
- 只需要操作网页 DOM，例如读取状态、查找或扫描元素、输入、点击、悬停、高亮。
- 不需要控制浏览器进程、网络请求、下载管理或 Chrome 内部页面。

不适用场景：

- `chrome://`、`edge://`、扩展管理页等浏览器内部页面。
- 需要 CDP/DrissionPage 的高级能力，例如精准多标签调度、网络拦截、下载控制。
- 高风险真实提交动作。高风险动作仍必须先向用户确认。

## 2. 相关文件

```text
starter_console_template/browser_extensions/chrome_rpa_bridge/
  manifest.json
  background.js
  content.js
  README.md

starter_console_template/tools/chrome_rpa_bridge_server.py
starter_console_template/core/chrome_bridge.py
starter_console_template/core/browser_provider.py
starter_console_template/ui/pages/browser_launch_page.py
starter_console_template/ui/pages/capture_page.py
starter_console_template/ui/pages/task_manager_page.py
```

平台 provider：

```text
chrome_extension_bridge = Google Chrome（插件桥接）
```

默认端口：

```text
127.0.0.1:16880
```

## 3. 工作原理

```text
PySide6 平台 / AI Agent
  -> core.chrome_bridge.ChromeBridgeClient
  -> 本地 HTTP 桥接服务 127.0.0.1:16880
  -> Chrome 扩展 content.js 轮询命令
  -> 当前网页 DOM
  -> content.js POST 回传结果
  -> 平台读取状态并验收
```

桥接服务优先由平台进程内后台线程启动，不再依赖单独控制台窗口。入口是：

```python
from core.chrome_bridge import ensure_bridge_server

ok, details = ensure_bridge_server(16880)
```

## 4. 安装扩展

在每台新电脑上需要安装一次扩展：

1. 打开 Chrome。
2. 访问 `chrome://extensions/`。
3. 开启“开发者模式”。
4. 点击“加载已解压的扩展程序”。
5. 选择目录：

```text
starter_console_template/browser_extensions/chrome_rpa_bridge
```

如果扩展代码被修改，不需要卸载重装，但必须：

1. 在 `chrome://extensions/` 点击 `RPA Chrome Bridge` 的“重新加载”。
2. 回到目标网页刷新页面。

## 5. 平台 UI 使用方式

在平台中：

1. 进入“浏览器启动”。
2. 浏览器类型选择 `Google Chrome（插件桥接）`。
3. 点击“启动浏览器”。
4. 打开或刷新目标网页。
5. 点击“连接并读取状态”。

成功日志应包含：

```text
[PASS] Chrome 插件桥连接成功
bridge_port=16880
client_id=content_bridge_...
source=content_script
url=...
title=...
readyState=complete
```

平台会保存：

```text
chrome_bridge_port
chrome_bridge_last_client_id
current_business_url
```

后续任务模块应优先使用 `chrome_bridge_last_client_id` 定向操作同一个页面，避免多个标签页抢命令。

## 6. HTTP 接口

### 状态检查

```text
GET http://127.0.0.1:16880/api/status
```

返回字段：

```json
{
  "ok": true,
  "queued": 0,
  "clients": {},
  "active_clients": {}
}
```

`active_clients` 表示最近数秒仍在轮询的页面。没有活动页面时，先刷新目标网页。

### 读取页面状态

```text
GET /api/run?action=state&timeout=10&client_id=<client_id>
```

如果不传 `client_id`，任意活动页面都可能取走命令；AI 自动化时应尽量传入平台保存的 `chrome_bridge_last_client_id`。

### 扫描元素

```text
GET /api/run?action=scan&maxTop=800&limit=80&client_id=<client_id>
```

返回 `elements`，每个元素包含：

```text
tag, text, aria, title, id, name, type,
testid, datacy, testtag, href,
x, y, w, h, selector, selectorHint,
selectorStrategy, matchCount, score, html
```

### 查找元素

`find` 在当前页面主文档中，按文本、角色、标签和属性组合查找可见候选：

```text
GET /api/run?action=find&text=导出&role=button&limit=10&client_id=<client_id>
```

参数：

| 参数 | 说明 |
|---|---|
| `text` | 匹配可见文本、`aria-label`、`title`、`placeholder` 或 `value`。 |
| `exact` | `true` 为完整文本匹配；默认 `false`，使用包含匹配。 |
| `role` | 匹配显式或平台已识别的语义角色，例如 `button`、`link`、`textbox`。 |
| `tag` | 限定 HTML 标签，例如 `button`、`a`、`input`。 |
| `attr` | JSON 对象，属性值使用精确匹配。 |
| `limit` | 返回候选数量，默认 10，客户端限制为 1~50。 |

`text`、`role`、`tag`、`attr` 至少提供一项。当前 `attr` 支持：

```text
id, name, aria-label, title, type, placeholder,
data-testid, data-cy, data-test-tag, href
```

只提供 `text`、没有提供 `role`、`tag` 或 `attr` 时，搜索范围是插件内置的可交互/可识别元素集合，例如按钮、链接、输入控件及带 `aria-label`、测试属性的元素；这不是任意 DOM 节点全文搜索。

属性查询示例：

```text
GET /api/run?action=find&role=button&attr={"data-testid":"export"}&limit=5&client_id=<client_id>
```

实际调用 HTTP 时应对 `attr` JSON 和中文参数进行 URL 编码。

返回的 `elements` 已按 `score` 从高到低排序。每个候选主要包含：

```text
tag, role, text, aria, title, id, name, type,
testid, datacy, testtag, href,
x, y, w, h,
selector, selectorHint, selectorStrategy,
matchCount, score, html
```

- `selector`：平台为该候选生成的 CSS selector；`selectorHint` 当前与其相同。
- `selectorStrategy`：生成策略，例如 `id`、`data-testid`、稳定属性组合或 `structural_path`。
- `matchCount`：当前主文档中 `document.querySelectorAll(selector)` 的匹配数量；`1` 表示当前页面唯一。
- `score`：本次查询条件的匹配排序分，不是成功概率，也不能替代人工或业务状态确认。

当前评分会考虑完整/包含文本匹配、role、tag、属性条件、selector 是否唯一，以及是否使用 ID 或测试属性等稳定策略。

selector 会优先尝试 ID、`data-testid` / `data-cy` / `data-test-tag`、稳定属性及属性组合；没有唯一的稳定属性 selector 时，可能退回结构路径。即使 `matchCount == 1`，也仍需判断 selector 是否会受页面刷新、列表顺序或动态 DOM 影响。

### 输入

```text
GET /api/run?action=input&selector=%23kw&text=北京12345&client_id=<client_id>
```

### 点击

```text
GET /api/run?action=click&selector=%23su&client_id=<client_id>
```

### 悬停

按 selector 悬停：

```text
GET /api/run?action=hover&selector=%23menu&client_id=<client_id>
```

按可见文本悬停：

```text
GET /api/run?action=hover_text&text=账户管理&exact=true&client_id=<client_id>
```

`hover_text` 还可传入 `selector`，先限定候选元素范围；`exact=false` 表示允许文本包含匹配。

### 高亮

```text
GET /api/run?action=highlight&selector=%23kw&duration=1600&client_id=<client_id>
```

## 7. Python 调用示例

```python
from core.chrome_bridge import ChromeBridgeClient, ensure_bridge_server

ok, details = ensure_bridge_server(16880)
if not ok:
    raise RuntimeError(details)

client = ChromeBridgeClient(
    port=16880,
    timeout=10,
    client_id="content_bridge_xxx",
)

state = client.state()
elements = client.scan_top_elements(max_top=800, limit=80)
candidates = client.find_elements(
    text="导出",
    role="button",
    attrs={"data-testid": "export"},
    limit=5,
)

candidate = candidates[0]
if candidate["matchCount"] != 1:
    raise RuntimeError("候选 selector 当前不唯一，禁止直接执行")

client.highlight_selector(candidate["selector"], duration=2000)
client.input_selector("#kw", "北京12345")
client.hover_selector("#menu")
client.hover_text("账户管理")
client.click_selector("#su")
after = client.state()
```

`hover_text()` 的完整签名：

```python
client.hover_text(text, selector="", exact=True)
```

`find_elements()` 的完整签名：

```python
client.find_elements(
    *,
    text="",
    exact=False,
    role="",
    tag="",
    attrs=None,
    limit=10,
)
```

验收示例：

```text
after["url"] 包含 wd=%E5%8C%97%E4%BA%AC12345
after["title"] 包含 北京12345
after["readyState"] == complete
```

## 8. Hover 合成事件限制与验收

插件桥的 hover 通过页面 JavaScript 派发 `pointerover`、`pointerenter`、`mouseover`、`mouseenter` 和 `mousemove` 等合成事件：

- 合成事件的 `isTrusted` 为 `false`。
- 它可能触发页面 JavaScript 注册的 `mouseenter`、`pointerenter` 等监听器。
- 它不能可靠触发浏览器根据真实指针位置计算的纯 CSS `:hover` 状态。
- 部分站点会检查 `isTrusted`，并拒绝非可信事件。

不得仅根据 hover 命令返回成功判断菜单或浮层已经出现。应执行以下验收：

1. hover 前先读取页面状态，或使用 `scan` 记录目标菜单、浮层或关键元素当前是否存在。
2. 执行 `hover_selector()` 或 `hover_text()`。
3. 再次调用 `scan`，检查预期菜单、浮层或新增元素是否出现。
4. 如果页面状态没有变化，应判断为该站点不接受插件桥合成 hover，而不是反复盲目调用。

需要真实指针悬停时，可以考虑改用 `chrome_attach` provider，通过 DrissionPage `.hover()` 执行浏览器级鼠标动作，但必须满足以下条件：

- 目标 Chrome 已使用 `--remote-debugging-port` 启动，并且对应 CDP 调试端口可连接。
- 已有登录 Chrome 如果启动时没有开启 CDP 调试端口，不能直接切换为 `chrome_attach`。
- 不得声称所有已有登录态 Chrome 都能直接被 `chrome_attach` 接管。
- 没有可连接的 CDP 调试端口，且用户不能重启目标 Chrome 时，应明确提示用户手动完成悬停操作。

## 9. 元素查找、确认与固化闭环

用户描述目标元素后，AI Agent 应按以下顺序处理：

1. 优先检查当前模块或共享 `page_elements/` 中是否已有经过验证的元素定义。
2. 没有可靠定义时，调用 `find` / `find_elements()`，使用文本、角色、标签和稳定属性逐步缩小范围。
3. 根据 `score` 排序查看候选，同时检查候选的文本、角色、坐标、`selectorStrategy` 和 `matchCount`；不得只看最高分。
4. 优先选择 `matchCount == 1` 且语义、位置和属性都符合用户描述的候选。
5. 使用 `highlight_selector()` 在真实页面高亮候选，供用户或开发者确认目标是否正确。
6. 确认后执行 `input_selector()`、`click_selector()`、`hover_selector()` 等已有动作。
7. 动作完成后通过 `state()`、再次 `find_elements()` 或 `scan_top_elements()` 验收 URL、标题、状态文本、菜单、浮层或目标元素变化。
8. selector 经页面状态和实际动作验证稳定后，写入模块或共享 `page_elements/`。

selector 只能保存在 `page_elements/`。`runner.py`、平台 UI 和任务 JSON 不得保存或硬编码 selector。

### 普通动作与高风险动作

- 读取状态、`find`、`scan`、`highlight` 不改变业务数据，可以直接用于定位和确认。
- 普通展开、非提交型导航、测试输入、hover 等可逆动作，在目标语义明确并完成候选确认后可以执行；执行后仍必须验收。
- `matchCount != 1` 时，不得仅凭 `score` 直接执行高风险动作。应增加查询条件、重新查找或由用户明确指出目标，直到得到可靠的唯一候选。
- `matchCount == 1` 只说明 selector 在当前主文档唯一，不代表业务动作已获授权。
- 真实提交、删除、发布、付款、改价、改库存、改广告预算等高风险动作，即使 selector 唯一且高亮确认正确，仍必须遵守 `docs/CORE_RULES.md` 第 4 条，由 `ModuleExecutor` 校验本次运行授权。
- 高亮确认不能替代高风险授权；AI 不得自行生成风险确认文本。

当前 `find` 和 selector 唯一性验证针对页面主文档。不得把 iframe 或 shadow DOM 穿透描述为已实现能力。

## 10. AI Agent 操作规则

AI Agent 使用插件桥时应遵守：

1. 先调用 `ensure_bridge_server()`，不要假设服务已启动。
2. 先读 `status`，确认存在活动 `client_id`。
3. 优先使用平台保存的 `chrome_bridge_last_client_id`。
4. 多页面在线时必须定向 `client_id`，避免命令被其他页面取走。
5. 优先复用 `page_elements/`；没有可靠定义时使用 `find`，并结合 `score`、`matchCount` 和 `highlight` 确认候选。
6. 执行输入、点击或悬停前，确认 selector 对应正确元素；`matchCount` 不唯一时不得直接执行高风险动作。
7. 执行后必须再次读取 `state`，或使用 `find` / `scan` 验收 URL、标题、菜单、浮层或关键元素。
8. 验证稳定的 selector 只能写入 `page_elements/`，不得写入 runner、UI 或任务 JSON。
9. 涉及真实提交、删除、发布、付款、广告预算、库存、价格等动作前，必须先向用户确认并遵守统一风险授权。

## 11. 常见故障

### 服务未响应

日志：

```text
Chrome 插件桥服务未响应: http://127.0.0.1:16880/api/status
```

处理：

- 在平台中点击“启动浏览器”，会触发 `ensure_bridge_server()`。
- 若仍失败，检查端口是否被占用：

```powershell
netstat -ano | Select-String ':16880'
```

### 没有活动页面

日志：

```text
no active extension client; refresh the target page
```

处理：

- 确认扩展已启用。
- 刷新目标网页。
- 不要在 `chrome://` 页面测试。

### 指定 client 失效

日志：

```text
target client is not active; refresh the target page
```

处理：

- 重新点击“连接并读取状态”，刷新 `chrome_bridge_last_client_id`。

### 多页面抢命令

现象：

- 你以为操作百度，结果返回另一个网页标题。

处理：

- 必须传 `client_id`。
- 平台已保存 `chrome_bridge_last_client_id`，采集页和任务采集应使用该值。

### 中文输入变成问号

如果通过 PowerShell 命令行直接传中文，可能出现编码问题。平台 UI 和 Python 直接调用通常不会有这个问题。临时脚本可使用 Unicode 转义：

```python
client.input_selector("#kw", "\u5317\u4eac12345")
```

## 12. 验收记录

已完成的实际验收：

```text
页面: https://www.baidu.com/
动作: 输入 北京12345 并点击百度搜索
selector:
  输入框 #kw
  搜索按钮 #su
结果:
  title=北京12345_百度搜索
  readyState=complete
结论:
  插件桥已具备定向读取、扫描、输入、点击和执行后验收能力。
```

hover 能力需按第 8 节在具体站点单独验收；命令成功不等于菜单或浮层已出现。
