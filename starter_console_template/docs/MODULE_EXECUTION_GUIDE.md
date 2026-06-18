# 统一模块执行与无 UI 调试规范

本文定义模块在平台 UI、命令行、任务执行器和导出任务包中的统一执行契约。目标是让 AI Agent 可以在不打开 PySide6 UI 的情况下完成模块发现、参数生成、校验、运行、停止、错误分析和回归测试，同时保证不同入口的行为一致。

本文是目标规范。平台代码尚未实现的条目，应由平台维护 AI 按本文逐步落地；模块 AI 和任务 AI 不得自行复制一套临时执行器绕过公共能力。

平台 AI 修改统一执行器、CLI、UI、任务执行器或导出工具前，也必须先向用户提交文件范围、实现方案、行为变化、验证方式和风险，并获得明确确认。只读诊断和运行现有测试不等于代码修改授权。

## 核心原则

平台必须提供统一模块执行器：

```text
core/module_executor.py
```

`ModuleExecutor` 是模块执行的唯一公共内核。不同入口可以有自己的参数收集和结果展示方式，但不得各自实现模块加载、校验、风险判断、停止处理、结果序列化和错误分类逻辑。

```text
模块管理 UI ─┐
命令行 CLI ──┼──> ModuleExecutor ──> validate() ──> run()
任务执行器 ──┤           │
导出任务包 ──┘           ├── config / context
                         ├── stop_event
                         ├── reporter
                         ├── 风险授权
                         └── 结构化运行记录
```

统一执行不表示所有入口完全相同：

- UI 负责表单、按钮、日志展示和人工确认。
- CLI 负责 AI 开发、后台调试、自动化测试和机器可读输出。
- 任务执行器负责步骤顺序、上下文合并、变量引用和失败策略。
- 导出任务包负责在脱离主平台后复用相同执行语义。

## ModuleExecutor 责任

`ModuleExecutor` 至少负责：

1. 根据模块 ID 从模块注册器取得模块定义。
2. 检查模块是否存在、是否启用、入口是否可加载。
3. 读取 `requires_config`、`requires_context` 和 `can_run_independently`。
4. 标准化 `config`、`context`、`stop_event`、`reporter` 和执行授权。
5. 默认先调用 `validate(config, context)`，通过后才调用 `run()`。
6. 区分配置错误、环境缺失、模块加载错误、运行错误、人工停止和风险未授权。
7. 检查模块返回值是否为 dict 且可 JSON 序列化。
8. 生成统一执行结果和人类可读、机器可读日志。
9. 对日志中的密码、Cookie、Token、验证码等敏感字段进行隐藏或摘要化。
10. 保证 UI、CLI、任务执行器和导出包获得一致的状态与错误语义。

入口不得绕过 `ModuleExecutor` 直接调用模块 `run()`。平台迁移期间尚未接入统一执行器的旧入口，应被记录为待迁移项，不得作为新功能的复制模板。

建议公共调用形态：

```python
execution_result = executor.execute(
    module_id=module_id,
    config=config,
    context=context,
    execution=execution,
    stop_event=stop_event,
    reporter=reporter,
)
```

具体类名和返回类型可由平台实现确定，但各入口传入和取得的语义必须一致。

## 现状速查（当前已落地能力）

截至 2026-06-09，平台已经落地：

- `core/module_executor.py`：统一 entry 模块的加载、默认配置、环境检查、风险授权、validate/run、停止、结果序列化、退出码和结构化日志。
- `core/workflow_engine.py`：统一平台任务 UI 与导出任务包的步骤顺序、context 合并、变量引用、失败策略和故障恢复；导出包必须注入从 EXE 同级 `modules/` 发现的固定模块列表。
- `tools/run_module.py`：支持 `list`、`describe`、`validate`、`run` 及 config/context 文件或内联 JSON。
- 模块管理页的外部模块运行、任务执行器的 entry 模块和故障处理器、导出任务包的 entry 模块均调用 `ModuleExecutor`。
- `store_launch` 已改为 `core.store_launch.StoreLaunchModule`，平台任务和导出任务使用相同实现。
- 导出包继续携带 `core/module_executor.py`，并在 `logs/module_runs/` 保存结构化步骤记录。
- 模块管理、任务管理和导出任务 UI 会在运行前显示高风险动作确认；授权只对本次运行有效，不得写入任务配置或全局设置。
- 导出任务中的紫鸟店铺选择通过 API 动态获取，并保存稳定的 `current_store_oauth`；旧的 `store_keyword` 只作为兼容回退。

当前仍保留平台适配层的内置动作（不属于本次 entry 模块迁移范围，后续迁移时不得复制新的执行逻辑）：

- `browser_launch`
- `browser_close`

迁移期间的整体安排：

- 模块 AI 应立即按无 UI 兼容、测试样例和 reporter/stop_event 规范开发新模块。
- 任务 AI 应立即按统一 config/context 和导出兼容规范设计新任务。
- 平台维护 AI 负责实现和迁移 `ModuleExecutor`、CLI、UI、任务执行器和导出工具。
- 在统一执行器正式落地前，现有 UI 或任务入口仍可能存在行为差异；交付时必须明确说明实际使用了哪个入口以及未完成的迁移项。

## 标准执行输入

### config

`config` 只保存本次模块运行的业务参数，例如：

```json
{
  "target_marketplaces": "UK,DE,FR",
  "download_dir": "D:\\work_data\\downloads"
}
```

字段名称和格式以模块 `module.json` 中的 `requires_config` 和 `config_fields` 为准。

### context

`context` 保存运行环境和上游模块输出，例如：

```json
{
  "browser_provider": "ziniao_api",
  "debugging_port": 51322,
  "current_store": "Xingzai-US",
  "current_site": "US",
  "current_home_url": "https://sellercentral.amazon.com/home",
  "current_business_url": ""
}
```

常见环境字段包括但不限于：

- `browser_provider`
- `debugging_port`
- `ziniao_api_port`
- `chrome_bridge_port`
- `chrome_bridge_last_client_id`
- `current_store`
- `current_site`
- `current_home_url`
- `current_business_url`

业务参数不得为了方便而混入 `context`，浏览器环境也不得硬编码进 `config`。

### execution

执行控制和授权使用独立的 `execution` 数据，不污染业务配置：

```json
{
  "allow_risky_action": false,
  "risk_confirmation": "",
  "skip_validate": false,
  "source": "cli"
}
```

UI、CLI、任务执行器和导出包都应转换为相同的执行控制结构。

## 标准执行结果

`ModuleExecutor` 应返回统一、可 JSON 序列化的结果对象：

```json
{
  "ok": true,
  "status": "success",
  "exit_code": 0,
  "module_id": "site_switch",
  "started_at": "2026-06-08T10:00:00+08:00",
  "finished_at": "2026-06-08T10:00:05+08:00",
  "duration_ms": 5000,
  "result": {
    "current_site": "DE"
  },
  "error": null,
  "validation_errors": [],
  "log_json_path": "logs/module_runs/20260608_100000_site_switch.json",
  "log_text_path": "logs/module_runs/20260608_100000_site_switch.log"
}
```

失败时 `error` 至少包含：

```json
{
  "type": "EnvironmentMissingError",
  "message": "缺少 debugging_port",
  "traceback": ""
}
```

可预期的配置、环境和授权错误可以不保存 traceback；未预期异常必须保存 traceback。

## CLI 标准入口

平台应提供：

```text
tools/run_module.py
```

CLI 是 AI 开发和调试模块的标准入口，不是另一套模块运行逻辑。它必须调用 `ModuleExecutor`。

建议命令：

```powershell
python tools/run_module.py list --json
python tools/run_module.py describe <module_id> --json
python tools/run_module.py validate <module_id> --config-file <path> --context-file <path> --json
python tools/run_module.py run <module_id> --config-file <path> --context-file <path> --json
```

### 参数来源

CLI 至少支持：

```text
--config-file <path>
--context-file <path>
--config-json <json_object>
--context-json <json_object>
```

合并优先级固定为：

```text
模块默认值 < config/context 文件 < config/context JSON
```

后出现的高优先级值覆盖同名字段，但不得静默删除其他字段。文件和内联 JSON 的顶层都必须是对象。

敏感信息不建议通过命令行内联 JSON 传入，因为命令可能进入终端历史。需要敏感运行参数时，应使用受控配置来源或运行时环境，不得把真实密码、Cookie、Token 和验证码提交到模块测试样例。

### describe 机器可读输出

`describe <module_id> --json` 至少输出：

```json
{
  "id": "site_switch",
  "name": "站点切换",
  "description": "切换当前店铺站点",
  "enabled": true,
  "entry": "modules.site_switch.runner.SiteSwitchModule",
  "can_run_independently": true,
  "risk_level": "none",
  "risk_actions": [],
  "requires_config": ["target_site"],
  "config_fields": {},
  "requires_context": ["debugging_port"],
  "provides_context": ["current_site"],
  "module_json": {}
}
```

AI 应优先使用机器可读描述生成测试 config/context，不应通过解析人类可读控制台文本猜测字段。

使用 `--json` 时，标准输出应只输出一个完整 JSON 文档，便于 AI 和脚本直接解析；实时人类日志写入标准错误或日志文件。未使用 `--json` 时，可以在控制台输出人类可读日志。

### validate 与 run

- `validate` 只执行加载、字段检查、环境检查和模块 `validate()`，不得执行真实业务动作。
- `run` 默认必须先执行完整 validate。
- `run` 成功后会比较 `module.provides_context` 声明与实际返回结果的 key，如有差异通过 `[WARN]` 日志（标准错误）提示"声明但未返回"或"返回但未声明"，仅作非阻塞诊断，不影响 `exit_code` 和 `--json` 的结果结构。
- 只有调试特殊情况才允许显式使用 `--skip-validate`。
- 使用 `--skip-validate` 时，人类日志和 JSON 运行记录都必须标记 `validation_skipped=true`。
- `can_run_independently=false` 的模块默认不得通过 CLI 单独运行，除非未来规范定义了明确的任务步骤模拟模式。

## 退出码

CLI 和可独立执行的导出包应使用稳定退出码：

| 退出码 | 含义 | AI 建议动作 |
|---|---|---|
| `0` | 成功 | 读取 result 并继续验收 |
| `1` | 模块运行失败 | 读取错误类型、消息和 traceback，检查或修改代码 |
| `2` | 参数或配置错误 | 修正 config，通常不需要改模块代码 |
| `3` | 环境缺失或不可用 | 补充 context、启动浏览器或恢复外部服务 |
| `4` | 模块不存在、未启用或加载失败 | 检查模块 ID、module.json、entry 和启用状态 |
| `5` | 模块结果无法 JSON 序列化 | 修改模块返回值 |
| `10` | 高风险动作未授权 | 请求用户明确授权，不得自行重试真实动作 |
| `130` | 用户或调用方主动停止 | 记录停止，不得当作普通失败写入业务失败结果 |

平台内部可以使用细分异常类型，但对外退出码必须保持稳定。错误消息应使用中文说明用户动作，并保留足够的机器判断字段。

## 高风险动作授权

高风险动作包括但不限于：

- 真实提交、确认、删除、发布。
- 付款、退款和资金操作。
- 价格、库存、广告预算和促销调整。
- 影响账号权限、安全设置或大批量业务数据的操作。

CLI 无法弹出人工确认窗口，因此默认必须拒绝高风险动作。CLI 至少支持：

```text
--allow-risky-action
--risk-confirmation "我确认执行价格修改"
```

仅有 `--allow-risky-action` 但没有明确确认文本时，执行器仍可拒绝执行。授权必须进入标准 `execution` 数据，并写入结构化运行记录，但日志中不得记录敏感业务数据。

模块不得只依赖某个 CLI 参数判断授权。模块或公共风险检查器应读取统一执行授权，使 UI、任务执行器和导出包使用相同语义。

风险授权只对当前运行有效，不得默认永久保存，也不得由 AI 自行生成虚假确认文本。

模块应在 `module.json` 声明风险元数据：

```json
{
  "risk_level": "high",
  "risk_actions": ["提交申诉", "修改价格"]
}
```

建议值：

- `none`：不包含真实高风险动作。
- `high`：运行该模块可能执行真实高风险动作，执行器必须要求本次授权。

如果一个模块同时包含预览和真实提交，优先拆成两个模块，或保证默认配置只执行预览。不能因为高风险动作只在某个分支出现，就完全省略风险声明。执行器负责模块级授权检查，模块仍应在真实提交前输出清晰状态。

## reporter 标准

所有入口必须向模块提供标准 reporter。最低接口为：

```python
reporter.log(message, level="info")
reporter.progress(current, total, message="")
reporter.status(message)
```

兼容迁移阶段至少保证 `reporter.log()` 可用。模块不得：

- 依赖 `QMessageBox`、QWidget 或平台日志控件。
- 把 `print()` 作为唯一反馈。
- 自行决定平台日志文件路径。

人类可读等级建议映射为：

```text
debug -> [DEBUG]
info  -> [INFO]
pass  -> [PASS]
warn  -> [WARN]
error -> [FAIL]
```

## stop_event 标准

`ModuleExecutor` 必须接收或创建标准 `threading.Event` 兼容对象，并传给模块 `run()`。

- UI 点击停止时设置 `stop_event`。
- CLI 收到 `Ctrl+C` 时先设置 `stop_event`，给模块安全退出机会。
- 任务停止时，当前步骤和后续步骤共享明确的停止状态。
- 长循环、轮询、下载等待、页面等待和子进程等待必须定期检查 `stop_event`。
- 主动停止使用退出码 `130`，不写成模块运行失败。
- 当前未完成业务记录不得因停止而写入失败结果。

无法立即中断的第三方阻塞调用，模块 README 应说明停止延迟和原因。

## 运行日志

模块独立运行默认保存：

```text
logs/module_runs/YYYYMMDD_HHMMSS_module_id.json
logs/module_runs/YYYYMMDD_HHMMSS_module_id.log
```

`.log` 面向人阅读，保留 `[INFO]`、`[PASS]`、`[WARN]`、`[FAIL]` 等文本。

`.json` 面向 AI 和工具读取，至少保存：

- 模块 ID、版本和入口。
- 执行来源：UI、CLI、任务或导出包。
- config 摘要和 context 摘要。
- 开始时间、结束时间和耗时。
- validate 是否执行、验证错误。
- 退出码和最终状态。
- 错误类型、错误消息和 traceback。
- 模块 result。
- 风险动作是否获得授权，但不保存敏感确认内容全文。

日志必须隐藏以下内容：

- 密码、验证码。
- Cookie、Token、Authorization。
- OAuth 凭据、会话密钥。
- module.json 或模块 README 声明为敏感的字段。

任务运行时可继续写 `logs/task_runs/`，但每个任务步骤的执行语义和错误分类必须来自 `ModuleExecutor`，不得再实现一套不同的模块日志判断。

## 模块最小测试样例

每个可独立运行模块应提供：

```text
modules/<module_id>/tests/
├─ min_config.json
├─ min_context.json
└─ README.md
```

规则：

- 不需要 config 或 context 时，对应文件仍保存 `{}`。
- `min_config.json` 只包含使模块进入最小可测试路径所需的业务参数。
- `min_context.json` 使用占位环境值，并在 README 说明哪些值必须在真实运行前替换。
- 不得保存真实账号、密码、验证码、Cookie、Token 或个人信息。
- README 应提供 validate 命令、run 命令、前置环境和预期结果。
- 涉及高风险动作的样例默认只能验证到提交前，不得预置风险授权。

`can_run_independently=false` 的模块可以不提供可执行样例，但必须在 `tests/README.md` 或模块 README 说明所需上游 context 和任务测试方法。

## 模块无 UI 兼容要求

模块必须能在没有 PySide6 QApplication 和页面实例的环境下被加载、validate 和 run。

- 模块 runner 顶层不得导入 UI 页面。
- 模块不得直接读取 UI 控件值。
- 模块不得使用弹窗作为唯一错误反馈。
- 配置来自 `config`，环境来自 `context`。
- 日志、进度和状态来自 `reporter`。
- 停止来自 `stop_event`。
- 运行结果必须是 JSON 可序列化 dict。

UI 验收只负责验证字段渲染、按钮状态、日志展示和平台接入，不承担模块首轮代码调试职责。

## 任务执行器接入

任务执行器负责：

1. 解析步骤 `${context_key}` 引用。
2. 组装当前步骤 config 和累计 context。
3. 调用 `ModuleExecutor`。
4. 将成功 result 合并到 runtime context。
5. 根据统一状态执行 `stop`、`continue`、`manual` 等失败策略。
6. 将步骤执行记录纳入任务运行记录。

任务执行器不得直接加载 runner 并调用 `run()`。模块验证、风险授权、停止和错误分类必须复用统一执行器。

## 导出任务包接入

导出工具应把统一执行能力复制或打包进独立任务包。导出包不得维护与主平台不同的简化执行器。

### onedir 模块发现目录

PyInstaller `onedir` 模式下，Python 运行库和打包模块通常位于 `_internal/`，但可配置业务模块固定放在 EXE 同级 `modules/`。因此：

- `discover_modules()` 必须支持显式传入模块目录。
- 冻结环境的模块目录固定为 `Path(sys.executable).resolve().parent / "modules"`。
- 源码形式的独立任务使用 `Path(__file__).resolve().parent / "modules"`。
- 导出运行器初始化时只扫描一次模块目录，并把固定模块列表传给同一个 `ModuleExecutor`。
- 导出运行不得依赖 `os.getcwd()` 推测模块目录，也不得根据 `core/module_registry.py` 的 `__file__` 扫描 `_internal/modules/`。
- 业务模块必须来自 `modules/<module_id>/module.json`，不得为了绕过发现问题而硬编码成 built-in。
- 任务启动前必须预检全部启用步骤和故障处理器的模块 ID，并在失败时记录扫描目录、缺失 ID、已发现 ID 和入口加载错误。

导出包属于生成产物，不属于平台 AI、任务 AI 或模块 AI 的长期维护源代码。出现执行差异时，应修复主平台的统一执行器、导出器或源任务/模块，再重新导出；不得直接编辑 `exported_tasks/` 中的执行器、模块、任务配置或 UI 来形成仅对单个包有效的修复。

导出包至少应具备：

- 相同的 config/context 语义。
- 相同的 validate/run 顺序。
- 相同的 reporter 和 stop_event 语义。
- 相同的退出码和风险授权语义。
- 相同的 JSON 可序列化检查。
- `logs/module_runs/` 或等价的步骤结构化记录。

如果导出包提供 CLI，命令和退出码应尽量与平台 `tools/run_module.py` 一致。

### 导出包问题归因

- 公共执行语义、日志、退出码、风险授权、路径重定位、依赖收集、schema 生成或打包错误：由平台 AI 修复平台能力。
- 任务步骤、业务配置、模块输入输出或业务逻辑不满足导出要求：平台 AI 只说明兼容缺口，由用户决定是否调用任务 AI。
- 平台 AI 可以只读检查源任务、模块和导出包并运行验证，但不得修改这些业务文件。
- 每次修复后应从源任务重新导出，确认修复可以覆盖同类任务，而不是只验证一个手工修改过的包。

## AI 标准调试流程

模块 AI 或任务 AI 应按以下顺序工作：

1. `list --json` 确认模块可发现。
2. `describe <module_id> --json` 获取正式参数和上下文契约。
3. 读取或创建 `tests/min_config.json` 和 `tests/min_context.json`。
4. 先执行 `validate`。
5. 环境满足后执行 `run`。
6. 根据退出码和 JSON 日志判断是配置、环境、授权还是代码问题。
7. 修改后重复后台测试。
8. 涉及浏览器动作时执行浏览器状态验收。
9. 后台运行通过后，再做 UI 接入验收。
10. 任务模块还需验证任务上下文传递和导出包运行。

AI 不应把 UI 截图或用户手动复制日志作为首轮调试的默认依赖。

## 平台维护验收清单

平台维护 AI 实现本规范时，应验证：

- UI、CLI 和任务执行器调用同一执行内核。
- `describe --json` 可供 AI 自动生成测试参数。
- config/context 文件与内联 JSON 合并规则一致。
- `run` 默认不绕过 validate。
- 人工停止返回 `130`。
- 缺配置、缺环境、模块加载失败和风险未授权使用正确退出码。
- 人类日志和结构化日志同时生成。
- 日志敏感字段已隐藏。
- 不可序列化结果返回 `5`。
- 导出包复用相同执行语义。
- 导出问题通过修改平台源能力并重新导出解决，没有手工修改 `exported_tasks/`。
- 无 PySide6 环境可以加载和运行合规模块。
- 交付前需跑 `pytest starter_console_template/tests/` 并保持全绿。
