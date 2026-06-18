# 交互式元素采集工作流

本文档用于指导新的模块化 RPA 项目采用【边操作边采集】开发模式。

目标是减少人工复制 HTML 和一次性描述完整流程的成本，让 AI 可以连接已经打开的紫鸟浏览器或普通 Chrome 插件桥页面，一步一步执行用户口述的业务动作，同时记录元素、选择器、等待条件和自动化代码草稿。

采集记录必须遵守“最小充分证据”原则：记录能解释自动化判断的关键元素、状态和业务规则，不保存整页 HTML，不把历史采集流水作为后续 AI 默认必读上下文。

## 核心模式

```text
用户打开紫鸟浏览器并停留在目标页面
用户提供调试端口和当前要执行的一步动作
AI 连接当前浏览器
AI 探测当前页面结构
AI 执行这一小步动作
AI 记录本步骤元素和结果
用户继续说下一步
多步完成后，AI 生成页面对象和 Runner 代码
```

## 适用场景

- 新页面自动化开发。
- 不确定 HTML 结构，需要边看边写。
- 页面包含 iframe、shadow root、弹窗、动态刷新等复杂结构。
- 站点切换、登录、店铺选择、添加商品、广告、库存、豁免等亚马逊后台流程。
- 用户不想手工粘贴大量 HTML。

## 前置条件

1. 紫鸟浏览器已打开。
2. 浏览器已启用远程调试端口。
3. 用户能提供端口号，例如 `44595`。
4. 用户明确允许 AI 读取页面结构。
5. 如果要点击、输入或提交，用户需要明确说明当前步骤目标。

## 用户输入格式

推荐用户每次只说一步：

```text
端口：44595
当前页面：亚马逊后台首页
这一步：点击站点菜单
允许操作：可以点击
```

或者：

```text
这一步：在 Item Name 输入最后一级分类，然后点击空白处
```

如果用户没有说明端口，AI 应先询问端口，或者从项目配置中读取最近记录的调试端口。

## AI 每一步必须做的事

### 1. 连接浏览器

- 使用调试端口连接当前紫鸟浏览器。
- 读取当前 tab。
- 记录当前 URL 和标题。

### 2. 探测页面

优先采集：

- `button`
- `a`
- `input`
- `textarea`
- `select`
- `kat-button`
- `kat-link`
- `kat-dropdown`
- `kat-input`
- `kat-textarea`
- `kat-predictive-input`
- `kat-modal`
- `kat-panel`
- `iframe`
- 带有 `data-testid`
- 带有 `data-cy`
- 带有 `id`
- 带有 `label`
- 带有 `aria-label`

### 3. 选择定位策略

优先级：

1. 稳定业务属性：`data-testid`、`data-cy`、`id`
2. 语义属性：`label`、`aria-label`
3. 可见文本：按钮文本、链接文本
4. 组件宿主：`kat-button[label="..."]`
5. 必要时结合局部容器

禁止优先使用：

- 长 DOM 层级 CSS
- 绝对 XPath
- 随机 class
- 纯位置索引

### 4. 普通 Chrome 插件桥的元素确认闭环

当 `browser_provider == "chrome_extension_bridge"` 时：

1. 用户描述目标元素。
2. 优先检查模块或共享 `page_elements/` 中已有元素定义。
3. 没有可靠定义时，调用 `ChromeBridgeClient.find_elements()`。
4. 根据候选的 `score`、`matchCount`、文本、角色、位置和 selector 策略判断目标；`score` 只用于排序。
5. 使用 `highlight_selector()` 在真实页面高亮候选，供用户或开发者确认。
6. 确认后执行 input、click、hover 等已有动作。
7. 通过 state、find 或 scan 验收页面变化。
8. 验证稳定后把 selector 写入 `page_elements/`。

`matchCount != 1` 时不得直接执行高风险动作。即使 `matchCount == 1`，真实提交、删除、发布、付款、改价、改库存、改广告预算等动作仍需遵守 `docs/CORE_RULES.md` 的高风险授权规则。

插件桥当前的 find 和唯一性验证只针对页面主文档，不应假设它能进入 iframe 或穿透 shadow DOM。

## 每一步记录格式

每完成一个涉及网页元素的新动作，AI 应写入或追加一个 Markdown 记录。纯数据处理、日志清理、文件整理等不涉及网页元素的步骤，不需要生成元素采集记录。

推荐路径：

```text
html_samples/interactive_runs/YYYY-MM-DD_流程名称.md
```

该路径用于临时采集流水。流程稳定后，应合并成模块内精简版：

```text
starter_console_template/modules/<module_id>/html_samples/<flow>.md
```

精简版保留页面识别、核心 selector、关键 HTML 片段、等待条件、成功判断和异常分支；旧 `interactive_runs/` 不作为常规接手必读内容。

记录模板：

```md
## Step N：步骤名称

### 用户意图

说明用户希望完成什么动作。

### 页面状态

- URL:
- Title:
- Frame:
- 是否存在 shadow root:

### 目标元素

```html
目标元素或必要父容器的关键 HTML 片段
```

### 推荐选择器

```python
SELECTOR = '...'
```

### 操作方式

```python
element = tab.ele(f'css:{SELECTOR}', timeout=10)
element.click()
```

### 等待条件

- 点击后等待哪个元素出现。
- 或等待 URL 变化。
- 或等待弹窗消失。

### 成功判断

- 页面出现某元素。
- 当前状态文本变化。
- URL 变化到目标页面。

### 异常场景

- 元素不存在。
- 弹窗未出现。
- 页面跳转慢。
- 出现验证。
- 语言不同导致文本变化。
```

## 代码生成规则

多步采集完成后，AI 应生成：

```text
page_elements/
  xxx_page.py

core/
  xxx_runner.py

tools/
  test_xxx_module.py

html_samples/
  xxx_flow.md
```

`xxx_flow.md` 应是合并后的精简证据文档，不应直接复制完整 `interactive_runs` 流水。对一次性临时状态、整页 HTML 和重复长片段，应删除或改为摘要。

## 分层要求

### page_elements

- 存放所有 selector。
- 存放所有页面元素操作。
- 负责 iframe、shadow root、弹窗、等待条件。

### core / runner

- 不允许直接写 CSS selector。
- 只调用页面对象方法。
- 负责业务流程、停止机制、重试策略、日志、结果写入。

### tools

- 存放模块化测试脚本。
- 可以连接已打开的紫鸟浏览器执行单步或完整模块测试。

### ui

- 负责配置、按钮、日志、进度展示。
- 不直接操作浏览器元素。
- 不保存 selector。

### 任务 JSON

- 不保存 selector。
- 只描述模块、步骤、参数和上下文引用。

## 用户确认规则

以下动作前必须向用户确认：

- 提交表单。
- 确认发布。
- 删除数据。
- 修改账号/店铺/站点关键状态。
- 涉及付款、广告预算、库存、价格。
- 点击不可逆或不确定后果的按钮。

以下动作可直接执行：

- 读取页面结构。
- 导出 HTML。
- 识别元素。
- 测试 hover。
- 点击普通展开按钮。
- 输入测试文本但不提交。

## 探测脚本建议

新项目可实现一个独立工具：

```text
tools/browser_probe.py
```

建议能力：

- 输入端口连接浏览器。
- 输出当前 URL、标题。
- 导出 HTML 快照。
- 列出可点击元素。
- 列出输入框、下拉框、弹窗、iframe。
- 生成候选 selector。
- 保存 Markdown 采集记录。

## 推荐新对话启动提示词

```text
请先读取迁移文件中的 INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md。

本项目采用【边操作边采集】模式：
我打开紫鸟浏览器并停留在目标页面；
我说一步业务动作；
你连接调试端口操作一步；
你记录元素 HTML、selector、等待条件和成功判断；
多步完成后，你生成 page_elements、runner、测试脚本和 HTML 样本。

请先不要写业务代码，先设计这个交互式采集工具和目录结构。
```
