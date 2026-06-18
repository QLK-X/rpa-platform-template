# 模块开发规范

模块是平台中可复用的业务能力单元。一个模块应能被单独运行，也能作为任务流程中的一个步骤运行。

模块的统一执行、无 UI CLI 调试、config/context、退出码、结构化日志、停止和高风险授权规则见 `MODULE_EXECUTION_GUIDE.md`。本文件定义模块自身如何开发；所有运行入口最终应使用统一执行器。

## 修改前确认

完整规则见根目录 `docs/CORE_RULES.md` 第 1 条。模块 AI 额外注意：调整模块公共契约或跨越模块目录属于"扩大范围"，必须暂停并再次确认。

## 目录结构

新模块放在 `modules/` 下：

```text
modules/site_switch/
├─ module.json
├─ runner.py
├─ tests/
│  ├─ min_config.json
│  ├─ min_context.json
│  └─ README.md
├─ page_elements/
│  └─ site_switch_page.py
├─ tools/
│  └─ test_site_switch.py
├─ html_samples/
│  └─ site_switch_flow.md
└─ README.md
```

## module.json

每个模块必须提供 `module.json`：

```json
{
  "id": "site_switch",
  "name": "站点切换",
  "version": "0.1.0",
  "category": "business",
  "description": "复用当前店铺浏览器并切换到目标站点。",
  "entry": "modules.site_switch.runner.SiteSwitchModule",
  "can_run_independently": true,
  "risk_level": "none",
  "risk_actions": [],
  "requires_context": ["debugging_port"],
  "provides_context": ["current_site", "current_language"],
  "requires_config": ["target_site"],
  "enabled": true
}
```

字段规则：

- `id`：稳定模块 ID，不允许因显示名称变化而改变。
- `name`：默认显示名称，可被 UI 中的自定义名称覆盖。
- `entry`：模块 runner 类导入路径。
- `category`：建议使用 `business`、`platform`、`development`、`template`、`failure_handler`。`failure_handler` 表示故障处理模块，契约见下方"故障处理模块契约"。
- `risk_level`：`none` 或 `high`。包含真实提交、删除、发布、价格、库存、广告预算等动作时必须为 `high`。一个模块内如果同时包含高风险动作和只读/预览动作，应拆分为两个模块，而不是让只读用法也被整体标记为 `high`（见根目录 `docs/CORE_RULES.md` 第 4 条）。
- `risk_actions`：面向用户说明该模块可能执行的高风险动作列表。
- `requires_context`：运行前必须存在的上下文字段。
- `provides_context`：运行后会写入或更新的上下文字段。除非模块职责就是更新平台共享状态，否则不应使用平台共享 key；命名规则、共享 key 白名单和例外见根目录 `docs/CONTEXT_KEY_GLOSSARY.md`。
- `requires_config`：运行前必须由任务步骤或全局配置提供的配置字段。
- `config_fields`：UI 需要展示的完整配置字段。字段可以出现在 `config_fields` 但不出现在 `requires_config`，表示它需要渲染但不是硬性必填，适用于多个字段二选一等场景。

## 参数字段显示

模块可以在自己的 `module.json` 中通过 `config_fields` 定义参数字段的中文显示、提示和下拉选项。平台的模块管理页和任务步骤配置窗口会优先使用模块自己的字段定义。

示例：

```json
{
  "requires_config": ["target_sites"],
  "config_fields": {
    "target_sites": {
      "type": "multi_select",
      "label": "目标站点",
      "default": "US,CA,MX",
      "placeholder": "选择要下载的站点范围",
      "help_text": "留空表示只下载当前站点；多站点会按顺序切换并下载。",
      "options": [
        {"value": "", "label": "仅当前站点"},
        {"value": "US", "label": "美国 US"},
        {"value": "US,CA,MX", "label": "北美 US / CA / MX"}
      ]
    }
  }
}
```

规则：

- `config_fields` 中声明的字段会显示在 UI 参数表单里；`requires_config` 只决定该字段是否必须提供。
- 未声明 `type` 时，有 `options` 显示为单选下拉框；没有 `options` 显示为输入框。
- `type: "multi_select"` 时显示为带搜索、全选和清空按钮的多选勾选列表，保存为按 `options` 顺序排列的英文逗号分隔字符串。
- `type: "save_file"` 时显示为文件路径输入框和“选择...”按钮；当前平台使用 `.xlsx` 保存对话框，留空时模块应写入 `context.runtime_root/outputs/`。
- `type: "select_directory"` 时显示目录路径输入框和“选择目录...”按钮。适用于模块自行生成固定规则文件名的场景；用户只选择保存目录，不得通过该字段修改文件名。
- `default` 是字段默认值；多选字段的默认值也使用英文逗号分隔字符串。
- `value` 是传给模块 `validate()` 和 `run()` 的真实配置值。
- `label` 是给普通用户看的中文选项。
- 常见模块参数 UI 变化，应优先通过 `module.json` 的 `config_fields` 完成，而不是修改平台 UI。

高风险模块如果通过某个布尔配置决定是否进入真实提交分支，应声明：

```json
{
  "risk_level": "high",
  "risk_actions": ["提交申诉"],
  "risk_config_key": "allow_final_submit"
}
```

当 `risk_config_key` 为关闭状态时，可以执行预览或识别路径；开启时必须取得本次明确授权。

## 模块测试参数 JSON

模块管理页的“运行当前模块”同时支持：

- **表单配置**：根据 `module.json/config_fields` 自动生成，适合普通使用者。
- **JSON 配置**：用于粘贴 AI 生成的完整测试参数，适合模块开发、调试和复现问题。

JSON 配置规则：

1. 顶层必须是 JSON 对象，不能是数组、字符串或其他类型。
2. `config_fields` 和 `requires_config` 仍是正式参数契约；JSON 配置不是另一套参数定义。
3. 已声明字段的名称、含义和数据格式必须与 `module.json` 保持一致。
4. `type: "multi_select"` 的字段在 JSON 中仍使用英文逗号分隔字符串，例如：

```json
{
  "target_marketplaces": "UK,DE,FR"
}
```

5. `type: "save_file"` 在 JSON 中保存为路径字符串；导出任务包时，本机绝对路径会被清空，避免任务包绑定开发电脑。
6. JSON 可以包含 `config_fields` 未声明的高级参数。平台在“应用 JSON 到表单”时必须保留这些字段，不能静默删除。
7. 表单模式和 JSON 模式最终都必须调用同一个 `validate()` 和 `run()`，模块不得针对某个 UI 入口编写不同业务逻辑。
8. JSON 模式只负责提供本次单模块测试参数，不应绕过任务上下文、浏览器环境检查或安全确认。
9. 账号、密码、验证码、OAuth、Cookie、Token 等敏感数据不得写入 README、示例 JSON、模块源码或采集证据。

模块开发 AI 提供测试参数时，应输出可直接粘贴的 JSON 对象，例如：

```json
{
  "target_marketplaces": "UK,DE,FR",
  "credential_wait_seconds": "60",
  "max_confirm_rounds": "2"
}
```

推荐在模块 README 中提供：

- 最小可运行测试参数 JSON。
- 完整测试参数 JSON（可选）。
- 参数适用的前置环境，例如需要先启动紫鸟店铺浏览器或连接 Chrome 插件桥。

同时，可独立运行模块应在 `tests/` 中提供 `min_config.json`、`min_context.json` 和测试说明。没有参数或上下文时仍保存 `{}`；不得写入真实账号、密码、Cookie、Token 或验证码。具体命令和规则见 `MODULE_EXECUTION_GUIDE.md`。

## Runner 接口

模块 runner 应实现统一接口：

```python
class SiteSwitchModule:
    module_id = "site_switch"

    def validate(self, config: dict, context: dict) -> list[str]:
        """返回错误列表。空列表表示可以运行。"""

    def run(self, config: dict, context: dict, stop_event, reporter) -> dict:
        """执行模块，并返回要合并到 runtime context 的输出。"""
```

规则：

- `validate()` 不执行真实页面动作，只检查配置和上下文。
- `run()` 返回 dict，供任务引擎合并到上下文。
- 长循环和等待必须响应 `stop_event`。
- 日志、进度、状态通过 `reporter` 上报。
- 模块不得依赖 PySide6 UI、QMessageBox 或 UI 控件值；应能在无 UI 环境下被统一执行器加载和运行。
- `run()` 返回值必须是 JSON 可序列化 dict。

## 分层规则

- `page_elements/`：只放 selector、页面对象、iframe/shadow root/弹窗处理。
- `runner.py`：只组织业务流程，不直接写 CSS/XPath。
- `tools/`：用于单模块调试、采集和验收。
- `html_samples/`：保存页面证据、状态分支和成功判断。
- UI 页面不直接操作网页元素。

### page_elements 归属：共享 vs 模块本地

- 共享目录 `starter_console_template/page_elements/`（如 `seller_central_navigation.py`、`site_switcher_page.py`）只放**跨模块复用**的全局导航、站点切换、通用弹窗等页面对象。
- 模块专属页面对象放在模块本地 `modules/<id>/page_elements/`（如 `inventory_reports_page.py`、`account_health_appeal_page.py`）。
- 新增共享页面对象前，必须确认至少有 2 个模块需要复用，否则先放模块本地，后续再提取为共享。
- 如果模块需要使用共享页面对象，可以在模块本地建一个转发文件（compat re-export），逻辑实现只在共享目录维护一份，例如：

```python
"""Compatibility exports for the shared Seller Central site switcher."""

from page_elements.site_switcher_page import (  # noqa: F401
    SITE_OPTIONS,
    SiteSwitcherPage,
    normalize_site_code,
    parse_site_codes,
    site_text_to_code,
)
```

  这样导出子任务包时能正确识别模块依赖，同时避免同一页面的 selector 在多处维护、互相不同步。

## 元素证据

新增网页操作前必须保存最小充分证据。证据用于说明 selector、等待条件、成功判断和异常分支，不用于保存整页 HTML。

- 用户意图。
- 当前 URL 和标题。
- 目标元素或必要父容器的关键 HTML 片段。
- 推荐 selector。
- 等待条件。
- 成功判断。
- 异常场景。
- 适用站点、语言、UI 版本或最后验证日期。

没有页面证据时，不新增正式 selector。

证据存放规则：

- 模块稳定交付时，优先维护 `html_samples/<flow>.md` 精简版。
- `html_samples/interactive_runs/` 只作为临时采集流水；完成后应合并有价值内容，避免后续 AI 默认读取大量历史 HTML。
- 不保存整页 HTML、完整菜单、重复表格、无关脚本和样式。
- 纯数据处理、日志清理、文件整理等不涉及网页元素的模块，不需要生成元素证据 Markdown。

## 数据和安全

- 真实提交、确认、删除、发布、价格、库存、广告预算等动作必须先确认。
- 高风险模块必须读取统一执行授权，不得因为从 CLI 或任务入口运行而跳过确认。
- Excel/CSV/JSON 写入遵守 `DATA_CRUD_RULES.md`。
- 用户停止时，当前未完成行不写失败结果。
- 浏览器默认保持打开，方便继续采集和调试。

## 模块生命周期管理

### 分类

在模块管理页面，可以通过"模块分类"下拉框修改模块的显示分类（业务模块 / 平台模块 / 开发工具 / 模板模块）。修改后保存到 `settings.json` 的 `module_category_override` 字段，不改动 `module.json`。

### 删除

- **外部模块**（`modules/` 目录下通过 `module.json` 发现的模块）：在模块管理页面选中模块后，点击"删除模块"按钮，确认后将永久删除整个模块目录。
- **内置模块**（在 `core/module_registry.py` 的 `BUILT_IN_MODULES` 中硬编码的模块）：删除按钮禁用，不可通过 UI 删除。如需移除内置模块，需修改 `BUILT_IN_MODULES` 代码。

> 删除操作不可恢复，请确保模块目录已不再被任何任务流程引用。

## 交付要求

AI 完成模块开发后必须报告：

- 修改文件。
- 新增文件。
- 语法检查结果。
- 浏览器状态验收结果。
- 最小可运行测试参数 JSON。
- JSON 模式运行验证结果。
- 统一 CLI 的 validate/run 结果及退出码。
- `tests/min_config.json` 和 `tests/min_context.json` 是否已提供。
- 未验证项和原因。

## 模块管理页：运行当前模块

模块管理页的“运行当前模块”用于单模块开发、调试和验收。它不是完整任务流程执行器，不能简单套用任务步骤的“上一模块必须是什么”规则。

### 适用目的

- 验证一个模块能否在当前环境中独立运行。
- 验证 `module.json`、`runner.py`、配置字段和上下文读取是否正确。
- 验证模块对当前浏览器页面的操作结果。
- 给 AI Agent 提供快速单模块测试入口，便于边采集、边修复。

### 与任务流程运行的区别

| 场景 | 模块管理页运行当前模块 | 任务管理页运行任务 |
|---|---|---|
| 运行范围 | 单个模块 | 多个任务步骤 |
| 上下文来源 | 当前全局配置和当前浏览器状态 | 上一步模块输出 + 全局配置 |
| 顺序校验 | 检查当前环境是否满足模块运行 | 检查任务步骤顺序和上下文传递 |
| 失败处理 | 用于调试，直接显示错误和证据 | 遵守任务失败策略和故障处理器 |
| 典型用途 | 单模块开发、修复、验收 | 正式业务流程运行 |

### 开发规则

1. `can_run_independently=true` 的模块应支持在模块管理页直接运行。
2. 单独运行时，模块应从 `context` 和全局配置读取当前可用环境，例如 `browser_provider`、`debugging_port`、`chrome_bridge_port`、`chrome_bridge_last_client_id`、`ziniao_api_port`、`current_store`、`current_business_url`。
3. 单独运行时不应强制要求“上一步必须是什么”，但可以检查当前环境是否满足运行条件。
4. 任务流程运行时可以检查模块顺序，例如“紫鸟店铺启动”只能跟在“浏览器启动 - 紫鸟 API”之后。
5. 如果模块只适合任务流程中运行，应设置 `can_run_independently=false`，并在 `validate()` 中返回清晰错误。
6. 模块管理页允许使用表单或 JSON 传入参数；两种方式必须产生相同的模块配置语义。
7. AI 给出的 JSON 测试参数必须遵守“模块测试参数 JSON”章节，不得包含真实敏感信息。

### validate() 规则

`validate(config, context)` 应区分“缺配置”和“缺环境”：

- 缺配置：提示用户在模块配置中填写字段。
- 缺环境：提示用户先启动/连接对应浏览器。
- 不应在 `validate()` 中执行点击、输入、提交等真实页面动作。

示例：

```python
def validate(self, config: dict, context: dict) -> list[str]:
    errors = []
    if not config.get("target_locale"):
        errors.append("请填写目标语言")
    if context.get("browser_provider") == "chrome_extension_bridge":
        if not context.get("chrome_bridge_last_client_id"):
            errors.append("请先在浏览器启动页连接 Chrome 插件桥并读取状态")
    elif not context.get("debugging_port"):
        errors.append("请先连接浏览器并获得调试端口")
    return errors
```

### run() 规则

`run(config, context, stop_event, reporter)` 应：

- 只组织业务流程，不直接把 selector 写在 runner 中。
- 长等待和循环必须检查 `stop_event`。
- 通过 `reporter.log()` 输出关键步骤。
- 返回需要合并到运行上下文的字段。
- 单模块测试失败时尽量输出 URL、标题、候选元素、配置摘要等证据。

### 浏览器适配

模块应根据 `browser_provider` 选择连接方式：

- `ziniao_api` 或 CDP 调试端口：使用 `debugging_port` 和 DrissionPage/DevTools。
- `chrome_extension_bridge`：使用 `ChromeBridgeClient` 和 `chrome_bridge_last_client_id`。

普通 Chrome 插件桥接的模块开发应同时阅读 `CHROME_EXTENSION_BRIDGE_GUIDE.md`。

### UI 责任边界

模块管理页可以负责选择模块、展示模块配置、调用模块 `validate()` 和 `run()`、展示日志和错误。

模块管理页不应直接写网页 selector，不应绕过模块 runner 直接操作页面，也不应自行维护一套区别于 CLI 和任务执行器的加载、验证、停止和错误分类逻辑。模块管理页应调用 `ModuleExecutor`。

## 面向任务 AI 的模块要求

当模块由任务 AI 开发时，模块不能只满足“单独运行”，还必须满足任务编排和导出子任务包的要求。任务 AI 必须同时阅读 `TASK_AI_DEVELOPMENT_GUIDE.md`。

任务内模块必须做到：

- `module.json` 的 `requires_config` 和 `config_fields` 完整，普通用户不需要手写 JSON。
- `provides_context` 声明模块返回给后续步骤使用的稳定 key。
- `run()` 返回 JSON 可序列化 dict，便于后续步骤使用 `${context_key}` 引用。
- 不硬编码平台目录或本机绝对路径。
- 默认输出目录来自配置；没有配置时优先写入当前运行目录下的 `outputs/`。
- 日志只通过 `reporter.log()` 输出。
- 长循环和等待必须响应 `stop_event`。
- 导入模块时不能启动浏览器、连接网络或读取大文件。
- 涉及网页元素的模块必须提供精简 `html_samples/<flow>.md`；不涉及网页元素的模块可在 README 中说明“无页面元素证据”。

任务 AI 交付模块时，除单模块运行验证外，还必须说明该模块在任务流程中的上游输入、下游输出和导出包兼容性。

## 故障处理模块契约（failure_handler）

`category: "failure_handler"` 的模块用于任务级故障恢复（被加入任务的 `failure_handlers` 列表，与具体步骤无关），运行机制见 `TASK_WORKFLOW_GUIDE.md`"失败策略"一节。开发此类模块必须：

- `provides_context` 声明并在 `run()` 返回中包含 `recovery_applied: bool`：`true` 表示本次命中并已处理，任务执行器会按 `max_retries` 重试失败的步骤；`false` 表示不适用当前情况，任务执行器会尝试下一个 handler。
- `requires_context` 只声明判断当前情况所需的上下文（如 `browser_provider`、`debugging_port`），不依赖具体步骤的 `config`——`failure_handlers` 运行时不携带步骤 `config`。
- `validate()` 应允许在缺少触发条件时仍通过校验（例如登录未过期时也应能运行并返回 `recovery_applied: false`），不应因为"当前不需要恢复"而报错。
- 参考实现：`modules/login_expiry_handler`。
